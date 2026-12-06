from typing import Any

import numpy as np


def event_study(
    stock_returns: np.ndarray,
    market_returns: np.ndarray,
    event_index: int,
    estimation_sessions: int = 120,
    gap: int = 10,
    windows: tuple[int, ...] = (1, 3, 5, 10, 30),
) -> dict[str, Any]:
    """Market-model association, not a causal impact claim. Inputs are aligned session returns.

    event_index must be the first eligible session after verified event availability. Entity/timestamp
    verification belongs upstream. Fit ends strictly before the pre-event gap.
    """
    if (
        len(stock_returns) != len(market_returns)
        or event_index < estimation_sessions + gap
        or event_index + max(windows) > len(stock_returns)
    ):
        raise ValueError("Insufficient uncontaminated event windows")
    start, end = event_index - gap - estimation_sessions, event_index - gap
    y, x = stock_returns[start:end], market_returns[start:end]
    if not np.isfinite(y).all() or not np.isfinite(x).all():
        raise ValueError("Missing pre-event returns")
    if np.var(x) <= 1e-15:
        raise ValueError("Degenerate market returns")
    alpha, beta = np.linalg.lstsq(np.column_stack([np.ones(len(x)), x]), y, rcond=None)[0]
    result = {}
    residual = y - (alpha + beta * x)
    residual_sd = float(np.std(residual, ddof=2))
    intervals = {}
    for window in windows:
        actual = stock_returns[event_index : event_index + window]
        expected = alpha + beta * market_returns[event_index : event_index + window]
        if not np.isfinite(actual).all() or not np.isfinite(expected).all():
            raise ValueError("Incomplete post-event window")
        result[str(window)] = float(np.sum(actual - expected))
        se = residual_sd * np.sqrt(window)
        intervals[str(window)] = [result[str(window)] - 1.96 * se, result[str(window)] + 1.96 * se]
    return {
        "alpha": float(alpha),
        "beta": float(beta),
        "car": result,
        "car_iid_residual_95_intervals": intervals,
        "uncertainty_limit": "Illustrative iid pre-event residual approximation; not clustered event inference",
        "estimation_observations": len(y),
        "estimation_sessions": estimation_sessions,
        "gap_sessions": gap,
        "interpretation": "Historical abnormal-return association; no causal attribution",
        "uncertainty": "Requires clustered multi-event controls before generalization",
    }
