from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import polars as pl

from equity.core.config import Settings
from equity.core.universe import SYMBOLS
from equity.data.storage import SnapshotStore, sha256
from equity.data.valuation import valuation_rows
from equity.jobs.financial_inputs import issuer_policy
from equity.jobs.pipelines import raw_json
from equity.providers.adapters import Adapters


def collect_valuations(settings: Settings) -> dict[str, Any]:
    adapter = Adapters(settings)
    rows, raw_files = [], []
    coverage = issuer_policy(settings)
    for symbol in SYMBOLS:
        payload = adapter.finnhub("stock/metric", {"symbol": symbol, "metric": "all"})
        if payload.get("symbol") != symbol or not isinstance(payload.get("metric"), dict):
            raise ValueError("Mismatched valuation source")
        path = raw_json(
            settings,
            "finnhub",
            payload,
            {"symbol": symbol, "endpoint": "stock/metric", "purpose": "valuation_v3"},
        )

        raw_files.append(path)
        rows.extend(
            valuation_rows(
                symbol,
                payload,
                datetime.now(UTC),
                sha256(Path(path)),
                bank=coverage[symbol]["bank_policy"],
            )
        )
    store = SnapshotStore(settings.data_dir / "curated")
    with store.writer(
        "valuations",
        {
            "raw_files": raw_files,
            "definition": "Provider current ratios, never historical/backdated; unreconciled inputs explicit",
        },
    ) as stage:
        pl.DataFrame(rows).write_parquet(stage / "valuations.parquet")
    return {
        "snapshot": store.current("valuations").name,
        "rows": len(rows),
        "coverage": pl.DataFrame(rows).group_by("metric", "status").len().to_dicts(),
    }
