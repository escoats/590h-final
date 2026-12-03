import json
from pathlib import Path

import pytest

from agents590.eval_comparison import (
    Trial,
    compare_matched_tasks,
    load_group,
    main,
    summarize,
)


def _write_result(
    directory: Path,
    name: str,
    *,
    task: str,
    reward: float | None,
    errored: bool = False,
) -> None:
    result = {
        "task_name": task,
        "verifier_result": None if reward is None else {"rewards": {"reward": reward}},
        "exception_info": {"message": "failed"} if errored else None,
        "started_at": "2026-01-01T00:00:00Z",
        "finished_at": "2026-01-01T00:10:00Z",
        "agent_execution": {
            "started_at": "2026-01-01T00:02:00Z",
            "finished_at": "2026-01-01T00:03:00Z",
        },
        "agent_result": {
            "n_input_tokens": 100,
            "n_cache_tokens": 80,
            "n_output_tokens": 10,
        },
    }
    trial_dir = directory / name
    trial_dir.mkdir(parents=True)
    (trial_dir / "result.json").write_text(json.dumps(result), encoding="utf-8")


def test_summarize_counts_errors_and_unscored_trials_as_unsolved() -> None:
    trials = [
        Trial("one", 1.0, False, 10.0, 100, 10),
        Trial("two", None, True, 30.0, None, None),
    ]

    summary = summarize(trials)

    assert summary.trials == 2
    assert summary.scored == 1
    assert summary.errors == 1
    assert summary.solved == 1
    assert summary.mean_reward == 0.5
    assert summary.solve_rate == 0.5
    assert summary.mean_duration_seconds == 20.0
    assert summary.total_input_tokens == 100
    assert summary.mean_input_tokens_per_run == 100


def test_token_means_aggregate_tasks_within_each_job_run() -> None:
    trials = [
        Trial("a", 1.0, False, None, 100, 10, 80, "run-one"),
        Trial("b", 0.0, False, None, 200, 20, 150, "run-one"),
        Trial("a", 1.0, False, None, 500, 50, 400, "run-two"),
    ]

    summary = summarize(trials)

    assert summary.job_runs == 2
    assert summary.mean_input_tokens_per_run == 400
    assert summary.mean_cached_input_tokens_per_run == 315
    assert summary.mean_output_tokens_per_run == 40


def test_compare_matched_tasks_averages_repeated_trials_per_task() -> None:
    control = [
        Trial("a", 0.0, False, None, None, None),
        Trial("a", 1.0, False, None, None, None),
        Trial("b", 0.0, False, None, None, None),
    ]
    experimental = [
        Trial("a", 1.0, False, None, None, None),
        Trial("b", 0.0, False, None, None, None),
        Trial("only-experimental", 1.0, False, None, None, None),
    ]

    comparison = compare_matched_tasks(control, experimental)

    assert comparison.tasks == 2
    assert comparison.control_mean_reward == 0.25
    assert comparison.experimental_mean_reward == 0.5
    assert comparison.reward_delta == 0.25
    assert (comparison.experimental_wins, comparison.ties, comparison.experimental_losses) == (
        1,
        1,
        0,
    )


def test_load_group_and_json_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    control = tmp_path / "control"
    experimental = tmp_path / "experimental"
    _write_result(control, "run-one/trial-a", task="a", reward=0.0)
    _write_result(experimental, "run-one/trial-a", task="a", reward=1.0)
    (control / "run-one/result.json").write_text(
        json.dumps({"n_total_trials": 1}), encoding="utf-8"
    )

    loaded = load_group(control)
    assert len(loaded) == 1
    assert loaded[0].duration_seconds == 60.0
    assert loaded[0].cached_input_tokens == 80
    assert loaded[0].job_run == "run-one"
    exit_code = main(["--control", str(control), "--experimental", str(experimental), "--json"])

    assert exit_code == 0
    output = json.loads(capsys.readouterr().out)
    assert output["matched_tasks"]["reward_delta"] == 1.0
