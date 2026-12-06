from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import polars as pl
from pydantic import BaseModel, ConfigDict, Field, field_validator

from equity.core.config import Settings
from equity.core.errors import EquityError
from equity.data.storage import SnapshotStore
from equity.domain.ledger import Valuation
from equity.services.intelligence import snapshot_page


class ScenarioRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    shocks: dict[str, Decimal] = Field(default_factory=dict, max_length=100)
    default_equity_shock: Decimal = Field(default=Decimal("-0.10"), ge=-1, le=1)

    @field_validator("shocks")
    @classmethod
    def bounds(cls, value: dict[str, Decimal]) -> dict[str, Decimal]:
        import re

        if any(
            not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,15}", key)
            or not shock.is_finite()
            or not -1 <= shock <= 1
            for key, shock in value.items()
        ):
            raise ValueError("Canonical tickers and finite shocks in [-1,1] required")
        return value


def scenario(value: Valuation, payload: ScenarioRequest) -> dict[str, Any]:
    if value.nav is None:
        raise EquityError("valuation_unavailable", "Complete observed marks required", 503)
    if set(payload.shocks) - {h.symbol for h in value.holdings}:
        raise EquityError("invalid_scenario", "Scenario contains a symbol outside this portfolio")
    changes = [
        {
            "symbol": h.symbol,
            "shock": str(payload.shocks.get(h.symbol, payload.default_equity_shock)),
            "hypothetical_change": str(
                h.market_value * payload.shocks.get(h.symbol, payload.default_equity_shock)
            ),
        }
        for h in value.holdings
        if h.market_value is not None
    ]
    change = sum((Decimal(row["hypothetical_change"]) for row in changes), Decimal(0))
    return {
        "basis": "Hypothetical instantaneous equity shocks; cash unchanged, no probability or forecast",
        "currency": "USD",
        "current_nav": str(value.nav),
        "hypothetical_nav": str(value.nav + change),
        "hypothetical_change": str(change),
        "holdings": changes,
    }


def holding_evidence(
    settings: Settings, symbols: list[str], now: datetime | None = None
) -> dict[str, Any]:
    cutoff = now or datetime.now(UTC)
    evidence, unavailable = [], []
    store = SnapshotStore(settings.data_dir / "curated")
    for symbol in sorted(set(symbols)):
        for dataset, field, days in (
            ("events", "first_publicly_known_at", 7),
            ("news_intelligence", "available_at", 3),
        ):
            try:
                page = snapshot_page(settings, dataset, symbol, cutoff, limit=20)
            except EquityError as exc:
                if exc.status != 503:
                    raise
                unavailable.append({"symbol": symbol, "dataset": dataset})
                continue
            for row in page["data"]:
                if row[field] < cutoff - timedelta(days=days):
                    continue
                evidence.append(
                    {
                        "code": "filing_disclosure"
                        if dataset == "events"
                        else "holding_news_candidate",
                        "symbol": symbol,
                        "available_at": row[field],
                        "source_snapshot": page["snapshot_id"],
                        "source_url": row.get("source_url") or row.get("url"),
                        "evidence_id": row.get("event_id", row.get("article_id")),
                        "description": row.get("description", row.get("headline")),
                        "verification": row["verification"],
                        "action": "REVIEW",
                        "limitation": "Disclosure/news association; materiality, narrative truth and price impact not independently validated",
                    }
                )
        try:
            page = snapshot_page(settings, "financial_indicators", symbol, cutoff, limit=1)
        except EquityError as exc:
            if exc.status != 503:
                raise
            unavailable.append({"symbol": symbol, "dataset": "financial_indicators"})
        else:
            for row in page["data"]:
                if cutoff - row["available_at"] > timedelta(days=200):
                    unavailable.append({"symbol": symbol, "dataset": "financial_indicators_stale"})
                    continue
                for metric in ("revenue_yoy", "net_income_yoy"):
                    if row[metric] is not None and row[metric] < -0.2:
                        evidence.append(
                            {
                                "code": "financial_deterioration_rule",
                                "symbol": symbol,
                                "available_at": row["available_at"],
                                "source_snapshot": page["snapshot_id"],
                                "metric": metric,
                                "value": row[metric],
                                "threshold": -0.2,
                                "action": "REVIEW",
                                "limitation": "Rule on SEC-derived reported growth, not a calibrated default or loss forecast",
                            }
                        )
    try:
        bars = store.current("bars", verify=True)
    except EquityError:
        unavailable.append({"dataset": "bars"})
    else:
        for symbol in sorted(set(symbols)):
            frame = (
                pl.scan_parquet(str(bars / "*.parquet"))
                .filter((pl.col("symbol") == symbol) & (pl.col("session") <= cutoff.date()))
                .sort("session")
                .tail(63)
                .collect(engine="streaming")
            )
            if frame.height == 63:
                drawdown = float(frame["adj_close"][-1] / frame["adj_close"].max() - 1)
                if drawdown <= -0.2:
                    evidence.append(
                        {
                            "code": "holding_drawdown_63",
                            "symbol": symbol,
                            "session": frame["session"][-1],
                            "value": drawdown,
                            "threshold": -0.2,
                            "source_snapshot": bars.name,
                            "action": "REVIEW",
                            "limitation": "Observed adjusted-price drawdown, not forecast",
                        }
                    )
    return {
        "as_of": cutoff,
        "evidence": evidence,
        "unavailable": unavailable,
        "decision": "WAIT",
        "limitations": [
            "Candidate news cannot override investment model approval",
            "Current holdings only; no automatic execution",
        ],
    }


def industry_exposure(settings: Settings, value: Valuation) -> dict[str, Any]:
    if value.nav is None or value.nav <= 0:
        return {"available": False, "reason": "Positive complete NAV required"}
    groups: dict[str, Decimal] = {}
    for holding in value.holdings:
        label = "UNKNOWN"
        try:
            page = snapshot_page(settings, "company_profiles", holding.symbol, limit=1)
            if page["data"]:
                label = page["data"][0]["industry"] or "UNKNOWN"
        except EquityError as exc:
            if exc.status != 503:
                raise
        groups[label] = groups.get(label, Decimal(0)) + (holding.market_value or Decimal(0))
    return {
        "available": True,
        "classification": "Current Finnhub industry, not GICS sector or historical membership",
        "exposures": [
            {"industry": key, "market_value": str(amount), "weight": float(amount / value.nav)}
            for key, amount in sorted(groups.items())
        ],
        "cash_weight": float(value.cash / value.nav),
        "currency": "USD",
    }
