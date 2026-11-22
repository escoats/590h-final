"""Exercise escoats trajectory reporting without making model requests."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.request import Request

import pytest

from agents590.contracts import RunContext
from agents590.escoats import EscoatsAgent


def _response(
    output: list[Any], *, text: str, prompt_tokens: int, completion_tokens: int, cached_tokens: int
) -> SimpleNamespace:
    return SimpleNamespace(
        output=output,
        output_text=text,
        usage=SimpleNamespace(
            input_tokens=prompt_tokens,
            output_tokens=completion_tokens,
            input_tokens_details=SimpleNamespace(cached_tokens=cached_tokens),
        ),
    )


def test_run_writes_atif_trajectory_with_aggregate_usage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source.txt"
    source.write_text("tool result")
    tool_call = SimpleNamespace(
        type="function_call",
        call_id="call-1",
        name="read_file",
        arguments=json.dumps({"filename": str(source)}),
    )
    responses = [
        _response([tool_call], text="", prompt_tokens=10, completion_tokens=2, cached_tokens=3),
        _response([], text="finished", prompt_tokens=20, completion_tokens=4, cached_tokens=5),
    ]

    class FakeResponses:
        async def create(self, **kwargs: object) -> SimpleNamespace:
            return responses.pop(0)

    settings = SimpleNamespace(
        model="test-deployment",
        create_async_client=lambda: SimpleNamespace(responses=FakeResponses()),
    )
    agent = EscoatsAgent()
    monkeypatch.setattr(agent, "provider_settings", lambda context: settings)
    trajectory_path = tmp_path / "logs" / "trajectory.json"
    monkeypatch.setenv("AGENTS590_ATIF_PATH", str(trajectory_path))

    output = asyncio.run(agent.run("read the source", RunContext(cwd=tmp_path)))

    assert output == "finished"
    trajectory = json.loads(trajectory_path.read_text())
    assert trajectory["schema_version"] == "ATIF-v1.8"
    assert trajectory["agent"]["name"] == "escoats"
    assert trajectory["agent"]["model_name"] == "test-deployment"
    assert [step["source"] for step in trajectory["steps"]] == ["user", "agent", "agent"]
    assert trajectory["steps"][1]["tool_calls"] == [
        {
            "tool_call_id": "call-1",
            "function_name": "read_file",
            "arguments": {"filename": str(source)},
        }
    ]
    assert trajectory["steps"][1]["observation"]["results"] == [
        {"source_call_id": "call-1", "content": "tool result"}
    ]
    assert trajectory["final_metrics"] == {
        "total_prompt_tokens": 30,
        "total_completion_tokens": 6,
        "total_cached_tokens": 8,
        "total_steps": 3,
    }


def test_read_file_returns_json_error_for_missing_file(tmp_path: Path) -> None:
    result = EscoatsAgent().read_file(str(tmp_path / "missing.txt"))

    error = json.loads(result)
    assert "error" in error
    assert "missing.txt" in error["error"]


def test_read_file_returns_json_error_for_invalid_text_encoding(tmp_path: Path) -> None:
    source = tmp_path / "invalid.txt"
    source.write_bytes(b"\xff")

    result = EscoatsAgent().read_file(str(source))

    error = json.loads(result)
    assert "error" in error


def test_web_search_calls_tavily(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeResponse:
        def __enter__(self) -> "FakeResponse":
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def read(self) -> bytes:
            return b'{"results": [{"title": "Example"}]}'

    captured: dict[str, object] = {}

    def fake_urlopen(request: Request, timeout: int) -> FakeResponse:
        captured["request"] = request
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test")
    monkeypatch.setattr("agents590.escoats.urlopen", fake_urlopen)

    result = EscoatsAgent().web_search("simple query")

    request = captured["request"]
    assert isinstance(request, Request)
    assert request.full_url == "https://api.tavily.com/search"
    assert request.method == "POST"
    assert request.headers["Authorization"] == "Bearer tvly-test"
    assert json.loads(request.data) == {"query": "simple query"}
    assert captured["timeout"] == 30
    assert json.loads(result) == {"results": [{"title": "Example"}]}


def test_web_search_is_exposed_to_agent(monkeypatch: pytest.MonkeyPatch) -> None:
    agent = EscoatsAgent()
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)

    assert any(tool["name"] == "web_search" for tool in agent.tools)
    result = agent.call_function("web_search", {"query": "test"}, RunContext(cwd=Path.cwd()))
    assert json.loads(result) == {"error": "TAVILY_API_KEY is not set"}


def test_call_function_prints_readable_tool_summary(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "example.txt"
    source.write_text("contents")

    EscoatsAgent().call_function("read_file", {"filename": source.name}, RunContext(cwd=tmp_path))

    assert capsys.readouterr().out == '- read_file("example.txt")\n'


def test_tool_summary_omits_large_arguments(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    EscoatsAgent().call_function(
        "write_file",
        {"filename": "result.txt", "contents": "sensitive or very long contents" * 20},
        RunContext(cwd=tmp_path),
    )

    assert capsys.readouterr().out == '- write_file("result.txt")\n'
