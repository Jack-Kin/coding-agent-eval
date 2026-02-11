"""Core data models for the eval harness."""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


class TaskCategory(enum.Enum):
    BUG_FIX = "bug_fix"
    FEATURE_IMPL = "feature_impl"
    REFACTOR = "refactor"
    TEST_WRITING = "test_writing"
    DEBUGGING = "debugging"


class Difficulty(enum.Enum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


@dataclass
class FileSpec:
    """A file to create in the task environment."""

    path: str
    content: str


@dataclass
class GraderSpec:
    """Specification for a grader to run on the task output."""

    type: str  # deterministic_tests | static_analysis | llm_rubric
    command: str | None = None
    commands: list[str] | None = None
    rubric: str | None = None


@dataclass
class Task:
    """A single evaluation task parsed from YAML."""

    id: str
    description: str
    category: TaskCategory
    difficulty: Difficulty
    setup_files: list[FileSpec]
    prompt: str
    reference_solution: list[FileSpec]
    graders: list[GraderSpec]
    tracked_metrics: list[str] = field(default_factory=list)

    @classmethod
    def from_yaml(cls, path: Path) -> Task:
        """Parse a task from a YAML file."""
        with open(path) as f:
            raw = yaml.safe_load(f)

        task_data = raw["task"]

        setup_files = [
            FileSpec(path=f["path"], content=f["content"])
            for f in task_data["setup"]["files"]
        ]

        ref_files = [
            FileSpec(path=f["path"], content=f["content"])
            for f in task_data["reference_solution"]["files"]
        ]

        graders = []
        for g in task_data["graders"]:
            graders.append(
                GraderSpec(
                    type=g["type"],
                    command=g.get("command"),
                    commands=g.get("commands"),
                    rubric=g.get("rubric"),
                )
            )

        return cls(
            id=task_data["id"],
            description=task_data["description"],
            category=TaskCategory(task_data["category"]),
            difficulty=Difficulty(task_data["difficulty"]),
            setup_files=setup_files,
            prompt=task_data["prompt"],
            reference_solution=ref_files,
            graders=graders,
            tracked_metrics=task_data.get("tracked_metrics", []),
        )


@dataclass
class GradeResult:
    """Result from a single grader."""

    grader_type: str
    passed: bool
    score: float  # 0.0 - 1.0
    details: str = ""


@dataclass
class AgentResult:
    """Result from running an agent on a task."""

    agent_name: str
    task_id: str
    trial: int
    success: bool  # agent exited cleanly
    stdout: str = ""
    stderr: str = ""
    token_usage: int = 0
    n_turns: int = 0
    n_tool_calls: int = 0
    duration_seconds: float = 0.0
    raw_output: dict[str, Any] = field(default_factory=dict)


@dataclass
class TrialResult:
    """Combined result for one trial: agent output + grading."""

    task_id: str
    agent_name: str
    trial: int
    agent_result: AgentResult
    grades: list[GradeResult]

    @property
    def passed(self) -> bool:
        """A trial passes if all graders pass."""
        return all(g.passed for g in self.grades)

    @property
    def overall_score(self) -> float:
        """Average score across all graders."""
        if not self.grades:
            return 0.0
        return sum(g.score for g in self.grades) / len(self.grades)


@dataclass
class TaskResult:
    """All trials for one task × one agent."""

    task_id: str
    agent_name: str
    category: TaskCategory
    difficulty: Difficulty
    trials: list[TrialResult]

    @property
    def n_passed(self) -> int:
        return sum(1 for t in self.trials if t.passed)

    @property
    def pass_rate(self) -> float:
        if not self.trials:
            return 0.0
        return self.n_passed / len(self.trials)

    @property
    def avg_score(self) -> float:
        if not self.trials:
            return 0.0
        return sum(t.overall_score for t in self.trials) / len(self.trials)

    @property
    def avg_tokens(self) -> float:
        if not self.trials:
            return 0.0
        return sum(t.agent_result.token_usage for t in self.trials) / len(self.trials)

    @property
    def avg_turns(self) -> float:
        if not self.trials:
            return 0.0
        return sum(t.agent_result.n_turns for t in self.trials) / len(self.trials)


def load_tasks(tasks_dir: Path) -> list[Task]:
    """Load all task YAML files from the tasks directory."""
    tasks: list[Task] = []
    for yaml_file in sorted(tasks_dir.rglob("*.yaml")):
        tasks.append(Task.from_yaml(yaml_file))
    return tasks
