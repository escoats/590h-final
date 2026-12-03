"""Compare aggregate outcomes from control and experimental evaluation logs."""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import cast


@dataclass(frozen=True)
class Trial:
    """The outcome fields used from one evaluation result."""

    task: str
    reward: float | None
    errored: bool
    duration_seconds: float | None
    input_tokens: int | None
    output_tokens: int | None
    cached_input_tokens: int | None = None
    job_run: str = ""


@dataclass(frozen=True)
class Summary:
    """Aggregate metrics for a group of trials."""

    trials: int
    job_runs: int
    scored: int
    errors: int
    solved: int
    mean_reward: float
    solve_rate: float
    mean_duration_seconds: float | None
    total_input_tokens: int
    total_cached_input_tokens: int
    total_output_tokens: int
    mean_input_tokens_per_run: float
    mean_cached_input_tokens_per_run: float
    mean_output_tokens_per_run: float


@dataclass(frozen=True)
class MatchedComparison:
    """Task-balanced comparison across tasks present in both groups."""

    tasks: int
    control_mean_reward: float
    experimental_mean_reward: float
    reward_delta: float
    experimental_wins: int
    ties: int
    experimental_losses: int


class _JobSummaryError(ValueError):
    """Signal that a result file is a job summary, not a trial result."""


