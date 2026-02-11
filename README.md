# coding-agent-eval

Python harness for benchmarking coding agents on realistic software tasks.

## What It Does

- Runs tasks across categories like bug fixing, feature implementation, refactoring, test writing, and debugging.
- Executes multiple trials per task in isolated temp workspaces.
- Scores outputs with pluggable graders (tests, static checks, rubric-style grading, transcript metrics).
- Produces machine-readable results and a summarized analysis report.

## Repository Layout

```text
coding-agent-eval/
├── tasks/          # Task specs and fixtures
├── harness/        # Runner, models, metrics, environment handling
├── graders/        # Grading implementations
├── run_eval.py     # Main evaluation entrypoint
├── analyze.py      # Result summarization/report generation
└── reports/        # Generated outputs
```

## Quick Start

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
python run_eval.py --help
python analyze.py
```

## Notes

- `reports/` is generated output and is not intended to be versioned.
- Task and grader definitions are designed to be extensible for custom agent evaluations.
