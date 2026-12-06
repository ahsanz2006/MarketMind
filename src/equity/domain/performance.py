from datetime import date

import numpy as np
from scipy.optimize import brentq


def modified_dietz(
    start_value: float, end_value: float, flows: list[tuple[float, float]]
) -> float | None:
    """(amount, remaining_fraction) external flows; deposits positive. Approximation, not exact TWR."""
    if not np.isfinite([start_value, end_value]).all() or any(
        not np.isfinite([amount, weight]).all() or not 0 <= weight <= 1 for amount, weight in flows
    ):
        raise ValueError("Finite values and within-period flow weights required")
    denominator = start_value + sum(amount * weight for amount, weight in flows)
    if denominator <= 0:
        return None
    return (end_value - start_value - sum(amount for amount, _ in flows)) / denominator


def xirr(cashflows: list[tuple[date, float]]) -> float:
    """Investor cash outflows negative, final liquidation value positive.

    Require one sign change to avoid silently selecting among multiple economic roots.
    """
    flows = sorted(cashflows)
    values = np.array([value for _, value in flows], dtype=float)
    if len(flows) < 2 or not np.isfinite(values).all() or not (values.min() < 0 < values.max()):
        raise ValueError("Finite positive and negative investor cashflows required")
    signs = np.sign(values[values != 0])
    if np.count_nonzero(signs[1:] != signs[:-1]) != 1:
        raise ValueError("Multiple sign changes: money-weighted return may have multiple roots")
    years = np.array([(day - flows[0][0]).days / 365.25 for day, _ in flows])
    if years.max() == 0:
        raise ValueError("Cashflows span no time")

    def npv(rate: float) -> float:
        return float(np.sum(values / np.power(1 + rate, years)))

    if npv(-0.9999) * npv(1000) >= 0:
        raise ValueError("No unique return root inside configured bracket")
    return float(brentq(npv, -0.9999, 1000))
