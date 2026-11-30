"""Three specialized sessions coordinated through validated JSON handoffs."""

import json
import os
from pathlib import Path
from typing import Any, cast

from agents590.atif import AtifRecorder
from agents590.contracts import RunContext
from agents590.provider import UNCOpenAISettings
from agents590.runtime import AgentRuntime, RoleSession
from agents590.tools import AgentTools


def artifact(text: str, fields: tuple[str, ...]) -> dict[str, Any]:
    """Reject ambiguous handoffs instead of silently proceeding."""
    value: Any = json.loads(text)
    if not isinstance(value, dict):
        raise ValueError("Expected JSON object")
    value = cast(dict[str, Any], value)
    if any(not isinstance(value.get(k), list) for k in fields):
        raise ValueError(f"Expected JSON object with list fields: {fields}")
    return value


class TeamAgent:
    """Planner, executor and reviewer share tools, client and metric accounting."""

    def __init__(self) -> None:
        self.tools = AgentTools()

    def provider_settings(self, context: RunContext) -> UNCOpenAISettings:
        """Use the same model override and environment rules as the single agent."""
        return UNCOpenAISettings.from_env(model=context.model)

    async def run(self, instruction: str, context: RunContext) -> str:
        settings = self.provider_settings(context)
        client = settings.create_async_client()
        path = os.environ.get("AGENTS590_ATIF_PATH")
        recorder = (
            AtifRecorder(
                Path(path),
                instruction=instruction,
                model=settings.model,
                tools=self.tools.definitions,
                agent_name="charlotte_team",
            )
            if path
            else None
        )
        runtime = AgentRuntime(client, settings.model, self.tools.call_function, recorder)
        inspect_tools = [
            t for t in self.tools.definitions if t["name"] in {"read_file", "web_search"}
        ]
        planner = RoleSession(
            "planner",
            inspect_tools,
            "Inspect the task and available files. Return only JSON with list fields "
            "requirements, steps, files, validation. Do not implement changes.",
        )
        executor = RoleSession(
            "executor",
            self.tools.definitions,
            "Implement the task using the plan, run validation and address review findings. "
            "Return only JSON with list fields changed_files, checks, unresolved_issues. "
            "Include actual command results in checks. Use tools to inspect directories as needed.",
        )
        reviewer = RoleSession(
            "reviewer",
            inspect_tools,
            "Inspect files against the original task and plan. Do not edit files. "
            "Return only JSON with boolean approved and list fields findings, required_fixes. "
            "Request changes for missing evidence or defects; do not assume reported tests passed.",
        )
        reason = "error"
        try:
            task = json.dumps({"task": instruction})
            plan = artifact(
                await runtime.run_role(task, context, planner),
                ("requirements", "steps", "files", "validation"),
            )
            report: dict[str, Any] = {}
            feedback: dict[str, Any] | None = None
            for cycle in range(3):
                report = artifact(
                    await runtime.run_role(
                        json.dumps(
                            {
                                "task": instruction,
                                "plan": plan,
                                "review": feedback,
                            }
                        ),
                        context,
                        executor,
                    ),
                    ("changed_files", "checks", "unresolved_issues"),
                )
                feedback = artifact(
                    await runtime.run_role(
                        json.dumps(
                            {
                                "task": instruction,
                                "plan": plan,
                                "execution": report,
                            }
                        ),
                        context,
                        reviewer,
                    ),
                    ("findings", "required_fixes"),
                )
                if not isinstance(feedback.get("approved"), bool):
                    raise ValueError("Review must contain boolean approved")
                if feedback["approved"] and feedback["required_fixes"]:
                    raise ValueError("Approved review cannot contain required fixes")
                runtime.log("review", cycle=cycle, review=feedback)
                if feedback["approved"]:
                    reason = "approved"
                    break
            else:
                reason = "repair_limit"
            return json.dumps({"status": reason, "execution": report, "review": feedback})
        finally:
            runtime.finish(reason)
            await client.close()
