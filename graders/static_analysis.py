"""Static analysis grader: runs ruff and mypy on agent output."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from harness.models import GradeResult


def _grader_env() -> dict[str, str]:
    """Build env dict that puts the current Python's bin dir on PATH."""
    env = os.environ.copy()
    venv_bin = str(Path(sys.executable).parent)
    env["PATH"] = venv_bin + os.pathsep + env.get("PATH", "")
    return env


def grade_static_analysis(
    work_dir: Path,
    commands: list[str],
    timeout: int = 60,
) -> GradeResult:
    """Run static analysis tools and grade based on issue count.

    Args:
        work_dir: Directory containing the agent's output files.
        commands: List of commands to run (e.g., ["ruff check .", "mypy ."]).
        timeout: Maximum seconds per command.

    Returns:
        GradeResult with pass/fail and issue details.
    """
    all_output: list[str] = []
    total_issues = 0
    all_passed = True

    for cmd in commands:
        try:
            result = subprocess.run(
                cmd,
                shell=True,
                cwd=work_dir,
                capture_output=True,
                text=True,
                timeout=timeout,
                env=_grader_env(),
            )
            output = result.stdout.strip()
            if result.stderr.strip():
                output += f"\n{result.stderr.strip()}"

            if result.returncode != 0:
                all_passed = False
                # Count non-empty lines as issues (rough heuristic)
                issue_lines = [l for l in result.stdout.strip().split("\n") if l.strip()]
                total_issues += len(issue_lines)

            all_output.append(f"$ {cmd}\n{output}")
        except subprocess.TimeoutExpired:
            all_passed = False
            all_output.append(f"$ {cmd}\nTimed out after {timeout}s")
        except Exception as e:
            all_passed = False
            all_output.append(f"$ {cmd}\nError: {e}")

    # Score: 1.0 if clean, degrade with issues (min 0.0)
    score = max(0.0, 1.0 - (total_issues * 0.1))

    return GradeResult(
        grader_type="static_analysis",
        passed=all_passed,
        score=score if not all_passed else 1.0,
        details="\n\n".join(all_output),
    )
