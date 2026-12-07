"""Opt-in shadow feature refresh, issuance and settlement; never retrains or approves."""

import json
from datetime import UTC, datetime
from typing import Any
from uuid import NAMESPACE_URL, uuid5

import polars as pl
from sqlalchemy.orm import Session, sessionmaker

from equity.core.clock import completed_session
from equity.core.config import Settings
from equity.core.errors import EquityError
from equity.data.macro import join_macro, macro_timeline
from equity.data.storage import SnapshotStore
from equity.ml.features import temporal_join
from equity.ml.research_v3 import GROUPS, add_filing_features
from equity.ml.technical import advanced_panel
from equity.services.shadow import publish_batch, record_batch, replicate_batch, settle


def refresh_shadow_features(settings: Settings, horizons: list[int]) -> None:
    from equity.jobs.financial_inputs import normalize_cached_financials

    normalize_cached_financials(settings)
    store = SnapshotStore(settings.data_dir / "curated")
    sources = {
        name: store.current(name, verify=True)
        for name in ["bars", "financial_indicators_v3", "macro", "events"]
    }
    bars = (
        pl.scan_parquet(str(sources["bars"] / "*.parquet"))
        .filter(pl.col("session") >= pl.date(2010, 1, 1))
        .limit(settings.max_train_rows + 1)
        .collect(engine="streaming")
    )
    if bars.height > settings.max_train_rows:
        raise ValueError("Shadow feature input exceeds bounded row budget")
    financial = pl.scan_parquet(str(sources["financial_indicators_v3"] / "*.parquet")).collect(
        engine="streaming"
    )
    macro = macro_timeline(
        pl.scan_parquet(str(sources["macro"] / "*.parquet"))
        .filter(pl.col("series") != "VIXCLS")
        .collect(engine="streaming")
    )
    events = pl.scan_parquet(str(sources["events"] / "*.parquet")).collect(engine="streaming")
    for horizon in horizons:
        panel = advanced_panel(bars, horizon)
        panel = temporal_join(
            panel, financial, [c for c in financial.columns if c not in ["symbol", "available_at"]]
        )
        panel = panel.with_columns(
            [
                pl.when(
                    (pl.col("cutoff_at").dt.date() - pl.col("financial_period_end")).dt.total_days()
                    <= 200
                )
                .then(pl.col(c))
                .otherwise(None)
                .alias(c)
                for c in GROUPS["fundamentals"]
            ]
        )
        panel = add_filing_features(join_macro(panel, macro), events)
        with store.writer(
            f"features_v3_{horizon}",
            {
                **{name: p.name for name, p in sources.items()},
                "feature_version": "research-v3",
                "served_at": datetime.now(UTC),
            },
        ) as stage:
            panel.write_parquet(stage / "panel.parquet")


def shadow_tick(settings: Settings, factory: sessionmaker[Session]) -> dict[str, Any]:
    path = settings.state_dir / "candidate-selection-v3.json"
    if not path.exists():
        return {"status": "unavailable", "reason": "No trusted shadow selection configured"}
    selection = json.loads(path.read_text())
    # One issuance batch per selected models and completed market session. Source failures are retained.
    batch = str(
        uuid5(NAMESPACE_URL, str(completed_session()) + json.dumps(selection, sort_keys=True))
    )
    with factory() as session:
        from sqlalchemy import select

        from equity.services.db import ShadowPrediction

        exists = session.scalar(
            select(ShadowPrediction.id).where(ShadowPrediction.batch_id == batch).limit(1)
        )
    refresh_failed = False
    if not exists:
        try:
            refresh_shadow_features(settings, [int(h) for h in selection])
        except (EquityError, ValueError, OSError, KeyError):
            refresh_failed = True
    with factory.begin() as session:
        result = record_batch(session, settings, selection, batch, input_failure=refresh_failed)
    with factory() as session:
        result["replica_snapshot"] = replicate_batch(session, settings, batch)
        result["forecast_snapshot"] = publish_batch(session, settings, batch)
    with factory.begin() as session:
        result["outcomes"] = settle(session, settings)
    return result
