# 590 agents

Standalone Python 3.12 CLI agents for COMP 590. Each implementation lives in its
own package under `src/agents590/`; all share one CLI and typed interface. This
project owns model configuration and agent logic. The sibling `evals/` project
owns Harbor tasks and adapters. Harbor is not a dependency of this package.

## Setup and usage

```sh
uv sync --locked
uv run agents590 --list
uv run agents590 krisj_echo -i "Hello from the CLI"
uv run python -m agents590 krisj_echo --instruction "The same shared entry point"
```

`-i` / `--instruction` passes one instruction. `--cwd` selects an existing working
directory, `--model` overrides the agent's model, and `--env-file` explicitly loads
configuration without overriding variables already exported in the shell.

The `krisj_echo` agent returns the instruction without tools or API requests. The
`krisj_starter` agent is the migrated course scaffold: its model/tool loop intentionally
raises `NotImplementedError` until implemented. Its settings already support
per-run model overrides through `RunContext.model`.

For use outside this checkout:

```sh
uv tool install --editable /absolute/path/to/590_agents
agents590 krisj_echo -i "An instruction from another project"
```

Changes to implementation source are picked up by new invocations. Reinstall or
run `uv sync` after changing entry-point registrations in `pyproject.toml`.

## Add an agent

1. Create a package such as `src/agents590/my_agent/`.
2. Implement a no-argument class with `async run(instruction: str, context:
   RunContext) -> str`. Honor `context.cwd` when executing tools and use
   `context.model` for the explicit model override.
3. Register `my-agent = "agents590.my_agent:MyAgent"` under
   `[project.entry-points."agents590.agents"]`, then run `uv sync`.
4. Add pytest tests and run `make check` and `make test`.

`agents590 my-agent -i "..."` and `python -m agents590 my-agent -i "..."`
then use the same implementation. Entry points also allow separately installed
packages to register additional agents. Duplicate names produce an error.

## UNC Azure configuration

```sh
cp .env.example .env
# Fill in your UNC subscription key and an enabled deployment alias.
uv run agents590 krisj_starter --env-file .env --model openai/YOUR_DEPLOYMENT -i "..."
```

The coding loop remains a scaffold. To explicitly make one billable connectivity
request through the migrated smoke command, run `make smoke`.

| Setting | Azure alias (takes precedence) | Meaning |
| --- | --- | --- |
| `OPENAI_API_KEY` | `AZURE_OPENAI_API_KEY` | UNC subscription key |
| `OPENAI_MODEL` | `AZURE_OPENAI_DEPLOYMENT` | Default deployment alias |
| `OPENAI_ENDPOINT` | `AZURE_OPENAI_ENDPOINT` | HTTPS origin; defaults to `https://azureaiapi.cloud.unc.edu` |

The explicit `--model` wins over environment defaults. The provider removes an
optional `openai/` prefix, preserves the deployment alias, and sends standard
OpenAI SDK requests to the UNC `/openai/v1/` gateway with bearer authentication.
Requests use `store=False` and `background=False`. Blank explicit settings fail;
public OpenAI endpoints are rejected. `OPENAI_BASE_URL` is ignored because the
client sets its base URL explicitly. Keep `.env` private; it is excluded from
Git and built wheels.

This configuration was migrated from `evals/src/coding_agent/provider.py`, whose
UNC routing was checked against LearnWithAI revision
`5c239db1b27abdb28c1969fbb1046ee0d700ea53`. Tests use mocked HTTP transports.

## Development

```sh
make check  # Ruff lint/format and Pyright static type checking
make test   # pytest, with no live model requests
```

VS Code recommends Python, Pylance, and Ruff. Pylance and the Pyright CLI share
the strict `[tool.pyright]` configuration in `pyproject.toml`; VS Code uses
`.venv/bin/python`. Python source is annotated and the distribution includes
`py.typed`. `make clean` removes generated caches and build output while keeping
the virtual environment and `.env`.

## Evaluate through Harbor

The sibling `evals/` repository supplies the generic installed-agent adapter:

```sh
cd ../evals
make agent AGENT=krisj_echo
make agent AGENT=my-agent MODEL=openai/YOUR_DEPLOYMENT ENV_FILE=../590_agents/.env
```

The second command requires that agent to be registered and implemented and may
make billable model requests. The adapter uploads a source snapshot containing
the package metadata, README, and `src/`, installs its locked runtime dependencies in an isolated sandbox
virtual environment, and invokes `python -m agents590 <agent> -i <instruction>`.
Credentials are read from the explicit environment file on the host and passed
as process environment values; the file itself is not uploaded. New agents need
no new Harbor adapter.

## Shared runtime and three-role team

`escoats` and `charlotte_team` are independent agent implementations that compose
`AgentTools` (shared tool definitions and execution) and `AgentRuntime` (model loop,
role histories and logging). Neither agent inherits from the other. Provider
configuration stays in `UNCOpenAISettings`; the shared CLI still owns selection,
arguments and environment loading.

Both agents use the same resumable model/tool runtime. The team
runs planner → executor → reviewer, with up to two executor repair cycles. Each
role retains its own history. Handoffs are validated JSON objects. Only the
executor can write files or run shell commands; the planner and reviewer can
read files and search the web. The reviewer relies on the executor's recorded
validation results and can request additional checks. Approval is an internal
judgment, not an external benchmark success result. Invalid handoffs fail the run.

```sh
uv run agents590 charlotte_team --env-file .env --model openai/YOUR_DEPLOYMENT -i "Your task"
AGENTS590_METRICS_PATH=/tmp/team-metrics.jsonl uv run agents590 charlotte_team -i "Your task"
```

Optional `AGENTS590_METRICS_PATH` appends JSONL events grouped by a unique run ID:
model calls (role, elapsed seconds, input/output/cached tokens), tool results,
handoffs, reviews, errors, and run totals with termination reason. Missing usage
is recorded as null and counted in totals rather than treated as measured zero.
Input counts include cached tokens; output usage includes any provider-reported
reasoning tokens. Run time includes model requests, tools and orchestration;
model-call time excludes tools. No token ceiling or overall deadline is enforced.
Existing per-request and shell timeouts remain. Logs contain task/tool contents;
choose a private output location outside the evaluated workspace.

`AGENTS590_ATIF_PATH` still writes a trajectory for either agent, now with role
metadata. Research metrics and trajectory files are independent. A run ending at
the repair limit returns status `repair_limit`, not approval. Use the sibling
evaluation repository to determine actual task success.
