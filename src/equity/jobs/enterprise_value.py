"""Current USD-reported enterprise values; no guessed scaling of unspecified provider units."""

import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import polars as pl
import yfinance as yf

from equity.core.config import Settings
from equity.data.storage import SnapshotStore, atomic_json, sha256
from equity.data.valuation import number
from equity.jobs.financial_inputs import issuer_policy
from equity.jobs.pipelines import raw_json
from equity.providers.http import Budget


def collect_enterprise_values(settings: Settings) -> dict[str, Any]:
    store = SnapshotStore(settings.data_dir / "curated")
    source = store.current("valuations", verify=True)
    rows = pl.read_parquet(source / "valuations.parquet").to_dicts()
    coverage = issuer_policy(settings)
    budget = Budget(settings.state_dir / "provider-budgets.sqlite")
    outcomes = []
    for symbol in sorted({r["symbol"] for r in rows}):
        financial = coverage[symbol]["bank_policy"]
        for row in rows:
            if row["symbol"] == symbol:
                row["bank_policy"] = financial
                if financial and row["metric"] in [
                    "enterprise_value",
                    "ev_ebitda_ttm",
                    "debt_equity",
                    "current_ratio",
                    "free_cash_flow_yield_ttm",
                ]:
                    row.update(
                        value=None,
                        status="unavailable",
                        reason="Industrial enterprise/debt/liquidity/FCF measure suppressed for financial institution",
                    )
        if financial:
            outcomes.append({"symbol": symbol, "status": "not_applicable_financial_institution"})
            continue
        delay = budget.consume("yahoo_info", 30, 1.0)
        if delay:
            time.sleep(delay)
        try:
            payload = yf.Ticker(symbol).get_info()
        except Exception as exc:
            outcomes.append(
                {"symbol": symbol, "status": "unavailable", "error_type": type(exc).__name__}
            )
            continue
        path = raw_json(
            settings, "yahoo_info", payload, {"symbol": symbol, "purpose": "enterprise_value_v3"}
        )
        value = number(payload.get("enterpriseValue"))
        valid = (
            payload.get("currency") == "USD"
            and payload.get("financialCurrency") == "USD"
            and value is not None
            and value > 0
        )
        if valid:
            row = next(
                r for r in rows if r["symbol"] == symbol and r["metric"] == "enterprise_value"
            )
            row.update(
                value=str(value),
                unit="USD",
                status="provider_reported",
                reason="Yahoo enterpriseValue with explicitly matching USD quote and financial currencies; components not independently reconciled",
                source="Yahoo quote information",
                source_field="enterpriseValue",
                source_sha256=sha256(Path(path)),
                available_at=datetime.now(UTC),
                observed_at=datetime.now(UTC),
            )
        outcomes.append(
            {
                "symbol": symbol,
                "status": "provider_reported" if valid else "unavailable_currency_or_value",
                "raw_sha256": sha256(Path(path)),
            }
        )
        atomic_json(settings.state_dir / "ev-collection-progress.json", outcomes)
    with store.writer(
        "valuations",
        {
            "prior_snapshot": source.name,
            "definition": "Current source-reported metrics; EV in verified source USD field; never backdated",
        },
    ) as stage:
        pl.DataFrame(rows).write_parquet(stage / "valuations.parquet")
    report = {
        "source_snapshot": source.name,
        "snapshot": store.current("valuations").name,
        "enterprise_value": outcomes,
        "coverage": pl.DataFrame(rows).group_by("metric", "status").len().to_dicts(),
    }
    atomic_json(Path("docs/reports/valuation-coverage-v3.json"), report)
    return report
