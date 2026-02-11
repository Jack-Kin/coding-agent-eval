"""Statistical metrics for eval results: pass@k and pass^k."""

from __future__ import annotations

from math import comb


def pass_at_k(n_trials: int, n_successes: int, k: int) -> float:
    """Unbiased estimator for pass@k (Chen et al., Codex paper).

    Computes the probability that at least one of k samples passes,
    given that n_successes out of n_trials passed.

    Args:
        n_trials: Total number of trials run.
        n_successes: Number of trials that passed.
        k: Number of samples to consider.

    Returns:
        Probability in [0.0, 1.0].
    """
    if n_trials < k:
        # Not enough trials; fall back to empirical rate
        return min(1.0, n_successes / max(n_trials, 1))
    if n_successes == 0:
        return 0.0
    if n_successes >= n_trials:
        return 1.0
    return 1.0 - comb(n_trials - n_successes, k) / comb(n_trials, k)


def pass_pow_k(n_trials: int, n_successes: int, k: int) -> float:
    """Compute pass^k: probability that ALL k trials succeed.

    This is the reliability metric — how consistently does the agent succeed?

    Args:
        n_trials: Total number of trials run.
        n_successes: Number of trials that passed.
        k: Number of consecutive successes required.

    Returns:
        Probability in [0.0, 1.0].
    """
    if n_trials == 0:
        return 0.0
    per_trial_rate = n_successes / n_trials
    return per_trial_rate ** k
