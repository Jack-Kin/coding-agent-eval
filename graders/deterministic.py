"""Deterministic grader: runs test commands and checks exit codes."""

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


def grade_tests(
    work_dir: Path,
    command: str,
    timeout: int = 60,
) -> GradeResult:
    """Run a test command and grade based on exit code.

    Args:
        work_dir: Directory containing the agent's output files.
        command: Shell command to execute (e.g., "pytest test_search.py -v").
        timeout: Maximum seconds to wait for the command.

    Returns:
        GradeResult with pass/fail and captured output.
    """
    try:
        result = subprocess.run(
            command,
            shell=True,
            cwd=work_dir,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=_grader_env(),
        )
        passed = result.returncode == 0
        details = result.stdout
        if result.stderr:
            details += f"\n--- stderr ---\n{result.stderr}"

        return GradeResult(
            grader_type="deterministic_tests",
            passed=passed,
            score=1.0 if passed else 0.0,
            details=details.strip(),
        )
    except subprocess.TimeoutExpired:
        return GradeResult(
            grader_type="deterministic_tests",
            passed=False,
            score=0.0,
            details=f"Test command timed out after {timeout}s",
        )
    except Exception as e:
        return GradeResult(
            grader_type="deterministic_tests",
            passed=False,
            score=0.0,
            details=f"Error running tests: {e}",
        )
