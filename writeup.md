# COMP 590H Final Project: Single vs. Multi-Agent Performance
__Authors__: [Lizzie Coats](github.com/escoats) & [Charlotte Tsui](github.c)

_Research question_: can a team of three agents with specific roles (planner, executor, and code reviewer) achieve a higher pass rate on SWEBench evaluations than a single general agent? 

_Hypothesis_: the three-agent team will yield a higher pass rate, but a longer execution time, than the single agent.

We ran two harnesses using `gpt-5.6-luna` agianst the first 50 evals in the `swebench-verified` dataset.

This experiment was motivated by findings from [MetaGPT](https://arxiv.org/pdf/2308.00352), a multi-agent framework that mimics the division of responsibilities within software development teams.

We implemented a simplified version with three specialized roles:
- Planner: Analyzes tasks and develops implementation strategies.
- Executor: Implements the proposed solutions.
- Code Reviewer: Evaluates code quality and correctness.


We investigated token use, time to complete, and task pass rate.


## Agent Setup
### Single-Agent Harness
```mermaid 
flowchart LR
    A([Task]) --> B[Agent Works]
    B --> C([End Execution])

    classDef agent fill:#dbeafe,stroke:#3b82f6,color:#1e3a8a
    class B agent
```
No system prompt.

### Three-Agent Harness
```mermaid
flowchart LR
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

Role | System Prompt | Tools Available |
-----  | -------- | -------- | 
Planner | Inspect the task and available files. Do not implement changes. | `read_file`, `web_search`
Executor | Implement the task using the plan, run validation and address review findings. Include actual command results in checks. Use tools to inspect directories as needed. | `read_file`, `write_file`, `web_search`, `run_shell_command`
Reviewer | Inspect files against the original task and plan. Do not edit files. Request changes for missing evidence or defects; do not assume reported tests passed. | `read_file`, `web_search`



## Results
We ran the control agent 7 times and the multi-agent 3 times against the 50 eval tasks. The three-agent harness performed significantly better than the single agent, but its runtime and token use was substantially higher.



Harness | Average task pass rate | Average agent execution time per task (s)  | Mean input tokens / run | Mean cached input / run | Mean output tokens / run
------- | ------------------| -------------| --| ---- | ----- |
Single agent | 0.30 | 29.9 s | 4,193,113 | 3,477,689 | 66,938
Three-agent team | 0.67 | 159.2 s | 36,052,574 | 30,004,549 | 338,426

## Next Steps

The experimental harness introduced several new factors that could have influenced our results. Further experimentation with these variables is necessary:
- Constrain executor/reviewer loop to give the multi-agent harness fewer attempts.
- In the system prompt, instruct the single-agent harness to plan, execute, and perform code review before submitting its solution.
- Run a broader sample of evaluations to examine if these results generalize across many task types

## Steps to Reproduce
Instructions to run further evaluations on each harness setup can be found in [RUNNING_EVALS.md](RUNNING_EVALS.md)
