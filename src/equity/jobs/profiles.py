from datetime import UTC, datetime
from typing import Any

import polars as pl

from equity.core.config import Settings
from equity.data.storage import SnapshotStore
from equity.jobs.pipelines import raw_json
from equity.providers.adapters import Adapters


def collect_profiles(settings: Settings, symbols: list[str]) -> dict[str, Any]:
    adapter = Adapters(settings)
    rows, raw = [], []
    for symbol in symbols:
        payload = adapter.finnhub("stock/profile2", {"symbol": symbol})
        if not payload.get("name") or payload.get("ticker") != symbol:
            raise ValueError("Missing or mismatched company profile")
        raw.append(
            raw_json(settings, "finnhub", payload, {"endpoint": "stock/profile2", "symbol": symbol})
        )
        rows.append(
            {
                "symbol": symbol,
                "name": payload["name"],
                "exchange": payload.get("exchange"),
                "currency": payload.get("currency"),
                "industry": payload.get("finnhubIndustry"),
                "observed_at": datetime.now(UTC),
                "source": "Finnhub company profile",
                "historical_classification": False,
            }
        )
    store = SnapshotStore(settings.data_dir / "curated")
    with store.writer(
        "company_profiles",
        {
            "raw_files": raw,
            "classification": "Current Finnhub industry, not historical sector membership",
        },
    ) as stage:
        pl.DataFrame(rows).write_parquet(stage / "profiles.parquet")
    return {
        "companies": len(rows),
        "snapshot": store.current("company_profiles").name,
        "historical_classification": False,
    }
