"""Evaluation runner: orchestrates task execution across agents and trials."""

from __future__ import annotations

import json
import time
from pathlib import Path

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn

from graders.deterministic import grade_tests
from graders.llm_rubric import grade_llm_rubric
from graders.static_analysis import grade_static_analysis
from graders.transcript import grade_transcript
from harness.agents.base import AgentBase
from harness.environment import TaskEnvironment
from harness.models import (
    GradeResult,
    Task,
    TaskResult,
    TrialResult,
)

console = Console()


class EvalRunner:
    """Orchestrates running tasks through agents and grading results."""

    def __init__(
        self,
        agents: list[AgentBase],
        tasks: list[Task],
        n_trials: int = 3,
        results_dir: Path = Path("reports"),
        work_base_dir: Path | None = None,
    ):
        self.agents = agents
        self.tasks = tasks
        self.n_trials = n_trials
        self.results_dir = results_dir
        self.work_base_dir = work_base_dir

    def run_all(self) -> list[TaskResult]:
        """Run all tasks × agents × trials and return results."""
        self.results_dir.mkdir(parents=True, exist_ok=True)
        all_results: list[TaskResult] = []

        total_runs = len(self.tasks) * len(self.agents) * self.n_trials

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console,
        ) as progress:
            overall = progress.add_task("Running evaluations", total=total_runs)

            for task in self.tasks:
                for agent in self.agents:
                    task_result = self._run_task_agent(task, agent, progress, overall)
                    all_results.append(task_result)

        # Save raw results
        self._save_results(all_results)
        return all_results

    def run_single(self, task: Task, agent: AgentBase, trial: int = 0) -> TrialResult:
        """Run a single task × agent × trial. Useful for smoke testing."""
        return self._run_trial(task, agent, trial)

    def _run_task_agent(
        self,
        task: Task,
        agent: AgentBase,
        progress: Progress,
        overall_task_id: object,
    ) -> TaskResult:
        """Run all trials for one task × agent combination."""
        trials: list[TrialResult] = []

        for trial_idx in range(self.n_trials):
            progress.update(
                overall_task_id,
                description=f"{agent.name} | {task.id} | trial {trial_idx + 1}/{self.n_trials}",
            )
            trial_result = self._run_trial(task, agent, trial_idx)
            trials.append(trial_result)
            progress.advance(overall_task_id)

        return TaskResult(
            task_id=task.id,
            agent_name=agent.name,
            category=task.category,
            difficulty=task.difficulty,
            trials=trials,
        )

    def _run_trial(self, task: Task, agent: AgentBase, trial_idx: int) -> TrialResult:
        """Execute a single trial: setup env → run agent → grade → cleanup."""
        env = TaskEnvironment(task.id, trial_idx, self.work_base_dir)

        try:
            work_dir = env.setup(task.setup_files)
            console.print(
                f"  [dim]Trial {trial_idx}: {agent.name} on {task.id} in {work_dir}[/dim]"
            )

            # Run the agent
            agent_result = agent.run(task.prompt, work_dir, task.id, trial_idx)

            # Run graders
            grades = self._grade(task, work_dir, agent_result)

            return TrialResult(
                task_id=task.id,
                agent_name=agent.name,
                trial=trial_idx,
                agent_result=agent_result,
                grades=grades,
            )
        finally:
            env.cleanup()

    def _grade(
        self, task: Task, work_dir: Path, agent_result: object
    ) -> list[GradeResult]:
        """Run all graders for a task on the agent's output."""
        grades: list[GradeResult] = []

        # Build setup file contents map for LLM rubric diffing
        setup_contents = {f.path: f.content for f in task.setup_files}

        for grader_spec in task.graders:
            if grader_spec.type == "deterministic_tests" and grader_spec.command:
                grade = grade_tests(work_dir, grader_spec.command)
                grades.append(grade)

            elif grader_spec.type == "static_analysis" and grader_spec.commands:
                grade = grade_static_analysis(work_dir, grader_spec.commands)
                grades.append(grade)

            elif grader_spec.type == "llm_rubric" and grader_spec.rubric:
                grade = grade_llm_rubric(
                    work_dir,
                    rubric=grader_spec.rubric,
                    task_description=task.description,
                    setup_files=setup_contents,
                )
                grades.append(grade)

        # Always add transcript metrics
        from harness.models import AgentResult as AR
        if isinstance(agent_result, AR):
            grades.append(grade_transcript(agent_result))

        return grades

    def _save_results(self, results: list[TaskResult]) -> None:
        """Persist raw results as JSON for later analysis."""
        output_path = self.results_dir / "raw_results.json"

        serializable = []
        for tr in results:
            serializable.append({
                "task_id": tr.task_id,
                "agent_name": tr.agent_name,
                "category": tr.category.value,
                "difficulty": tr.difficulty.value,
                "n_passed": tr.n_passed,
                "n_trials": len(tr.trials),
                "pass_rate": tr.pass_rate,
                "avg_score": tr.avg_score,
                "avg_tokens": tr.avg_tokens,
                "avg_turns": tr.avg_turns,
                "trials": [
                    {
                        "trial": t.trial,
                        "passed": t.passed,
                        "overall_score": t.overall_score,
                        "agent": {
                            "success": t.agent_result.success,
                            "token_usage": t.agent_result.token_usage,
                            "n_turns": t.agent_result.n_turns,
                            "n_tool_calls": t.agent_result.n_tool_calls,
                            "duration_seconds": t.agent_result.duration_seconds,
                            "stderr": t.agent_result.stderr[:500] if t.agent_result.stderr else "",
                        },
                        "grades": [
                            {
                                "type": g.grader_type,
                                "passed": g.passed,
                                "score": g.score,
                                "details": g.details[:500],  # Truncate for size
                            }
                            for g in t.grades
                        ],
                    }
                    for t in tr.trials
                ],
            })

        output_path.write_text(json.dumps(serializable, indent=2))
        console.print(f"[green]Results saved to {output_path}[/green]")
