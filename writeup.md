# Evaluation Metrics

Each harness ran the same 50 tasks from `swebench-verified`.

Model: `gpt-5.6-luna`


Research question: can a team of three agents with specific roles (planner, executor, and code reviewer) achieve a higher pass rate on SWEBench evaluations than a single general agent? 

This experiment was motivated by findings in TODO: [paper](link)

Hypothesis: the three-agent team will yield a higher pass rate, but a longer execution time, than the single agent.

We investigated token use, time to complete, and task pass rate.


## Experimental Harness

#### Workflow
```mermaid
flowchart TD
    A([Task]) --> B[Planner Agent]
    B -->|Creates plan| C[Executor Agent]
    C -->|Implements solution| D[Code Reviewer Agent]
    D --> E{Approved?}
    E -->|Yes| F([End Execution])
    E -->|No| G{3 attempts reached?}
    G -->|No - Return feedback| C
    G -->|Yes| F

    classDef agent fill:#dbeafe,stroke:#3b82f6,color:#1e3a8a
    class B,C,D agent
```

#### System Prompts
Role | System Prompt | Tools Available |
-----  | -------- | -------- | 
Planner | Inspect the task and available files. Do not implement changes. | `read_file`, `web_search`
Executor | Implement the task using the plan, run validation and address review findings. Include actual command results in checks. Use tools to inspect directories as needed. | `read_file`, `write_file`, `web_search`, `run_shell_command`
Reviewer | Inspect files against the original task and plan. Do not edit files. Request changes for missing evidence or defects; do not assume reported tests passed. | `read_file`, `web_search`



## Results
The three-agent harness performed significantly better than the single agent, but its runtime was substantially longer.


Per eval-suite run:

Harness | Average task pass rate | Average runtime | Average token use |
------- | ------------------| -------------| --|
Single agent | TODO:  DATA HERE |  |
Three-agent team | TODO | 

## Next Steps

The experimental harness introduced several new factors that could have influenced our results. Further experimentation with these variables is necessary:
- Constrain executor/reviewer loop to give the multi-agent harness fewer attempts.
- In the system prompt, instruct the single-agent harness to plan, execute, and perform code review before submitting its solution.
- Run a broader sample of evaluations to examine if these results generalize across many task types

## Evidence
All ATIF trajectory logs from our evaluation runs are stored in `src/logs`. Instructions to run further evaluations can be found in [RUNNING_EVALS.md](RUNNING_EVALS.md)