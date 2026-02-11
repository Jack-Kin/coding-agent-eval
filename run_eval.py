#!/usr/bin/env python3
"""Main entry point for running coding agent evaluations."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rich.console import Console

from harness.agents.claude_code import ClaudeCodeAgent
from harness.agents.codex import CodexAgent
from harness.models import Task, load_tasks
from harness.runner import EvalRunner

console = Console()

AGENT_REGISTRY = {
    "claude_code": lambda: ClaudeCodeAgent(),
    "codex": lambda: CodexAgent(),
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run coding agent evaluations",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""\
Examples:
  # Run all tasks with all agents, 3 trials each
  python run_eval.py

  # Run only bug_fix tasks with Claude Code, 1 trial
  python run_eval.py --category bug_fix --agents claude_code --trials 1

  # Run a single task for smoke testing
  python run_eval.py --task fix-off-by-one_001 --agents claude_code --trials 1

  # Validate task YAML files without running agents
  python run_eval.py --validate-only
""",
    )
    parser.add_argument(
        "--tasks-dir",
        type=Path,
        default=Path("tasks"),
        help="Directory containing task YAML files (default: tasks/)",
    )
    parser.add_argument(
        "--agents",
        nargs="+",
        choices=list(AGENT_REGISTRY.keys()),
        default=list(AGENT_REGISTRY.keys()),
        help="Agents to evaluate (default: all)",
    )
    parser.add_argument(
        "--trials",
        type=int,
        default=3,
        help="Number of trials per task per agent (default: 3)",
    )
    parser.add_argument(
        "--category",
        choices=["bug_fix", "feature_impl", "refactor", "test_writing", "debugging"],
        help="Only run tasks in this category",
    )
    parser.add_argument(
        "--task",
        type=str,
        help="Only run a specific task by ID",
    )
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=Path("reports"),
        help="Directory for output results (default: reports/)",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Only validate task YAML files, don't run agents",
    )
    return parser.parse_args()


def validate_tasks(tasks: list[Task]) -> bool:
    """Validate all loaded tasks and report issues."""
    valid = True
    for task in tasks:
        # Check that grader specs are well-formed
        for g in task.graders:
            if g.type == "deterministic_tests" and not g.command:
                console.print(f"[red]Task {task.id}: deterministic_tests grader missing 'command'[/red]")
                valid = False
            if g.type == "static_analysis" and not g.commands:
                console.print(f"[red]Task {task.id}: static_analysis grader missing 'commands'[/red]")
                valid = False
            if g.type == "llm_rubric" and not g.rubric:
                console.print(f"[red]Task {task.id}: llm_rubric grader missing 'rubric'[/red]")
                valid = False

        # Check reference solution has files
        if not task.reference_solution:
            console.print(f"[yellow]Task {task.id}: no reference solution files[/yellow]")

        console.print(f"  [green]✓[/green] {task.id} ({task.category.value}, {task.difficulty.value})")

    return valid


def main() -> None:
    args = parse_args()

    # Load tasks
    console.print(f"[bold]Loading tasks from {args.tasks_dir}...[/bold]")
    try:
        tasks = load_tasks(args.tasks_dir)
    except Exception as e:
        console.print(f"[red]Failed to load tasks: {e}[/red]")
        sys.exit(1)

    if not tasks:
        console.print("[red]No tasks found. Add YAML files to the tasks/ directory.[/red]")
        sys.exit(1)

    console.print(f"Loaded {len(tasks)} tasks")

    # Filter by category
    if args.category:
        tasks = [t for t in tasks if t.category.value == args.category]
        console.print(f"Filtered to {len(tasks)} {args.category} tasks")

    # Filter by task ID
    if args.task:
        tasks = [t for t in tasks if t.id == args.task]
        if not tasks:
            console.print(f"[red]Task '{args.task}' not found[/red]")
            sys.exit(1)

    # Validate
    console.print("\n[bold]Validating tasks...[/bold]")
    if not validate_tasks(tasks):
        console.print("[red]Validation failed. Fix issues above before running.[/red]")
        sys.exit(1)

    if args.validate_only:
        console.print("\n[green]All tasks valid![/green]")
        return

    # Build agents
    agents = [AGENT_REGISTRY[name]() for name in args.agents]
    agent_names = ", ".join(a.name for a in agents)
    console.print(f"\n[bold]Running evaluation[/bold]")
    console.print(f"  Agents: {agent_names}")
    console.print(f"  Tasks: {len(tasks)}")
    console.print(f"  Trials: {args.trials}")
    console.print(f"  Total runs: {len(tasks) * len(agents) * args.trials}\n")

    # Run
    runner = EvalRunner(
        agents=agents,
        tasks=tasks,
        n_trials=args.trials,
        results_dir=args.results_dir,
    )
    results = runner.run_all()

    # Summary
    console.print("\n[bold]Summary[/bold]")
    for agent_name in args.agents:
        agent_results = [r for r in results if r.agent_name == agent_name]
        if not agent_results:
            continue
        total_passed = sum(r.n_passed for r in agent_results)
        total_trials = sum(len(r.trials) for r in agent_results)
        rate = total_passed / total_trials if total_trials else 0
        console.print(f"  {agent_name}: {total_passed}/{total_trials} trials passed ({rate:.0%})")

    console.print(f"\n[green]Results saved to {args.results_dir}/[/green]")
    console.print("Run 'python analyze.py' to generate the full report.")


if __name__ == "__main__":
    main()
