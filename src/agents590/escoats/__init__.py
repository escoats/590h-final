"""Single generalist agent using shared tools and the resumable runtime."""

import os
from pathlib import Path

from agents590.atif import AtifRecorder
from agents590.contracts import RunContext
from agents590.provider import UNCOpenAISettings
from agents590.runtime import AgentRuntime, RoleSession
from agents590.tools import AgentTools


class EscoatsAgent:
    """Run one generalist conversation to completion."""

    def __init__(self) -> None:
        self.tools = AgentTools()

    def provider_settings(self, context: RunContext) -> UNCOpenAISettings:
        """Prefer the per-run model to the environment's configured deployment."""
        return UNCOpenAISettings.from_env(model=context.model)

    async def run(self, instruction: str, context: RunContext) -> str:
        settings = self.provider_settings(context)
        client = settings.create_async_client()
        atif_path = os.environ.get("AGENTS590_ATIF_PATH")
        recorder = (
            AtifRecorder(
                Path(atif_path),
                instruction=instruction,
                model=settings.model,
                tools=self.tools.definitions,
            )
            if atif_path
            else None
        )

        runtime = AgentRuntime(client, settings.model, self.tools.call_function, recorder)
        reason = "error"
        try:
            result = await runtime.run_role(
                instruction, context, RoleSession("generalist", self.tools.definitions)
            )
            reason = "completed"
            return result
        finally:
            try:
                runtime.finish(reason)
            finally:
                await client.close()
