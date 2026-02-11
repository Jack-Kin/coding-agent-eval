"""Claude Code agent wrapper using CLI headless mode."""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

from harness.agents.base import AgentBase
from harness.models import AgentResult


class ClaudeCodeAgent(AgentBase):
    """Runs tasks through Claude Code via `claude -p` with JSON output."""

    def __init__(self, model: str = "sonnet", timeout: int = 300):
        self._model = model
        self._timeout = timeout

    @property
    def name(self) -> str:
        return "claude_code"

    def run(self, prompt: str, work_dir: Path, task_id: str, trial: int) -> AgentResult:
        cmd = [
            "claude",
            "-p", prompt,
            "--output-format", "json",
            "--permission-mode", "bypassPermissions",
        ]
        if self._model:
            cmd.extend(["--model", self._model])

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

        # Parse JSON output
        token_usage = 0
        n_turns = 0
        n_tool_calls = 0
        raw_output: dict = {}

        if proc.stdout.strip():
            try:
                raw_output = json.loads(proc.stdout)
                # Claude Code JSON output: {type, num_turns, usage, total_cost_usd, ...}
                n_turns = raw_output.get("num_turns", 0)

                usage = raw_output.get("usage", {})
                token_usage = (
                    usage.get("input_tokens", 0)
                    + usage.get("output_tokens", 0)
                    + usage.get("cache_read_input_tokens", 0)
                    + usage.get("cache_creation_input_tokens", 0)
                )
            except json.JSONDecodeError:
                pass

        return AgentResult(
            agent_name=self.name,
            task_id=task_id,
            trial=trial,
            success=proc.returncode == 0,
            stdout=proc.stdout,
            stderr=proc.stderr,
            token_usage=token_usage,
            n_turns=n_turns,
            n_tool_calls=n_tool_calls,
            duration_seconds=duration,
            raw_output=raw_output,
        )
