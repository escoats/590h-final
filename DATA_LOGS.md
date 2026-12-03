# Shared evaluation data

This branch archives evaluation results. Agent implementation changes belong on code branches.

## Add a run

Use `runs/<contributor>/<YYYY-MM-DD>_<agent>_<unique-run-id>/`.
Copy `analysis/metadata.example.json` to `metadata.json` in that directory and fill it in.
Copy the complete Harbor job directory into `harbor/`, preserving config.json,
result.json, trial directories, verifier outputs, and agent trajectories.
Place optional custom research events in `metrics.jsonl` beside `metadata.json`.
Record unavailable fields as null; never substitute a guessed value.

Before staging, inspect logs for credentials, private task content, and large files.
Never add .env files or API keys. Keep large recordings externally and record their
private storage location in metadata. Raw run directories are immutable after upload;
use a new run ID for corrections or repeats.

## Collaborate

From this worktree, pull with `git pull --rebase origin data-logs` before adding data.
Stage only your run directory, commit, and push with `git push origin data-logs`.
On another machine, first fetch origin, then use:

```sh
git worktree add ../590h-data-logs --track -b data-logs origin/data-logs
```

Keep code_commit set to the source commit evaluated, not the data branch commit.
Use the same dataset version and explicit task IDs for paired agent comparisons.

## Consolidate and analyze

```sh
python analysis/consolidate.py
```

This writes ignored `analysis/generated/runs.json`, containing each run's metadata,
unaltered Harbor aggregate results, and custom run_end events. It rejects duplicate
research run IDs within a run and malformed inputs rather than silently dropping them.
Missing Harbor results and missing metrics remain null. Regenerate after pulling new runs.
Custom research run IDs are not automatically joined to Harbor trials.

For analysis, pair trial results by dataset version and task ID; report verifier
successes, verifier failures, infrastructure errors, and missing results separately.
Report sample counts and missing token usage. Do not treat reviewer approval or a
custom runtime termination reason as benchmark success. Use trial-level data under
harbor/ for pass rates and paired comparisons; aggregate means alone cannot establish
which tasks overlap. Repeated runs are separate observations, not extra unique tasks.