def _mapping(value: object) -> Mapping[str, object] | None:
    if not isinstance(value, dict):
        return None
    return cast(dict[str, object], value)


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _integer(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _timestamp(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def load_trial(path: Path) -> Trial:
    """Load the relevant fields from a result.json file."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"could not read {path}: {error}") from error
    data = _mapping(raw)
    if data is None:
        raise ValueError(f"expected a JSON object in {path}")

    task = data.get("task_name")
    if not isinstance(task, str) or not task:
        if _integer(data.get("n_total_trials")) is not None:
            raise _JobSummaryError
        raise ValueError(f"missing task_name in {path}")

    verifier_result = _mapping(data.get("verifier_result"))
    rewards = _mapping(verifier_result.get("rewards")) if verifier_result else None
    reward = _number(rewards.get("reward")) if rewards else None

    agent_execution = _mapping(data.get("agent_execution"))
    started_at = _timestamp(agent_execution.get("started_at")) if agent_execution else None
    finished_at = _timestamp(agent_execution.get("finished_at")) if agent_execution else None
    duration = None
    if started_at is not None and finished_at is not None:
        duration = (finished_at - started_at).total_seconds()

    agent_result = _mapping(data.get("agent_result"))
    input_tokens = _integer(agent_result.get("n_input_tokens")) if agent_result else None
    cached_input_tokens = _integer(agent_result.get("n_cache_tokens")) if agent_result else None
    output_tokens = _integer(agent_result.get("n_output_tokens")) if agent_result else None

    return Trial(
        task=task,
        reward=reward,
        errored=data.get("exception_info") is not None,
        duration_seconds=duration,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cached_input_tokens=cached_input_tokens,
    )


def load_group(directory: Path) -> list[Trial]:
    """Recursively load every result.json under a group directory."""
    if not directory.is_dir():
        raise ValueError(f"log directory does not exist: {directory}")
    paths = sorted(directory.rglob("result.json"))
    if not paths:
        raise ValueError(f"no result.json files found under {directory}")
    trials: list[Trial] = []
    for path in paths:
        try:
            trial = load_trial(path)
        except _JobSummaryError:
            continue
        relative_parts = path.relative_to(directory).parts
        job_run = relative_parts[0] if len(relative_parts) > 2 else directory.name
        trials.append(replace(trial, job_run=job_run))
    if not trials:
        raise ValueError(f"no trial result.json files found under {directory}")
    return trials


def summarize(trials: Sequence[Trial]) -> Summary:
    """Aggregate trial outcomes, counting unscored trials as zero reward."""
    rewards = [trial.reward if trial.reward is not None else 0.0 for trial in trials]
    durations = [trial.duration_seconds for trial in trials if trial.duration_seconds is not None]
    input_tokens = [trial.input_tokens for trial in trials if trial.input_tokens is not None]
    cached_input_tokens = [
        trial.cached_input_tokens for trial in trials if trial.cached_input_tokens is not None
    ]
    output_tokens = [trial.output_tokens for trial in trials if trial.output_tokens is not None]
    runs = {trial.job_run for trial in trials}

    def mean_per_run(token_values: Sequence[int | None]) -> float:
        totals = {run: 0 for run in runs}
        for trial, value in zip(trials, token_values, strict=True):
            if value is not None:
                totals[trial.job_run] += value
        return statistics.fmean(totals.values())

    solved = sum(reward > 0 for reward in rewards)
    return Summary(
        trials=len(trials),
        job_runs=len(runs),
        scored=sum(trial.reward is not None for trial in trials),
        errors=sum(trial.errored for trial in trials),
        solved=solved,
        mean_reward=statistics.fmean(rewards),
        solve_rate=solved / len(trials),
        mean_duration_seconds=statistics.fmean(durations) if durations else None,
        total_input_tokens=sum(input_tokens),
        total_cached_input_tokens=sum(cached_input_tokens),
        total_output_tokens=sum(output_tokens),
        mean_input_tokens_per_run=mean_per_run([trial.input_tokens for trial in trials]),
        mean_cached_input_tokens_per_run=mean_per_run(
            [trial.cached_input_tokens for trial in trials]
        ),
        mean_output_tokens_per_run=mean_per_run([trial.output_tokens for trial in trials]),
    )


def compare_matched_tasks(
    control: Sequence[Trial], experimental: Sequence[Trial]
) -> MatchedComparison:
    """Compare per-task mean rewards for tasks represented in both groups."""
    grouped_control: defaultdict[str, list[float]] = defaultdict(list)
    grouped_experimental: defaultdict[str, list[float]] = defaultdict(list)
    for trial in control:
        grouped_control[trial.task].append(trial.reward or 0.0)
    for trial in experimental:
        grouped_experimental[trial.task].append(trial.reward or 0.0)

    tasks = sorted(grouped_control.keys() & grouped_experimental.keys())
    if not tasks:
        raise ValueError("control and experimental groups have no tasks in common")
    control_means = [statistics.fmean(grouped_control[task]) for task in tasks]
    experimental_means = [statistics.fmean(grouped_experimental[task]) for task in tasks]
    deltas = [
        experimental_reward - control_reward
        for control_reward, experimental_reward in zip(
            control_means, experimental_means, strict=True
        )
    ]
    control_mean = statistics.fmean(control_means)
    experimental_mean = statistics.fmean(experimental_means)
    return MatchedComparison(
        tasks=len(tasks),
        control_mean_reward=control_mean,
        experimental_mean_reward=experimental_mean,
        reward_delta=experimental_mean - control_mean,
        experimental_wins=sum(delta > 0 for delta in deltas),
        ties=sum(delta == 0 for delta in deltas),
        experimental_losses=sum(delta < 0 for delta in deltas),
    )


def _format_value(value: object) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:,.2f}"
    if isinstance(value, int):
        return f"{value:,}"
    return str(value)


def _print_human(control: Summary, experimental: Summary, matched: MatchedComparison) -> None:
    rows: list[tuple[str, object, object, object]] = [
        ("Trials", control.trials, experimental.trials, experimental.trials - control.trials),
        (
            "Job runs",
            control.job_runs,
            experimental.job_runs,
            experimental.job_runs - control.job_runs,
        ),
        ("Scored", control.scored, experimental.scored, experimental.scored - control.scored),
        ("Errors", control.errors, experimental.errors, experimental.errors - control.errors),
        ("Solved", control.solved, experimental.solved, experimental.solved - control.solved),
        (
            "Solve rate",
            control.solve_rate,
            experimental.solve_rate,
            experimental.solve_rate - control.solve_rate,
        ),
        (
            "Mean reward",
            control.mean_reward,
            experimental.mean_reward,
            experimental.mean_reward - control.mean_reward,
        ),
        (
            "Mean agent duration (s)",
            control.mean_duration_seconds,
            experimental.mean_duration_seconds,
            None
            if control.mean_duration_seconds is None or experimental.mean_duration_seconds is None
            else experimental.mean_duration_seconds - control.mean_duration_seconds,
        ),
        (
            "Total input tokens",
            control.total_input_tokens,
            experimental.total_input_tokens,
            experimental.total_input_tokens - control.total_input_tokens,
        ),
        (
            "Mean input tokens / run",
            control.mean_input_tokens_per_run,
            experimental.mean_input_tokens_per_run,
            experimental.mean_input_tokens_per_run - control.mean_input_tokens_per_run,
        ),
        (
            "Total cached input tokens",
            control.total_cached_input_tokens,
            experimental.total_cached_input_tokens,
            experimental.total_cached_input_tokens - control.total_cached_input_tokens,
        ),
        (
            "Mean cached input / run",
            control.mean_cached_input_tokens_per_run,
            experimental.mean_cached_input_tokens_per_run,
            experimental.mean_cached_input_tokens_per_run
            - control.mean_cached_input_tokens_per_run,
        ),
        (
            "Total output tokens",
            control.total_output_tokens,
            experimental.total_output_tokens,
            experimental.total_output_tokens - control.total_output_tokens,
        ),
        (
            "Mean output tokens / run",
            control.mean_output_tokens_per_run,
            experimental.mean_output_tokens_per_run,
            experimental.mean_output_tokens_per_run - control.mean_output_tokens_per_run,
        ),
    ]
    headers = ("Metric", "Control", "Experimental", "Delta")
    rendered = [[label, *(_format_value(value) for value in values)] for label, *values in rows]
    widths = [
        max(len(headers[index]), *(len(row[index]) for row in rendered))
        for index in range(len(headers))
    ]
    print("  ".join(header.ljust(widths[index]) for index, header in enumerate(headers)))
    print("  ".join("-" * width for width in widths))
    for row in rendered:
        print(
            row[0].ljust(widths[0]),
            *(row[index].rjust(widths[index]) for index in range(1, 4)),
            sep="  ",
        )

    print(f"\nMatched-task comparison ({matched.tasks} tasks; each task weighted equally)")
    print(f"  Control mean reward:      {matched.control_mean_reward:.3f}")
    print(f"  Experimental mean reward: {matched.experimental_mean_reward:.3f}")
    print(f"  Reward delta:             {matched.reward_delta:+.3f}")
    print(
        "  Experimental W/T/L:      "
        f"{matched.experimental_wins}/{matched.ties}/{matched.experimental_losses}"
    )
    print(
        "\nDuration covers agent execution only. Token means are totals per job run. "
        "Unscored/error trials count as zero reward; solved means reward > 0."
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Compare aggregate outcomes in control and experimental eval logs."
    )
    parser.add_argument("--control", type=Path, default=Path("src/logs/control"))
    parser.add_argument("--experimental", type=Path, default=Path("src/logs/experimental"))
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the comparison CLI."""
    args = _parser().parse_args(argv)
    try:
        control_trials = load_group(args.control)
        experimental_trials = load_group(args.experimental)
        control_summary = summarize(control_trials)
        experimental_summary = summarize(experimental_trials)
        matched = compare_matched_tasks(control_trials, experimental_trials)
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    if args.json:
        print(
            json.dumps(
                {
                    "control": asdict(control_summary),
                    "experimental": asdict(experimental_summary),
                    "matched_tasks": asdict(matched),
                },
                indent=2,
                sort_keys=True,
            )
        )
    else:
        _print_human(control_summary, experimental_summary, matched)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
