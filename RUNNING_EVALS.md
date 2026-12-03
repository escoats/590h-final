# Setup

In the top level of the `agent_evals` sibling repo, create a new file named `amd64-compose.yaml` with these contents:
```
services:
  main:
    platform: linux/amd64
    build:
      platforms:
        - linux/amd64
```

# Running evals

Replace `package_path` and `env_file` with the paths on your machine.

For the control agent (escoats):
```
cd ../agent_evals
DOCKER_DEFAULT_PLATFORM=linux/amd64 \
uv run --locked harbor run \
  -d swebench-verified \
  -a eval_adapters.local:LocalCliAgent \
  --ak agent=escoats \
  --ak package_path=/Users/lizziecoats/UNC/fall-26/comp-590h/590h-final \
  --ak env_file=/Users/lizziecoats/UNC/fall-26/comp-590h/590h-final/.env \
  --env docker \
  --n-tasks 50 \
  --n-concurrent 1
```

For the experimental setup (charlotte_team):
```
cd ../agent_evals
DOCKER_DEFAULT_PLATFORM=linux/amd64 \
uv run --locked harbor run \
  -d swebench-verified \
  -a eval_adapters.local:LocalCliAgent \
  --ak agent=charlotte_team \
  --ak package_path=/Users/lizziecoats/UNC/fall-26/comp-590h/590h-final \
  --ak env_file=/Users/lizziecoats/UNC/fall-26/comp-590h/590h-final/.env \
  --env docker \
  --n-tasks 50 \
  --n-concurrent 1
```
