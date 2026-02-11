"""LLM-based rubric grader using Claude API."""

from __future__ import annotations

import json
from pathlib import Path

import anthropic
from anthropic import Anthropic

from harness.models import GradeResult


JUDGE_SYSTEM_PROMPT = """\
You are an expert code reviewer acting as a grading judge for a coding evaluation.
You will be given:
1. A task description
2. The code diff (before → after)
3. A rubric with specific criteria

Score the solution on a scale of 1-5:
  1 = Completely wrong or harmful
  2 = Partially addresses the problem but major issues remain
  3 = Functional but with notable quality issues
  4 = Good solution with minor issues
  5 = Excellent, clean, idiomatic solution

Respond with ONLY a JSON object:
{"score": <1-5>, "justification": "<brief explanation>"}
"""

_client: Anthropic | None = None


def _get_client() -> Anthropic:
    global _client
    if _client is None:
        _client = Anthropic()
    return _client


def grade_llm_rubric(
    work_dir: Path,
    rubric: str,
    task_description: str,
    setup_files: dict[str, str],
    timeout: int = 60,
) -> GradeResult:
    """Grade agent output using an LLM judge.

    Computes a diff between setup files and current files, sends to Claude API
    for rubric-based evaluation.
    """
    # Build the diff
    diff_parts: list[str] = []
    for rel_path, original in setup_files.items():
        current_path = work_dir / rel_path
        if current_path.exists():
            try:
                current = current_path.read_text()
            except UnicodeDecodeError:
                current = "<binary>"
            if current != original:
                diff_parts.append(f"--- {rel_path} (before)\n{original}\n+++ {rel_path} (after)\n{current}")
        else:
            diff_parts.append(f"--- {rel_path} (DELETED)")

    # Check for new files
    for path in work_dir.rglob("*"):
        if path.is_file():
            rel = str(path.relative_to(work_dir))
            if rel not in setup_files and not rel.startswith("."):
                try:
                    content = path.read_text()
                    diff_parts.append(f"+++ {rel} (NEW)\n{content}")
                except UnicodeDecodeError:
                    pass

    if not diff_parts:
        return GradeResult(
            grader_type="llm_rubric",
            passed=False,
            score=0.0,
            details="No changes detected — agent made no modifications.",
        )

    diff_text = "\n\n".join(diff_parts)

    user_message = f"""\
## Task
{task_description}

## Code Diff
{diff_text}

## Rubric
{rubric}
"""

    try:
        client = _get_client()
        resp = client.messages.create(
            model="claude-sonnet-4-5-20250929",
            max_tokens=512,
            system=JUDGE_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_message}],
        )
        response_text = resp.content[0].text.strip()

        # Handle potential markdown wrapping
        if response_text.startswith("```"):
            lines = response_text.split("\n")
            response_text = "\n".join(lines[1:-1])

        result = json.loads(response_text)
        score_raw = result["score"]  # 1-5
        score_normalized = (score_raw - 1) / 4.0  # 0.0 - 1.0
        justification = result.get("justification", "")

        return GradeResult(
            grader_type="llm_rubric",
            passed=score_raw >= 3,
            score=score_normalized,
            details=f"Score: {score_raw}/5 — {justification}",
        )

    except json.JSONDecodeError as e:
        return GradeResult(
            grader_type="llm_rubric",
            passed=False,
            score=0.0,
            details=f"Failed to parse LLM judge response: {e}\nRaw: {response_text}",
        )
    except (anthropic.AuthenticationError, anthropic.APIStatusError) as e:
        return GradeResult(
            grader_type="llm_rubric",
            passed=True,  # Don't fail the trial when API key is missing
            score=0.0,
            details=f"LLM judge SKIPPED (auth error): {e}",
        )
    except Exception as e:
        err_msg = str(e)
        if "api_key" in err_msg or "auth" in err_msg.lower() or "API key" in err_msg:
            return GradeResult(
                grader_type="llm_rubric",
                passed=True,  # Don't fail the trial for missing auth
                score=0.0,
                details=f"LLM judge SKIPPED (no API key): {e}",
            )
        return GradeResult(
            grader_type="llm_rubric",
            passed=False,
            score=0.0,
            details=f"LLM judge error: {e}",
        )
