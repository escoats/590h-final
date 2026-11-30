"""Test shared tools without model or network requests."""

import json
from pathlib import Path
from urllib.request import Request

import pytest

from agents590.contracts import RunContext
from agents590.tools import AgentTools


def test_read_file_returns_json_error_for_missing_file(tmp_path: Path) -> None:
    result = AgentTools().read_file(str(tmp_path / "missing.txt"))

    error = json.loads(result)
    assert "error" in error
    assert "missing.txt" in error["error"]


def test_read_file_returns_json_error_for_invalid_text_encoding(tmp_path: Path) -> None:
    source = tmp_path / "invalid.txt"
    source.write_bytes(b"\xff")

    result = AgentTools().read_file(str(source))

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
    monkeypatch.setattr("agents590.tools.urlopen", fake_urlopen)

    result = AgentTools().web_search("simple query")

    request = captured["request"]
    assert isinstance(request, Request)
    assert request.full_url == "https://api.tavily.com/search"
    assert request.method == "POST"
    assert request.headers["Authorization"] == "Bearer tvly-test"
    assert json.loads(request.data) == {"query": "simple query"}
    assert captured["timeout"] == 30
    assert json.loads(result) == {"results": [{"title": "Example"}]}


def test_web_search_is_exposed_to_agent(monkeypatch: pytest.MonkeyPatch) -> None:
    agent = AgentTools()
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)

    assert any(tool["name"] == "web_search" for tool in agent.definitions)
    result = agent.call_function("web_search", {"query": "test"}, RunContext(cwd=Path.cwd()))
    assert json.loads(result) == {"error": "TAVILY_API_KEY is not set"}


def test_call_function_prints_readable_tool_summary(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "example.txt"
    source.write_text("contents")

    AgentTools().call_function("read_file", {"filename": source.name}, RunContext(cwd=tmp_path))

    assert capsys.readouterr().out == '- read_file("example.txt")\n'


def test_tool_summary_omits_large_arguments(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    AgentTools().call_function(
        "write_file",
        {"filename": "result.txt", "contents": "sensitive or very long contents" * 20},
        RunContext(cwd=tmp_path),
    )

    assert capsys.readouterr().out == '- write_file("result.txt")\n'
