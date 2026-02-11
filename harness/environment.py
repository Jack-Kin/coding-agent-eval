"""Isolated task environment management.

Each trial runs in its own temporary directory to prevent interference.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from harness.models import FileSpec


class TaskEnvironment:
    """Creates and manages an isolated directory for a single trial."""

    def __init__(self, task_id: str, trial: int, base_dir: Path | None = None):
        self.task_id = task_id
        self.trial = trial
        self._base_dir = base_dir
        self._tmpdir: Path | None = None

    @property
    def work_dir(self) -> Path:
        if self._tmpdir is None:
            raise RuntimeError("Environment not set up. Call setup() first.")
        return self._tmpdir

    def setup(self, files: list[FileSpec]) -> Path:
        """Create temp directory and populate it with task files."""
        prefix = f"eval_{self.task_id}_t{self.trial}_"
        if self._base_dir:
            self._base_dir.mkdir(parents=True, exist_ok=True)
            self._tmpdir = Path(tempfile.mkdtemp(prefix=prefix, dir=self._base_dir))
        else:
            self._tmpdir = Path(tempfile.mkdtemp(prefix=prefix))

        for file_spec in files:
            file_path = self._tmpdir / file_spec.path
            file_path.parent.mkdir(parents=True, exist_ok=True)
            file_path.write_text(file_spec.content)

        # Initialize a git repo so agents that require one (e.g. Codex) can work
        subprocess.run(
            ["git", "init", "-q"],
            cwd=self._tmpdir,
            capture_output=True,
        )
        subprocess.run(
            ["git", "add", "."],
            cwd=self._tmpdir,
            capture_output=True,
        )
        subprocess.run(
            ["git", "commit", "-q", "-m", "initial", "--allow-empty"],
            cwd=self._tmpdir,
            capture_output=True,
            env={**__import__("os").environ, "GIT_AUTHOR_NAME": "eval", "GIT_AUTHOR_EMAIL": "eval@test", "GIT_COMMITTER_NAME": "eval", "GIT_COMMITTER_EMAIL": "eval@test"},
        )

        return self._tmpdir

    def get_file_contents(self) -> dict[str, str]:
        """Read all files in the work directory after agent execution."""
        if self._tmpdir is None:
            return {}
        contents: dict[str, str] = {}
        for path in self._tmpdir.rglob("*"):
            if path.is_file():
                rel = str(path.relative_to(self._tmpdir))
                try:
                    contents[rel] = path.read_text()
                except UnicodeDecodeError:
                    contents[rel] = "<binary file>"
        return contents

    def cleanup(self) -> None:
        """Remove the temporary directory."""
        if self._tmpdir and self._tmpdir.exists():
            shutil.rmtree(self._tmpdir, ignore_errors=True)
            self._tmpdir = None

    def __enter__(self) -> TaskEnvironment:
        return self

    def __exit__(self, *_: object) -> None:
        self.cleanup()
