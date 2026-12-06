"""Current candidate inference from frozen models; never approves or places trades."""

import json
from datetime import UTC, datetime
from typing import Any

import polars as pl

from equity.core.clock import completed_session
from equity.core.config import Settings
from equity.core.errors import EquityError
from equity.data.storage import SnapshotStore
from equity.ml.earnings import infer_earnings
from equity.ml.registry import Registry
from equity.ml.training import infer


def candidate_forecasts(settings: Settings, selection: dict[str, Any]) -> dict[str, Any]:
    store = SnapshotStore(settings.data_dir / "curated")
    now = datetime.now(UTC)
    returns: list[dict[str, Any]] = []
    financials: list[pl.DataFrame] = []
    unavailable: list[dict[str, Any]] = []
    lineage: dict[str, Any] = {}
    for horizon, trials in selection["final"].items():
        trial = trials["return"]
        root = settings.data_dir / "research_models/final"
        artifact, manifest = Registry(root).load(trial["model_id"])
        if manifest["sha256"] != trial["artifact_sha256"]:
            raise EquityError("model_corrupt", "Frozen model identity mismatch", 503)
        source = store.current(f"features_v2_{horizon}", verify=True)
        metadata = json.loads((source / "manifest.json").read_text())["metadata"]
        if metadata.get("bars_snapshot") != store.current("bars").name:
            raise EquityError("features_superseded", "Regenerate features from current prices", 503)
        panel = pl.read_parquet(source / "panel.parquet")
        latest = panel.filter(pl.col("session") == completed_session())
        if latest.is_empty():
            raise EquityError("features_stale", "No current completed-session features", 503)
        clean = latest.drop_nulls(artifact["features"])
        unavailable.extend(
            {
                "symbol": s,
                "horizon_sessions": int(horizon),
                "reason": "Missing required financial/macro/technical inputs; WAIT",
            }
            for s in sorted(set(latest["symbol"]) - set(clean["symbol"]))
        )
        if clean.is_empty():
            continue
        prediction = infer(artifact, clean)
        for row in prediction.iter_rows(named=True):
            returns.append(
                {
                    "symbol": row["symbol"],
                    "horizon_sessions": int(horizon),
                    "generated_at": now,
                    "available_at": row["cutoff_at"],
                    "model_id": trial["model_id"],
                    "feature_snapshot": source.name,
                    "expected_return": row["expected_future_return"],
                    "expected_excess_return": row["expected_excess_return"],
                    "probability_positive": row["p_absolute_target"],
                    "probability_outperform": row["p_target"],
                    "probability_downside": row["p_downside_target"],
                    "lower_return": row["lower_future_return"],
                    "upper_return": row["upper_future_return"],
                    "approved": False,
                    "action": "WAIT",
                    "freshness": "current_completed_session",
                    "limitation": "Unapproved candidate; fixed survivor-selected universe, retrospective prices and availability proxies; no investment action",
                }
            )
        lineage[str(horizon)] = {
            "model_id": trial["model_id"],
            "feature_snapshot": source.name,
            "artifact_sha256": manifest["sha256"],
        }
    quarter_source = store.current("quarters", verify=True)
    quarters = pl.scan_parquet(str(quarter_source / "*.parquet")).collect(engine="streaming")
    for metric, trial in selection["financial_final"].items():
        artifact, manifest = Registry(settings.data_dir / "research_models/financial_final").load(
            trial["model_id"]
        )
        rows = infer_earnings(artifact, quarters, now)
        financials.append(rows)
        lineage[metric] = {
            "model_id": trial["model_id"],
            "quarters_snapshot": quarter_source.name,
            "artifact_sha256": manifest["sha256"],
        }
    if returns:
        with store.writer(
            "return_forecasts", {"lineage": lineage, "unavailable": unavailable, "approved": False}
        ) as stage:
            pl.DataFrame(returns).write_parquet(stage / "forecasts.parquet")
    if financials:
        with store.writer(
            "earnings_forecasts",
            {
                "lineage": lineage,
                "approved": False,
                "target_basis": "First available SEC quarter, not independently verified earliest IR release",
            },
        ) as stage:
            pl.concat(financials, how="diagonal_relaxed").write_parquet(stage / "forecasts.parquet")
    return {
        "return_forecasts": len(returns),
        "financial_forecasts": sum(f.height for f in financials),
        "unavailable": unavailable,
        "approved": False,
        "action": "WAIT",
    }
