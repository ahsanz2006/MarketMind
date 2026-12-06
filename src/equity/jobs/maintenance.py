"""Small scheduled orchestration, always executed under run_job's analytics lease."""

import json
from datetime import UTC, datetime
from typing import Any

import polars as pl
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from equity.core.config import Settings
from equity.core.errors import EquityError
from equity.data.financials import financial_timeline, reconcile_cumulative
from equity.data.storage import SnapshotStore
from equity.jobs.features import build_intelligence_features
from equity.services.db import Portfolio, RateBucket
from equity.services.history import capture_valuation
from equity.services.research import ResearchService


def reconcile_statements(settings: Settings) -> dict[str, Any]:
    store = SnapshotStore(settings.data_dir / "curated")
    source = store.current("statements", verify=True)
    source_meta = json.loads((source / "manifest.json").read_text())["metadata"]
    metadata = {
        "statements_snapshot": source.name,
        "definition_version": "financial-v2",
        "availability": "SEC acceptance or next-day filing-date proxy",
    }
    count = 0
    with (
        store.writer("financial_indicators", metadata) as stage,
        store.writer("derived_statements", metadata) as derived_stage,
    ):
        for file in source.glob("*.parquet"):
            facts = pl.read_parquet(file)
            bank = source_meta.get("bank_policy", {}).get(file.stem)
            if bank is None:
                # Legacy snapshots: this source concept itself identifies a net-interest definition.
                bank = facts.filter(pl.col("concept") == "RevenuesNetOfInterestExpense").height > 0
            financial_timeline(facts, bool(bank)).write_parquet(stage / file.name)
            derived = reconcile_cumulative(facts)
            if derived.is_empty():
                derived = pl.DataFrame(
                    schema={**facts.schema, "calculated_value": pl.String, "derivation": pl.String}
                )
            derived.write_parquet(derived_stage / file.name)
            count += 1
    return {"companies": count, "statements_snapshot": source.name}


def refresh_intelligence_features(settings: Settings) -> dict[str, Any]:
    return {str(horizon): build_intelligence_features(settings, horizon) for horizon in (7, 30, 90)}


def valuation_tick(settings: Settings, factory: sessionmaker[Session]) -> dict[str, Any]:
    now = datetime.now(UTC)
    with factory.begin() as session:
        session.execute(delete(RateBucket).where(RateBucket.expires_at < now))
        query = select(Portfolio.id, Portfolio.owner_id)
        if settings.auth_mode == "local":
            query = query.where(Portfolio.owner_id == settings.owner_id)
        portfolios = list(session.execute(query))
    recorded, unavailable = 0, 0
    research = ResearchService(settings)
    for portfolio_id, owner in portfolios:
        try:
            with factory.begin() as session:
                capture_valuation(session, portfolio_id, owner, research)
        except EquityError as exc:
            if exc.status != 503:
                raise
            unavailable += 1
        else:
            recorded += 1
    return {"recorded": recorded, "unavailable": unavailable}


def retrain_candidate_development(settings: Settings) -> dict[str, Any]:
    """Monthly opt-in candidate refresh; the locked 2025+ final set is never reexamined."""
    from datetime import date

    from equity.ml.registry import Registry
    from equity.ml.technical import ADVANCED_TECHNICAL
    from equity.ml.training import fit_market

    if not settings.candidate_retraining_enabled:
        raise ValueError("Candidate retraining must be explicitly enabled")
    source = SnapshotStore(settings.data_dir / "curated").current("features_v2_30", verify=True)
    frame = pl.read_parquet(source / "panel.parquet").filter(
        (pl.col("session") < date(2024, 1, 1)) & (pl.col("label_end") < date(2024, 1, 1))
    )
    model, result, _ = fit_market(
        frame,
        date(2019, 1, 1),
        date(2021, 1, 1),
        Registry(settings.data_dir / "research_models/scheduled_candidate"),
        features=ADVANCED_TECHNICAL,
        engine="hist",
        horizon=30,
        source_manifest=source.name,
    )
    return {
        "model_id": model,
        "rows": result["rows"],
        "metrics": result["metrics"],
        "policy_approved": False,
        "final_holdout_reused": False,
        "purpose": "Development-only candidate evaluation; no automatic activation",
    }
