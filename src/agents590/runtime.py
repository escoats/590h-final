"""Resumable model/tool sessions and optional append-only research metrics."""

import json
import os
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from time import perf_counter
from typing import Any, cast
from uuid import uuid4

from openai import AsyncOpenAI
from openai.types.responses import FunctionToolParam

from agents590.atif import AtifRecorder
from agents590.contracts import RunContext


@dataclass
class RoleSession:
    """A role's persistent history; reuse this object when resuming a role."""

    name: str
    tools: list[FunctionToolParam]
    instructions: str = ""
    history: list[Any] = field(default_factory=lambda: list[Any]())


class AgentRuntime:
    """Use one client across roles without enforcing token or time limits."""

    def __init__(
        self,
        client: AsyncOpenAI,
        model: str,
        call_tool: Callable[[str, dict[str, Any], RunContext], str],
        recorder: AtifRecorder | None = None,
    ) -> None:
        self.client = client
        self.model = model
        self.call_tool = call_tool
        self.recorder = recorder
        self.run_id = str(uuid4())
        self.started = perf_counter()
        self.input_tokens = 0
        self.output_tokens = 0
        self.missing_usage = 0
        path = os.environ.get("AGENTS590_METRICS_PATH")
        self.metrics_path = Path(path) if path else None

    def log(self, event: str, **values: object) -> None:
        """Flush each event independently, retaining evidence if a later call fails."""
        if self.metrics_path is not None:
            self.metrics_path.parent.mkdir(parents=True, exist_ok=True)
            with self.metrics_path.open("a") as stream:
                stream.write(
                    json.dumps(
                        {"event": event, "run_id": self.run_id, "model": self.model, **values}
                    )
                    + "\n"
                )

    async def run_role(self, instruction: str, context: RunContext, session: RoleSession) -> str:
        """Run until a final response, preserving history for later feedback."""
        if not session.history and session.instructions:
            session.history.append({"role": "developer", "content": session.instructions})
        self.log("handoff", role=session.name, instruction=instruction)
        session.history.append({"role": "user", "content": instruction})
        allowed = {tool["name"] for tool in session.tools}
        while True:
            started = perf_counter()
            try:
                response = await self.client.responses.create(
                    model=self.model,
                    tools=session.tools,
                    input=session.history,
                    store=False,
                    background=False,
                )
            except Exception as error:
                self.log(
                    "model_error",
                    role=session.name,
                    duration_seconds=perf_counter() - started,
                    error_type=type(error).__name__,
                )
                raise
            usage = response.usage
            self.input_tokens += usage.input_tokens if usage else 0
            self.output_tokens += usage.output_tokens if usage else 0
            self.missing_usage += int(usage is None)
            self.log(
                "model_response",
                role=session.name,
                duration_seconds=perf_counter() - started,
                input_tokens=usage.input_tokens if usage else None,
                output_tokens=usage.output_tokens if usage else None,
                cached_tokens=usage.input_tokens_details.cached_tokens if usage else None,
            )
            session.history.extend(response.output)
            results: list[tuple[str, str]] = []
            calls = [item for item in response.output if item.type == "function_call"]
            for item in calls:
                tool_started = perf_counter()
                try:
                    if item.name not in allowed:
                        raise ValueError(f"Tool unavailable for role: {item.name}")
                    args = json.loads(item.arguments)
                    if not isinstance(args, dict):
                        raise ValueError("Tool arguments must be an object")
                    result = self.call_tool(item.name, cast(dict[str, Any], args), context)
                except (
                    ValueError,
                    KeyError,
                    TypeError,
                    OSError,
                    TimeoutError,
                    subprocess.TimeoutExpired,
                ) as error:
                    result = json.dumps({"error": str(error)})
                self.log(
                    "tool_result",
                    role=session.name,
                    tool=item.name,
                    duration_seconds=perf_counter() - tool_started,
                    result=result,
                )
                results.append((item.call_id, result))
                session.history.append(
                    {"type": "function_call_output", "call_id": item.call_id, "output": result}
                )
            if self.recorder:
                self.recorder.record_response(response, results, role=session.name)
            if not calls:
                status = getattr(response, "status", "completed")
                if status != "completed":
                    raise ValueError(f"Model response ended with status {status}")
                return response.output_text

    def finish(self, reason: str = "completed") -> None:
        """Record totals; absent usage remains explicitly distinguishable from zero."""
        self.log(
            "run_end",
            duration_seconds=perf_counter() - self.started,
            input_tokens=self.input_tokens,
            output_tokens=self.output_tokens,
            missing_usage_calls=self.missing_usage,
            termination_reason=reason,
        )
