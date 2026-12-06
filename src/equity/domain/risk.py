from typing import Any

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from equity.domain.ledger import Valuation


class RiskLimits(BaseModel):
    """Owner-selected research alert thresholds; no automatic order execution."""

    model_config = ConfigDict(extra="forbid")
    max_position_weight: float = Field(default=0.25, gt=0, le=1)
    max_annual_volatility: float = Field(default=0.35, gt=0, le=3)
    max_daily_var_95: float = Field(default=0.05, gt=0, le=1)


def portfolio_risk(
    value: Valuation, returns: np.ndarray | None = None, limits: RiskLimits | None = None
) -> dict[str, Any]:
    limits = limits or RiskLimits()
    if value.nav is None or value.nav <= 0:
        return {"available": False, "reason": "Complete positive NAV required", "alerts": []}
    weights = {h.symbol: float((h.market_value or 0) / value.nav) for h in value.holdings}
    alerts = [
        {
            "code": "concentration",
            "symbol": s,
            "weight": w,
            "message": "Single-position weight exceeds configured research threshold",
        }
        for s, w in weights.items()
        if w > limits.max_position_weight
    ]
    result: dict[str, Any] = {
        "available": True,
        "weights": weights,
        "cash_weight": float(value.cash / value.nav),
        "herfindahl": sum(w * w for w in weights.values()),
        "alerts": alerts,
        "historical_volatility": None,
        "historical_var_95": None,
        "historical_expected_shortfall_95": None,
    }
    if returns is not None:
        # Returns must already be aligned to holdings in sorted weight-key order; no missing-value fill.
        if (
            returns.ndim != 2
            or returns.shape[1] != len(weights)
            or len(returns) < 60
            or not np.isfinite(returns).all()
        ):
            raise ValueError("At least 60 complete aligned daily observations required")
        daily = returns @ np.array([weights[s] for s in sorted(weights)])
        q = float(np.quantile(daily, 0.05))
        result.update(
            historical_volatility=float(daily.std(ddof=1) * np.sqrt(252)),
            historical_var_95=max(0.0, -q),
            historical_expected_shortfall_95=max(0.0, -float(daily[daily <= q].mean())),
            observations=len(daily),
            methodology="Historical fixed-current-weight proxy; not a forecast",
        )
    if (
        result["historical_volatility"] is not None
        and result["historical_volatility"] > limits.max_annual_volatility
    ):
        alerts.append(
            {
                "code": "historical_volatility",
                "symbol": None,
                "value": result["historical_volatility"],
                "message": "Fixed-current-weight historical volatility exceeds owner threshold",
            }
        )
    if (
        result["historical_var_95"] is not None
        and result["historical_var_95"] > limits.max_daily_var_95
    ):
        alerts.append(
            {
                "code": "historical_var",
                "symbol": None,
                "value": result["historical_var_95"],
                "message": "Historical loss quantile exceeds owner threshold; not a loss forecast",
            }
        )
    result["limits"] = limits.model_dump()
    return result


def daily_nav_metrics(nav: np.ndarray) -> dict[str, float | None]:
    if len(nav) < 2 or not np.isfinite(nav).all() or (nav <= 0).any():
        raise ValueError("Finite positive daily NAV required")
    returns = nav[1:] / nav[:-1] - 1
    sd = float(returns.std(ddof=1)) if len(returns) > 1 else 0.0
    return {
        "total_return": float(nav[-1] / nav[0] - 1),
        "max_drawdown": float((nav / np.maximum.accumulate(nav) - 1).min()),
        "annual_volatility": sd * np.sqrt(252),
        "sharpe_zero_rf": float(returns.mean() / sd * np.sqrt(252)) if sd else None,
    }
