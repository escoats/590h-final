"""Run both registered agents through the real SDK with mocked HTTP responses."""

import json
from functools import partial
from pathlib import Path
from typing import Any

import httpx
import pytest
from openai import AsyncOpenAI

from agents590 import cli, provider


@pytest.mark.parametrize("agent_name", ["escoats", "charlotte_team"])
def test_agents_edit_validate_and_log_through_cli(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    agent_name: str,
) -> None:
    for name in ("AZURE_OPENAI_DEPLOYMENT", "AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "mock-key")
    monkeypatch.setenv("OPENAI_MODEL", "environment-default")
    trajectory = tmp_path / "trajectory.json"
    metrics = tmp_path / "metrics.jsonl"
    monkeypatch.setenv("AGENTS590_ATIF_PATH", str(trajectory))
    monkeypatch.setenv("AGENTS590_METRICS_PATH", str(metrics))
    requests: list[dict[str, Any]] = []
    outputs: list[list[dict[str, Any]]] = []

    def message(text: str) -> list[dict[str, Any]]:
        return [
            {
                "type": "message",
                "id": "msg",
                "status": "completed",
                "role": "assistant",
                "content": [{"type": "output_text", "text": text, "annotations": []}],
            }
        ]

    def tool(name: str, arguments: dict[str, str], call_id: str) -> list[dict[str, Any]]:
        return [
            {
                "type": "function_call",
                "id": f"fc_{call_id}",
                "call_id": call_id,
                "name": name,
                "arguments": json.dumps(arguments),
                "status": "completed",
            }
        ]

    if agent_name == "charlotte_team":
        outputs.append(
            message(
                json.dumps(
                    {
                        "requirements": ["write result.txt"],
                        "steps": ["write and check"],
                        "files": ["result.txt"],
                        "validation": ["cat result.txt"],
                    }
                )
            )
        )
    outputs.extend(
        [
            tool("write_file", {"filename": "result.txt", "contents": "working"}, "write"),
            tool("run_shell_command", {"command": "cat result.txt"}, "check"),
            message(
                json.dumps(
                    {
                        "changed_files": ["result.txt"],
                        "checks": ["working"],
                        "unresolved_issues": [],
                    }
                )
                if agent_name == "charlotte_team"
                else "done"
            ),
        ]
    )
    if agent_name == "charlotte_team":
        outputs.extend(
            [
                tool("read_file", {"filename": "result.txt"}, "review"),
                message('{"approved": true, "findings": [], "required_fixes": []}'),
            ]
        )

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "id": f"resp_{len(requests)}",
                "object": "response",
                "created_at": 0,
                "status": "completed",
                "output": outputs.pop(0),
                "usage": {
                    "input_tokens": 10,
                    "output_tokens": 5,
                    "total_tokens": 15,
                    "input_tokens_details": {"cached_tokens": 0},
                    "output_tokens_details": {"reasoning_tokens": 0},
                },
            },
        )

    http_client = httpx.AsyncClient(transport=httpx.MockTransport(handle))
    monkeypatch.setattr(provider, "AsyncOpenAI", partial(AsyncOpenAI, http_client=http_client))
    assert (
        cli.main(
            [
                agent_name,
                "--cwd",
                str(tmp_path),
                "--model",
                "openai/run-model",
                "-i",
                "Write working to result.txt and validate it",
            ]
        )
        == 0
    )
    output = capsys.readouterr().out
    assert '"status": "approved"' in output if agent_name == "charlotte_team" else "done" in output
    assert (tmp_path / "result.txt").read_text() == "working"
    assert http_client.is_closed
    assert not outputs
    assert all(
        r["model"] == "run-model" and not r["store"] and not r["background"] for r in requests
    )
    observations = [
        item["output"]
        for r in requests
        for item in r["input"]
        if item.get("type") == "function_call_output"
    ]
    assert any('"exit_code": 0' in item and '"stdout": "working"' in item for item in observations)
    trace = json.loads(trajectory.read_text())
    assert trace["agent"]["name"] == agent_name
    assert trace["final_metrics"]["total_prompt_tokens"] == len(requests) * 10
    roles = {step["extra"]["role"] for step in trace["steps"][1:]}
    assert roles == (
        {"planner", "executor", "reviewer"} if agent_name == "charlotte_team" else {"generalist"}
    )
    events = [json.loads(line) for line in metrics.read_text().splitlines()]
    assert events[-1]["termination_reason"] == (
        "approved" if agent_name == "charlotte_team" else "completed"
    )
    assert events[-1]["output_tokens"] == len(requests) * 5
