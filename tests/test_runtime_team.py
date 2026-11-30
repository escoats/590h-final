"""Exercise collaboration and metrics without making model requests."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from agents590.charlotte_team import TeamAgent
from agents590.contracts import RunContext
from agents590.runtime import AgentRuntime, RoleSession
from agents590.tools import AgentTools


def response(text: str, calls: list | None = None) -> SimpleNamespace:
    return SimpleNamespace(
        output=calls or [],
        output_text=text,
        status="completed",
        usage=SimpleNamespace(
            input_tokens=10, output_tokens=5, input_tokens_details=SimpleNamespace(cached_tokens=2)
        ),
    )


@pytest.mark.parametrize("approved", [True, False])
def test_team_routes_repairs_and_records_totals(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, approved: bool
) -> None:
    plan = json.dumps(dict(requirements=[], steps=[], files=[], validation=[]))
    report = json.dumps(dict(changed_files=[], checks=[], unresolved_issues=[]))
    review = json.dumps(dict(approved=approved, findings=[], required_fixes=[]))
    outputs = [response(plan)] + [
        r for _ in range(1 if approved else 3) for r in (response(report), response(review))
    ]
    create = AsyncMock(side_effect=outputs)
    client = SimpleNamespace(responses=SimpleNamespace(create=create), close=AsyncMock())
    settings = SimpleNamespace(model="mock", create_async_client=lambda: client)
    agent = TeamAgent()
    monkeypatch.setattr(agent, "provider_settings", lambda context: settings)
    path = tmp_path / "metrics.jsonl"
    monkeypatch.setenv("AGENTS590_METRICS_PATH", str(path))
    result = json.loads(asyncio.run(agent.run("fix code", RunContext(cwd=tmp_path))))
    assert result["status"] == ("approved" if approved else "repair_limit")
    assert create.await_count == (3 if approved else 7)
    client.close.assert_awaited_once()
    events = [json.loads(line) for line in path.read_text().splitlines()]
    assert events[-1]["input_tokens"] == create.await_count * 10
    assert events[-1]["duration_seconds"] >= 0
    assert {e["role"] for e in events if e["event"] == "model_response"} == {
        "planner",
        "executor",
        "reviewer",
    }
    assert all(t["name"] != "write_file" for t in create.call_args_list[0].kwargs["tools"])
    if not approved:
        history = create.call_args_list[3].kwargs["input"]
        assert sum(item.get("role") == "user" for item in history) == 3


def test_runtime_denies_unavailable_tools_and_resumes(tmp_path: Path) -> None:
    call = SimpleNamespace(type="function_call", name="write_file", arguments="{}", call_id="1")
    client = SimpleNamespace(
        responses=SimpleNamespace(
            create=AsyncMock(
                side_effect=[response("", [call]), response("done"), response("revised")]
            )
        )
    )
    tool = AsyncMock()
    runtime = AgentRuntime(client, "mock", tool)
    session = RoleSession("reviewer", [])

    async def run() -> None:
        assert await runtime.run_role("review", RunContext(cwd=tmp_path), session) == "done"
        assert await runtime.run_role("feedback", RunContext(cwd=tmp_path), session) == "revised"

    asyncio.run(run())
    tool.assert_not_called()
    assert "Tool unavailable" in session.history[2]["output"]
    assert session.history[-1]["content"] == "feedback"


def test_file_tools_honor_context(tmp_path: Path) -> None:
    agent = AgentTools()
    agent.call_function(
        "write_file", {"filename": "result", "contents": "ok"}, RunContext(cwd=tmp_path)
    )
    assert (
        agent.call_function("read_file", {"filename": "result"}, RunContext(cwd=tmp_path)) == "ok"
    )


def test_runtime_records_model_failure_and_missing_usage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "metrics.jsonl"
    monkeypatch.setenv("AGENTS590_METRICS_PATH", str(path))
    no_usage = response("done")
    no_usage.usage = None
    client = SimpleNamespace(
        responses=SimpleNamespace(create=AsyncMock(side_effect=[no_usage, ValueError("failed")]))
    )
    runtime = AgentRuntime(client, "mock", AgentTools().call_function)
    session = RoleSession("generalist", [])

    async def run() -> None:
        await runtime.run_role("task", RunContext(cwd=tmp_path), session)
        with pytest.raises(ValueError, match="failed"):
            await runtime.run_role("again", RunContext(cwd=tmp_path), session)
        runtime.finish("error")

    asyncio.run(run())
    events = [json.loads(line) for line in path.read_text().splitlines()]
    assert next(e for e in events if e["event"] == "model_response")["input_tokens"] is None
    assert any(e["event"] == "model_error" for e in events)
    assert events[-1]["missing_usage_calls"] == 1
    assert events[-1]["termination_reason"] == "error"
    assert len({e["run_id"] for e in events}) == 1
