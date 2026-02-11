"""Transcript analysis grader: extracts efficiency metrics from agent output."""

from __future__ import annotations

from harness.models import AgentResult, GradeResult


def grade_transcript(agent_result: AgentResult) -> GradeResult:
    """Analyze agent transcript for efficiency metrics.

    This is not a pass/fail grader — it always "passes" but captures
    metrics (turns, tokens, tool calls, duration) for analysis.

    Args:
        agent_result: The agent's execution result.

    Returns:
        GradeResult with efficiency metrics in details.
    """
    metrics = {
        "n_turns": agent_result.n_turns,
        "n_tool_calls": agent_result.n_tool_calls,
        "total_tokens": agent_result.token_usage,
        "duration_seconds": round(agent_result.duration_seconds, 2),
    }

    details_lines = [f"{k}: {v}" for k, v in metrics.items()]

    return GradeResult(
        grader_type="transcript",
        passed=True,  # Transcript grader never fails — it's informational
        score=1.0,
        details="\n".join(details_lines),
    )
