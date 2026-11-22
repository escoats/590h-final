"""The course starter agent, independent of Harbor."""

import json
import os
import subprocess
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

from openai import AsyncOpenAI
from openai.types.responses import FunctionToolParam

from agents590.contracts import RunContext
from agents590.escoats.atif import AtifRecorder
from agents590.provider import UNCOpenAISettings

_TOOL_ARGUMENT_PREVIEW_LENGTH = 80


def _tool_call_summary(name: str, args: dict[str, Any]) -> str:
    """Return a compact, readable summary of a tool call."""
    preferred_keys = ("query", "filename", "command")
    argument = next(
        (args[key] for key in preferred_keys if key in args),
        next(iter(args.values()), None),
    )
    if argument is None:
        return f"{name}()"

    preview = str(argument)
    if len(preview) > _TOOL_ARGUMENT_PREVIEW_LENGTH:
        preview = f"{preview[: _TOOL_ARGUMENT_PREVIEW_LENGTH - 3]}..."
    return f"- {name}({json.dumps(preview)})"


class EscoatsAgent:
    """Scaffold for a model/tool loop using the shared standalone interface."""

    tools: list[FunctionToolParam] = [
        {
            "type": "function",
            "name": "run_shell_command",
            "description": "Run a shell command and return its output.",
            "strict": False,
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {
                        "type": "string",
                        "description": "Command to be run",
                    },
                },
                "required": ["command"],
            },
        },
        {
            "type": "function",
            "name": "web_search",
            "description": "Search the web with Tavily and return the results.",
            "strict": False,
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The search query.",
                    },
                },
                "required": ["query"],
            },
        },
        {
            "type": "function",
            "name": "read_file",
            "description": "Read a file",
            "strict": False,
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {
                        "type": "string",
                        "description": "Name of the file to be read",
                    },
                },
                "required": ["filename"],
            },
        },
        {
            "type": "function",
            "name": "write_file",
            "description": "Write to a file.",
            "strict": False,
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {
                        "type": "string",
                        "description": "Name of the file to be written to",
                    },
                    "contents": {
                        "type": "string",
                        "description": "Text to write to the file",
                    },
                },
                "required": ["filename", "contents"],
            },
        },
    ]

    def provider_settings(self, context: RunContext) -> UNCOpenAISettings:
        """Prefer the per-run model to the environment's configured deployment."""
        return UNCOpenAISettings.from_env(model=context.model)

    async def run(self, instruction: str, context: RunContext) -> str:
        settings = self.provider_settings(context)
        client: AsyncOpenAI = settings.create_async_client()
        atif_path = os.environ.get("AGENTS590_ATIF_PATH")
        recorder = (
            AtifRecorder(
                Path(atif_path), instruction=instruction, model=settings.model, tools=self.tools
            )
            if atif_path
            else None
        )

        input_list: list[Any] = [
            {
                "role": "user",
                "content": instruction,
            }
        ]

        while True:
            response = await client.responses.create(
                model=settings.model,
                tools=self.tools,
                input=input_list,
                store=False,
                background=False,
            )
            input_list += response.output

            tool_calls = [item for item in response.output if item.type == "function_call"]

            if not tool_calls:
                if recorder is not None:
                    recorder.record_response(response, [])
                break

            tool_results: list[tuple[str, str]] = []
            for item in tool_calls:
                name = item.name
                args = json.loads(item.arguments)
                result = self.call_function(name, args, context)
                tool_results.append((item.call_id, result))
                input_list.append(
                    {"type": "function_call_output", "call_id": item.call_id, "output": result}
                )
            if recorder is not None:
                recorder.record_response(response, tool_results)

        return response.output_text

    def call_function(self, name: str, args: dict[str, Any], context: RunContext) -> str:
        """Call the specified function and return its result."""
        print(_tool_call_summary(name, args), flush=True)
        match name:
            case "read_file":
                filename: str = args["filename"]
                return self.read_file(filename)
            case "write_file":
                filename: str = args["filename"]
                contents: str = args["contents"]
                return self.write_file(filename, contents)
            case "run_shell_command":
                command: str = args["command"]
                return self.run_shell_command(command, context)
            case "web_search":
                query: str = args["query"]
                return self.web_search(query)
            case _:
                return "no tool called"

    def web_search(self, query: str) -> str:
        """Search the web using Tavily's HTTP API."""
        api_key = os.environ.get("TAVILY_API_KEY")
        if not api_key:
            return json.dumps({"error": "TAVILY_API_KEY is not set"})

        request = Request(
            "https://api.tavily.com/search",
            data=json.dumps({"query": query}).encode(),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=30) as response:
                return response.read().decode()
        except (OSError, UnicodeError) as error:
            return json.dumps({"error": str(error)})

    def read_file(self, filename: str) -> str:
        """Read a file and return its contents, or a JSON error on failure."""
        try:
            with open(filename) as f:
                contents = f.read()
            return contents
        except (OSError, UnicodeError) as error:
            return json.dumps({"error": str(error)})

    def write_file(self, filename: str, contents: str) -> str:
        """Write to a file and return its full contents afterwards."""
        with open(filename, "w") as f:
            f.write(contents)

        return json.dumps({"filename": filename, "contents": contents})

    def run_shell_command(self, command: str, context: RunContext) -> str:
        """Run a shell command and return its output."""
        try:
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=30,
                cwd=context.cwd,
                check=False,
            )
            return json.dumps(
                {"exit_code": result.returncode, "stdout": result.stdout, "stderr": result.stderr}
            )

        except (OSError, UnicodeError) as error:
            return json.dumps({"error": str(error)})
