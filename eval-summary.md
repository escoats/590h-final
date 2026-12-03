# Evaluation Results Summary

Generated on 2026-12-03 from the evaluation records in
`src/logs/control/` and `src/logs/experimental/`.

## Aggregate comparison

| Metric | Control | Experimental | Experimental - control |
| --- | ---: | ---: | ---: |
| Job runs | 7 | 3 | -4 |
| Trials | 350 | 150 | -200 |
| Scored trials | 297 | 133 | -164 |
| Errored trials | 58 | 27 | -31 |
| Solved trials | 104 | 101 | -3 |
| Mean reward | 0.297 | 0.673 | +0.376 |
| Mean agent execution time (per trial) | 29.90 s | 159.18 s | +129.28 s |
| Mean input tokens per job run | 4,194,113 | 36,052,574 | +31,858,461 |
| Mean cached input tokens per job run | 3,477,689 | 30,004,549 | +26,526,860 |
| Mean output tokens per job run | 66,938 | 338,426 | +271,488 |

Across the 50 tasks represented in both groups, with each task weighted equally,
the experimental mean reward was 0.673 versus 0.297 for control. The experimental
reward delta was +0.376, with 40 task-level wins, 5 ties, and 5 losses.

## Control runs

| Job run | Trials | Scored | Errors | Solved | Mean reward | Mean agent time | Input tokens | Cached input | Output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `2026-11-27__11-47-28` | 50 | 39 | 12 | 14 | 0.280 | 38.85 s | 4,119,502 | 3,436,933 | 62,906 |
| `2026-11-27__14-49-31` | 50 | 40 | 12 | 14 | 0.280 | 34.17 s | 3,919,075 | 3,284,200 | 64,568 |
| `2026-11-27__20-29-40` | 50 | 38 | 13 | 11 | 0.220 | 26.32 s | 3,180,758 | 2,552,654 | 53,985 |
| `2026-11-28__01-56-01` | 50 | 38 | 12 | 11 | 0.220 | 25.85 s | 4,124,802 | 3,420,229 | 67,384 |
| `2026-11-28__10-47-42` | 50 | 42 | 9 | 15 | 0.300 | 26.25 s | 3,714,313 | 3,002,122 | 63,839 |
| `2026-12-02__10-45-13` | 50 | 50 | 0 | 21 | 0.420 | 30.43 s | 6,173,040 | 5,350,273 | 80,218 |
| `2026-12-02__13-08-36` | 50 | 50 | 0 | 18 | 0.360 | 27.84 s | 4,127,301 | 3,297,413 | 75,665 |
| **Aggregate** | **350** | **297** | **58** | **104** | **0.297** | **29.90 s** | **29,358,791** | **24,343,824** | **468,565** |

## Experimental runs

| Job run | Trials | Scored | Errors | Solved | Mean reward | Mean agent time | Input tokens | Cached input | Output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `2026-11-30__12-09-52` | 50 | 46 | 7 | 36 | 0.720 | 153.28 s | 34,000,345 | 28,191,325 | 351,524 |
| `2026-11-30__18-46-57` | 50 | 39 | 16 | 31 | 0.620 | 179.07 s | 28,675,143 | 23,555,577 | 290,932 |
| `2026-12-01__14-36-12` | 50 | 48 | 4 | 34 | 0.680 | 148.69 s | 45,482,234 | 38,266,745 | 372,823 |
| **Aggregate** | **150** | **133** | **27** | **101** | **0.673** | **159.18 s** | **108,157,722** | **90,013,647** | **1,015,279** |

## Metric definitions

- A job run is one timestamped directory containing 50 task trials.
- Unscored trials, including trials that failed before verification, count as zero
  reward and unsolved in the outcome metrics.
- An errored trial can still have a verifier score, so `Scored` and `Errors` are not
  mutually exclusive categories.
- `Mean agent time` uses only `agent_execution.started_at` through
  `agent_execution.finished_at`. It excludes environment setup, agent setup, and
  verifier time. Trials that never began agent execution are excluded from this mean.
- Token columns are summed across all tasks in a job run. Aggregate token means are
  the mean of those job-run totals, not means over individual tasks.
- Cached input tokens are a subset of input tokens, not additional tokens to add to
  the input total.
- `Solved` means verifier reward greater than zero. The observed rewards are binary.

To reproduce the aggregate terminal report, run:

```bash
uv run --locked compare-eval-runs
```
