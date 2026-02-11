#!/usr/bin/env python3
"""Report generation CLI: aggregates eval results into a markdown comparison report."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

from rich.console import Console

from harness.metrics import pass_at_k, pass_pow_k

console = Console()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate evaluation report from raw results")
    parser.add_argument(
        "--results",
        type=Path,
        default=Path("reports/raw_results.json"),
        help="Path to raw_results.json (default: reports/raw_results.json)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("reports/report.md"),
        help="Output markdown report path (default: reports/report.md)",
    )
    return parser.parse_args()


def generate_report(results: list[dict], k_values: list[int] = [1, 3]) -> str:
    """Generate a markdown report from raw results."""
    lines: list[str] = []
    lines.append("# Coding Agent Eval Report\n")
    lines.append(f"*Generated from {len(results)} task×agent results*\n")

    # Group by agent
    by_agent: dict[str, list[dict]] = defaultdict(list)
    for r in results:
        by_agent[r["agent_name"]].append(r)

    # --- Summary table ---
    lines.append("## Summary\n")
    header = "| Agent | Tasks | " + " | ".join(f"pass@{k}" for k in k_values)
    header += " | " + " | ".join(f"pass^{k}" for k in k_values)
    header += " | Avg Turns | Avg Tokens |"
    lines.append(header)

    sep = "|" + "|".join(["-------"] * (4 + 2 * len(k_values))) + "|"
    lines.append(sep)

    for agent_name, agent_results in sorted(by_agent.items()):
        n_tasks = len(agent_results)

        # Aggregate pass@k across tasks
        pass_k_vals = {}
        pass_pow_k_vals = {}
        for k in k_values:
            task_pass_k = []
            task_pass_pow_k = []
            for r in agent_results:
                pk = pass_at_k(r["n_trials"], r["n_passed"], k)
                ppk = pass_pow_k(r["n_trials"], r["n_passed"], k)
                task_pass_k.append(pk)
                task_pass_pow_k.append(ppk)
            pass_k_vals[k] = sum(task_pass_k) / len(task_pass_k) if task_pass_k else 0
            pass_pow_k_vals[k] = sum(task_pass_pow_k) / len(task_pass_pow_k) if task_pass_pow_k else 0

        avg_turns = sum(r["avg_turns"] for r in agent_results) / n_tasks if n_tasks else 0
        avg_tokens = sum(r["avg_tokens"] for r in agent_results) / n_tasks if n_tasks else 0

        row = f"| {agent_name} | {n_tasks} | "
        row += " | ".join(f"{pass_k_vals[k]:.0%}" for k in k_values)
        row += " | " + " | ".join(f"{pass_pow_k_vals[k]:.0%}" for k in k_values)
        row += f" | {avg_turns:.1f} | {avg_tokens:,.0f} |"
        lines.append(row)

    # --- By Category ---
    lines.append("\n## Results by Category\n")
    categories = sorted(set(r["category"] for r in results))
    cat_header = "| Category | " + " | ".join(
        f"{agent} pass@1" for agent in sorted(by_agent.keys())
    ) + " |"
    lines.append(cat_header)
    lines.append("|" + "|".join(["-------"] * (1 + len(by_agent))) + "|")

    for cat in categories:
        row = f"| {cat} |"
        for agent_name in sorted(by_agent.keys()):
            cat_results = [r for r in by_agent[agent_name] if r["category"] == cat]
            if cat_results:
                pk1_vals = [pass_at_k(r["n_trials"], r["n_passed"], 1) for r in cat_results]
                avg_pk1 = sum(pk1_vals) / len(pk1_vals)
                row += f" {avg_pk1:.0%} |"
            else:
                row += " — |"
        lines.append(row)

    # --- By Difficulty ---
    lines.append("\n## Results by Difficulty\n")
    difficulties = ["easy", "medium", "hard"]
    diff_header = "| Difficulty | " + " | ".join(
        f"{agent} pass@1" for agent in sorted(by_agent.keys())
    ) + " |"
    lines.append(diff_header)
    lines.append("|" + "|".join(["-------"] * (1 + len(by_agent))) + "|")

    for diff in difficulties:
        row = f"| {diff} |"
        for agent_name in sorted(by_agent.keys()):
            diff_results = [r for r in by_agent[agent_name] if r["difficulty"] == diff]
            if diff_results:
                pk1_vals = [pass_at_k(r["n_trials"], r["n_passed"], 1) for r in diff_results]
                avg_pk1 = sum(pk1_vals) / len(pk1_vals)
                row += f" {avg_pk1:.0%} |"
            else:
                row += " — |"
        lines.append(row)

    # --- Per-Task Results ---
    lines.append("\n## Per-Task Results\n")
    task_ids = sorted(set(r["task_id"] for r in results))

    per_task_header = "| Task | Category | Difficulty | " + " | ".join(
        f"{agent} (pass/total)" for agent in sorted(by_agent.keys())
    ) + " |"
    lines.append(per_task_header)
    lines.append("|" + "|".join(["-------"] * (3 + len(by_agent))) + "|")

    for task_id in task_ids:
        task_results = [r for r in results if r["task_id"] == task_id]
        cat = task_results[0]["category"]
        diff = task_results[0]["difficulty"]
        row = f"| {task_id} | {cat} | {diff} |"
        for agent_name in sorted(by_agent.keys()):
            ar = [r for r in task_results if r["agent_name"] == agent_name]
            if ar:
                r = ar[0]
                row += f" {r['n_passed']}/{r['n_trials']} |"
            else:
                row += " — |"
        lines.append(row)

    # --- Failure Analysis ---
    lines.append("\n## Failure Analysis\n")
    for agent_name in sorted(by_agent.keys()):
        failures = [r for r in by_agent[agent_name] if r["n_passed"] == 0]
        if failures:
            lines.append(f"### {agent_name} — Complete Failures ({len(failures)} tasks)\n")
            for r in failures:
                lines.append(f"- **{r['task_id']}** ({r['category']}, {r['difficulty']})")
                # Show first trial's grader details
                if r["trials"] and r["trials"][0]["grades"]:
                    for g in r["trials"][0]["grades"]:
                        if not g["passed"]:
                            detail_preview = g["details"][:150].replace("\n", " ")
                            lines.append(f"  - {g['type']}: {detail_preview}")
            lines.append("")

    lines.append("\n---\n*Report generated by coding-agent-eval*\n")

    return "\n".join(lines)


def main() -> None:
    args = parse_args()

    if not args.results.exists():
        console.print(f"[red]Results file not found: {args.results}[/red]")
        console.print("Run 'python run_eval.py' first to generate results.")
        sys.exit(1)

    with open(args.results) as f:
        results = json.load(f)

    console.print(f"Loaded {len(results)} task×agent results")

    report = generate_report(results)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(report)

    console.print(f"[green]Report written to {args.output}[/green]")
    console.print(f"  {len(report.splitlines())} lines, {len(report):,} chars")


if __name__ == "__main__":
    main()
