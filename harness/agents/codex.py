"""OpenAI Codex CLI agent wrapper."""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

from harness.agents.base import AgentBase
from harness.models import AgentResult


class CodexAgent(AgentBase):
    """Runs tasks through OpenAI Codex CLI in exec mode."""

    def __init__(self, timeout: int = 300):
        self._timeout = timeout

    @property
    def name(self) -> str:
        return "codex"

    def run(self, prompt: str, work_dir: Path, task_id: str, trial: int) -> AgentResult:
        cmd = [
            "codex", "exec",
            "--full-auto",
            "--json",
            prompt,
        ]

        start = time.monotonic()
        try:
            proc = subprocess.run(
                cmd,
                cwd=work_dir,
                capture_output=True,
                text=True,
                timeout=self._timeout,
            )
            duration = time.monotonic() - start
        except subprocess.TimeoutExpired:
            return AgentResult(
                agent_name=self.name,
                task_id=task_id,
                trial=trial,
                success=False,
                stderr=f"Timed out after {self._timeout}s",
                duration_seconds=self._timeout,
            )

        # Parse Codex JSON output
        raw_output: dict = {}
        token_usage = 0
        n_turns = 0

        if proc.stdout.strip():
            # Codex --json outputs one JSON object per line (JSONL)
            # Take the last line which is the final result
            lines = [l for l in proc.stdout.strip().split("\n") if l.strip()]
            for line in lines:
                try:
                    parsed = json.loads(line)
                    raw_output = parsed
                except json.JSONDecodeError:
                    continue

        return AgentResult(
            agent_name=self.name,
            task_id=task_id,
            trial=trial,
            success=proc.returncode == 0,
            stdout=proc.stdout,
            stderr=proc.stderr,
            token_usage=token_usage,
            n_turns=n_turns,
            duration_seconds=duration,
            raw_output=raw_output,
        )
