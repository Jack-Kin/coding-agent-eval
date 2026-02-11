"""Abstract base class for coding agent wrappers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from harness.models import AgentResult


class AgentBase(ABC):
    """Interface that all agent wrappers must implement."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable agent name for reports."""
        ...

    @abstractmethod
    def run(self, prompt: str, work_dir: Path, task_id: str, trial: int) -> AgentResult:
        """Execute the agent on a task.

        Args:
            prompt: The task prompt to send to the agent.
            work_dir: Isolated directory containing setup files.
            task_id: Identifier for the current task.
            trial: Trial number (0-indexed).

        Returns:
            AgentResult with execution details.
        """
        ...
