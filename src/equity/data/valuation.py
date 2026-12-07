"""Current provider-reported valuations, never backdated or treated as reconciled SEC truth."""

from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

FIELDS = {
    "pe_ttm": ("peTTM", "ratio"),
    "price_sales_ttm": ("psTTM", "ratio"),
    "price_book": ("pb", "ratio"),
    "ev_ebitda_ttm": ("evEbitdaTTM", "ratio"),
    "dividend_yield_ttm": ("currentDividendYieldTTM", "percent"),
    "debt_equity": ("totalDebt/totalEquityQuarterly", "ratio"),
    "current_ratio": ("currentRatioQuarterly", "ratio"),
}


def number(value: Any) -> Decimal | None:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    return result if result.is_finite() else None


def valuation_rows(
    symbol: str, payload: dict[str, Any], observed: datetime, raw_sha256: str, bank: bool = False
) -> list[dict[str, Any]]:
    metrics = payload.get("metric", {})
    rows = []
    for name, (field, unit) in FIELDS.items():
        value = number(metrics.get(field))
        reason = "Provider-reported current ratio; component periods/share basis not independently reconciled"
        if bank and name in ("ev_ebitda_ttm", "current_ratio", "debt_equity"):
            value, reason = (
                None,
                "Conventional industrial measure suppressed for financial institution",
            )
        if value is not None and value < 0 and name in ("pe_ttm", "ev_ebitda_ttm"):
            value, reason = None, "Negative denominator valuation multiple is not meaningful"
        rows.append(
            {
                "symbol": symbol,
                "metric": name,
                "value": str(value) if value is not None else None,
                "unit": unit,
                "status": "provider_reported" if value is not None else "unavailable",
                "reason": reason
                if value is not None or bank
                else "Source field missing or invalid",
                "available_at": observed,
                "observed_at": observed,
                "source": "Finnhub stock/metric",
                "source_field": field,
                "source_sha256": raw_sha256,
                "bank_policy": bank,
                "historical_point_in_time": False,
                "approved": False,
            }
        )
    base = rows[0]
    pfcf = number(metrics.get("pfcfShareTTM"))
    yield_value = Decimal(1) / pfcf if pfcf is not None and pfcf > 0 and not bank else None
    rows.append(
        {
            **base,
            "metric": "free_cash_flow_yield_ttm",
            "value": str(yield_value) if yield_value is not None else None,
            "unit": "fraction",
            "status": "derived_from_provider" if yield_value is not None else "unavailable",
            "source_field": "pfcfShareTTM",
            "reason": "Inverse of reported P/FCF; not independently reconciled"
            if yield_value is not None
            else "Positive reported P/FCF required; suppressed for financial institutions",
        }
    )
    for name, source_field, reason in [
        (
            "enterprise_value",
            "enterpriseValue",
            "Source supplies an EV number without an independently verified currency/unit/component basis; value withheld",
        ),
        (
            "forward_pe",
            "forwardPE",
            "Consensus earnings horizon, contributors and observation vintage not verified; next-quarter EPS cannot be annualized as forward 12-month EPS",
        ),
        (
            "historical_valuation_percentile",
            None,
            "No comparable point-in-time historical valuation series; current ratios cannot be backfilled",
        ),
    ]:
        rows.append(
            {
                **base,
                "metric": name,
                "value": None,
                "unit": "USD" if name == "enterprise_value" else "ratio",
                "status": "unavailable",
                "source_field": source_field,
                "reason": reason,
            }
        )
    return rows


def valuation_percentile(
    history: list[dict[str, Any]],
    current: Decimal,
    cutoff: datetime,
    definition: str,
    minimum_months: int = 24,
) -> Decimal | None:
    # Only directly observed, same-definition monthly observations can establish a percentile.
    known = [
        r
        for r in history
        if r["available_at"] < cutoff and r["definition"] == definition and r["verified"]
    ]
    months = {(r["available_at"].year, r["available_at"].month) for r in known}
    if len(months) < minimum_months:
        return None
    latest = {}
    for row in sorted(known, key=lambda r: r["available_at"]):
        latest[(row["available_at"].year, row["available_at"].month)] = row["value"]
    values = [number(v) for v in latest.values()]
    valid = [v for v in values if v is not None]
    return (
        Decimal(sum(v <= current for v in valid)) / Decimal(len(valid))
        if len(valid) >= minimum_months
        else None
    )
