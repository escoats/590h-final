"""Check the CLI contract and plugin loading without contacting model services."""

import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from agents590 import cli
from agents590.contracts import RunContext


def test_module_and_console_entrypoints_work_outside_project(tmp_path: Path) -> None:
    commands = [
        [sys.executable, "-m", "agents590"],
        [str(Path(sys.executable).parent / "agents590")],
    ]
    for command in commands:
        result = subprocess.run(
            [*command, "--list"],
            cwd=tmp_path,
            check=True,
            capture_output=True,
            text=True,
        )
        assert {"escoats", "charlotte_team"}.issubset(result.stdout.splitlines())


def test_list_uses_registered_agent_entrypoints(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["--list"]) == 0
    names = capsys.readouterr().out.splitlines()
    assert {"escoats", "charlotte_team"}.issubset(names)
    assert names == sorted(names)


@pytest.mark.parametrize("arguments", [[], ["escoats"], ["escoats", "-i", "  "]])
def test_instruction_is_required(arguments: list[str]) -> None:
    with pytest.raises(SystemExit) as error:
        cli.main(arguments)
    assert error.value.code == 2


def test_unknown_agent_has_a_useful_error(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["missing", "-i", "test"]) == 1
    assert "Unknown agent" in capsys.readouterr().err


def test_cli_passes_instruction_workdir_and_model_to_the_selected_agent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    seen: list[tuple[str, RunContext]] = []

    class RecordingAgent:
        async def run(self, instruction: str, context: RunContext) -> str:
            seen.append((instruction, context))
            return "completed"

    def factory(name: str) -> RecordingAgent:
        assert name == "custom-agent"
        return RecordingAgent()

    monkeypatch.setattr(cli, "create_agent", factory)
    instruction = "A quoted ' instruction; $(still literal)"
    assert (
        cli.main(
            [
                "custom-agent",
                "-i",
                instruction,
                "--cwd",
                str(tmp_path),
                "--model",
                "openai/selected-deployment",
            ]
        )
        == 0
    )
    assert seen == [(instruction, RunContext(cwd=tmp_path, model="openai/selected-deployment"))]
    assert capsys.readouterr().out == "completed\n"


def test_explicit_env_file_preserves_exported_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        cli, "create_agent", lambda name: SimpleNamespace(run=AsyncMock(return_value="done"))
    )
    env_file = tmp_path / ".env"
    env_file.write_text("AGENTS590_TEST_VALUE=from-file\nAGENTS590_NEW_VALUE=new\n")
    monkeypatch.setenv("AGENTS590_TEST_VALUE", "from-shell")
    monkeypatch.delenv("AGENTS590_NEW_VALUE", raising=False)
    assert cli.main(["escoats", "-i", "test", "--env-file", str(env_file)]) == 0
    assert os.environ["AGENTS590_TEST_VALUE"] == "from-shell"
    assert os.environ["AGENTS590_NEW_VALUE"] == "new"


@pytest.mark.parametrize("option", ["--cwd", "--env-file"])
def test_missing_paths_fail_before_loading_an_agent(tmp_path: Path, option: str) -> None:
    with pytest.raises(SystemExit) as error:
        cli.main(["escoats", "-i", "test", option, str(tmp_path / "missing")])
    assert error.value.code == 2
