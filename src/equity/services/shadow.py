"""Prospective issuance, append-only outcome vintages, and descriptive rolling monitoring."""

import hashlib
import json
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import numpy as np
import polars as pl
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from equity.core.clock import calendar, completed_session, sessions
from equity.core.config import Settings
from equity.core.errors import EquityError
from equity.core.universe import SYMBOLS
from equity.data.storage import SnapshotStore, sha256
from equity.ml.registry import Registry
from equity.ml.training import positive_probability
from equity.ml.validation import classification_metrics, regression_metrics
from equity.services.db import ShadowPrediction, ShadowSettlement


def schedule(cutoff: datetime, issued: datetime, horizon: int) -> tuple[date, date]:
    if issued.tzinfo is None or cutoff.tzinfo is None or cutoff > issued or not 1 <= horizon <= 252:
        raise ValueError("Known UTC cutoff and bounded horizon required")
    future = [
        day
        for day in sessions(cutoff.date(), cutoff.date() + timedelta(days=800))
        if calendar().session_open(str(day)).to_pydatetime() > cutoff
    ]
    if len(future) <= horizon or calendar().session_open(str(future[0])).to_pydatetime() <= issued:
        raise ValueError("Missed eligible next-open entry; do not backdate issuance")
    return future[0], future[horizon]


def predict_optional(artifact: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
    required = artifact["required_features"]
    missing_required = [
        name for name in required if row.get(name) is None or not np.isfinite(row[name])
    ]
    missing = [
        name for name in artifact["features"] if row.get(name) is None or np.isnan(row[name])
    ]
    if missing_required:
        return {
            "status": "unavailable",
            "reason": "required_technical_inputs_missing",
            "missing_inputs": missing_required,
            "action": "WAIT",
            "approved": False,
        }
    from threadpoolctl import threadpool_limits

    x = np.array(
        [[row.get(name) if row.get(name) is not None else np.nan for name in artifact["features"]]],
        dtype=float,
    )
    if np.isinf(x).any():
        raise ValueError("Infinite inference inputs")
    output: dict[str, Any] = {
        "status": "available",
        "missing_inputs": missing,
        "input_coverage": "partial_optional" if missing else "complete",
        "approved": False,
        "action": "WAIT",
        "reason": "Unapproved native-missingness research candidate; not frozen v2",
    }
    with threadpool_limits(limits=2):
        for name, model in artifact["classifiers"].items():
            probability = positive_probability(model, x)
            calibrator = artifact["calibrators"][name]
            if calibrator is not None:
                probability = positive_probability(calibrator, probability.reshape(-1, 1))
            output["p_" + name] = float(probability[0])
        for name, model in artifact["regressors"].items():
            value = float(model.predict(x)[0])
            radius = artifact["radii"][name]
            output["expected_" + name] = value
            output["lower_" + name], output["upper_" + name] = value - radius, value + radius
    return output


def record_batch(
    session: Session,
    settings: Settings,
    selection: dict[str, Any],
    batch_id: str | None = None,
    *,
    input_failure: bool = False,
) -> dict[str, Any]:
    batch = str(UUID(batch_id)) if batch_id else str(uuid4())
    session.execute(text("SELECT pg_advisory_xact_lock(732612910)"))
    existing = list(
        session.scalars(select(ShadowPrediction).where(ShadowPrediction.batch_id == batch))
    )
    if existing:
        expected = hashlib.sha256(json.dumps(selection, sort_keys=True).encode()).hexdigest()
        if any(p.record.get("selection_sha256") != expected for p in existing):
            raise EquityError(
                "idempotency_conflict", "Batch refers to a different model selection", 409
            )
        return {"batch_id": batch, "records": len(existing), "duplicate": True}
    store = SnapshotStore(settings.data_dir / "curated")
    issued = datetime.now(UTC)
    records = []
    for h, model in selection.items():
        horizon = int(h)
        source = None
        try:
            if input_failure:
                raise ValueError("Feature refresh unavailable")
            artifact, manifest = Registry(settings.data_dir / "research_models/v3").load(
                model["model_id"]
            )
            if manifest["sha256"] != model["artifact_sha256"]:
                raise EquityError("model_corrupt", "Selection hash mismatch", 503)
            baseline_path = (
                settings.data_dir / "research_models/v3" / model["model_id"] / "baselines.json"
            )
            if sha256(baseline_path) != model["baselines_sha256"]:
                raise EquityError("model_corrupt", "Baseline checksum mismatch", 503)
            baseline = json.loads(baseline_path.read_text())
            if datetime.fromisoformat(baseline["frozen_at"]) >= issued:
                raise ValueError("Model was not frozen before issuance")
            source = store.current(f"features_v3_{h}", verify=True)
            metadata = json.loads((source / "manifest.json").read_text())
            if datetime.fromisoformat(metadata["created_at"]) > issued:
                raise ValueError("Future feature snapshot")
            if metadata["metadata"]["bars"] != store.current("bars").name:
                raise ValueError("Superseded feature prices")
            latest = pl.read_parquet(source / "panel.parquet").filter(
                pl.col("session") == completed_session(issued)
            )
            by_symbol = {row["symbol"]: row for row in latest.to_dicts()}
        except (EquityError, ValueError, ImportError, OSError) as exc:
            by_symbol = {}
            artifact = None
            manifest = {}
            metadata = {}
            failure = (
                "feature_refresh_unavailable"
                if input_failure
                else exc.code
                if isinstance(exc, EquityError)
                else "model_or_input_unavailable"
            )
        for symbol in SYMBOLS:
            row = by_symbol.get(symbol)
            entry = exit_day = None
            result: dict[str, Any] = {
                "status": "failed" if artifact is None else "unavailable",
                "reason": failure if artifact is None else "latest_completed_session_missing",
                "approved": False,
                "action": "WAIT",
                "missing_inputs": [],
            }
            if row is not None and artifact is not None:
                try:
                    entry, exit_day = schedule(row["cutoff_at"], issued, horizon)
                    result = predict_optional(artifact, row)
                except ValueError:
                    result.update(status="unavailable", reason="missed_entry_or_invalid_inputs")
            features = (
                {
                    name: row.get(name)
                    if row.get(name) is not None and np.isfinite(row[name])
                    else None
                    for name in artifact["features"]
                }
                if row is not None and artifact
                else {}
            )
            canonical = json.dumps(features, sort_keys=True, allow_nan=False)
            baselines = (
                {**baseline["values"], "realized_volatility": row["vol_21"]}
                if artifact is not None and row is not None
                else {}
            )
            drift = []
            if artifact is not None:
                for name, value in features.items():
                    reference = baseline["features"][name]
                    if value is None and reference["missing_rate"] < 0.01:
                        drift.append({"feature": name, "code": "novel_missing_input"})
                    elif (
                        value is not None
                        and reference["std"]
                        and abs((value - reference["mean"]) / reference["std"]) > 5
                    ):
                        drift.append({"feature": name, "code": "outside_training_five_sd"})
            record = {
                **result,
                "model_id": model["model_id"],
                "artifact_sha256": model["artifact_sha256"],
                "feature_snapshot": source.name
                if source is not None
                else model["feature_snapshot"],
                "protocol_sha256": manifest.get("lineage", {}).get("protocol_sha256"),
                "source_versions": metadata.get("metadata", {}),
                "input_sha256": hashlib.sha256(canonical.encode()).hexdigest(),
                "features": features,
                "feature_cutoff_at": str(row["cutoff_at"]) if row else None,
                "baselines": baselines,
                "baselines_sha256": model.get("baselines_sha256"),
                "drift_flags": drift,
                "drift_interpretation": "Descriptive input checks, not a statistical performance guarantee",
                "selection_sha256": hashlib.sha256(
                    json.dumps(selection, sort_keys=True).encode()
                ).hexdigest(),
            }
            prediction = ShadowPrediction(
                id=str(uuid4()),
                batch_id=batch,
                symbol=symbol,
                horizon=horizon,
                generated_at=issued,
                entry_session=entry,
                exit_session=exit_day,
                status=result["status"],
                record=record,
            )
            session.add(prediction)
            records.append(prediction)
    session.flush()
    return {
        "batch_id": batch,
        "records": len(records),
        "available": sum(p.status == "available" for p in records),
        "unavailable": sum(p.status == "unavailable" for p in records),
        "failed": sum(p.status == "failed" for p in records),
        "duplicate": False,
        "approved": False,
    }


def outcome_from_bars(bars: pl.DataFrame, prediction: Any) -> dict[str, float] | None:
    pieces = []
    for symbol in [prediction.symbol, "SPY"]:
        f = bars.filter(
            (pl.col("symbol") == symbol)
            & pl.col("session").is_between(prediction.entry_session, prediction.exit_session)
        ).sort("session")
        if f["session"].to_list() != sessions(prediction.entry_session, prediction.exit_session):
            return None
        ao = (f["open"] * f["adj_close"] / f["close"]).to_numpy()
        low = (f["low"] * f["adj_close"] / f["close"]).to_numpy()
        if not np.isfinite(ao).all() or not np.isfinite(low).all() or (ao <= 0).any():
            return None
        pieces.append((ao, low))
    ao, low = pieces[0]
    market = pieces[1][0]
    absolute = float(ao[-1] / ao[0] - 1)
    return {
        "future_return": absolute,
        "excess_return": absolute - float(market[-1] / market[0] - 1),
        "realized_volatility": float(np.std(np.diff(np.log(ao)), ddof=1) * np.sqrt(252)),
        "forward_drawdown": float(np.min(ao / np.maximum.accumulate(ao) - 1)),
        "downside_target": float(np.min(low[:-1]) / ao[0] - 1 < -0.08),
        "absolute_target": float(absolute > 0),
        "target": float(absolute > market[-1] / market[0] - 1),
    }


def settle(session: Session, settings: Settings) -> dict[str, int]:
    now = datetime.now(UTC)
    last = completed_session(now)
    session.execute(text("SELECT pg_advisory_xact_lock(732612910)"))
    source = SnapshotStore(settings.data_dir / "curated").current("bars", verify=True)
    existing = select(ShadowSettlement.prediction_id).where(
        ShadowSettlement.bars_snapshot == source.name
    )
    eligible = list(
        session.scalars(
            select(ShadowPrediction)
            .where(
                ShadowPrediction.status == "available",
                ShadowPrediction.exit_session <= last,
                ~ShadowPrediction.id.in_(existing),
            )
            .order_by(ShadowPrediction.exit_session, ShadowPrediction.id)
            .limit(500)
        )
    )
    count = missing = 0
    for p in eligible:
        bars = (
            pl.scan_parquet(str(source / "*.parquet"))
            .filter(
                pl.col("symbol").is_in([p.symbol, "SPY"])
                & pl.col("session").is_between(p.entry_session, p.exit_session)
            )
            .collect(engine="streaming")
        )
        outcome = outcome_from_bars(bars, p)
        if outcome is None:
            missing += 1
            continue
        session.add(
            ShadowSettlement(
                id=str(uuid4()),
                prediction_id=p.id,
                bars_snapshot=source.name,
                evaluated_at=now,
                outcome=outcome,
            )
        )
        count += 1
    return {"settled_new_vintages": count, "incomplete_outcomes": missing}


def rolling_metrics(session: Session, limit: int = 5000) -> dict[str, Any]:
    rows = session.execute(
        select(ShadowPrediction, ShadowSettlement)
        .join(ShadowSettlement)
        .order_by(ShadowSettlement.evaluated_at.desc())
        .limit(limit)
    ).all()
    chosen: dict[tuple[Any, ...], tuple[ShadowPrediction, ShadowSettlement]] = {}
    for p, s in rows:
        key = (p.record["model_id"], p.symbol, p.horizon, p.entry_session)
        if key not in chosen or p.generated_at < chosen[key][0].generated_at:
            chosen[key] = (p, s)
    groups: dict[tuple[str, int], list[tuple[ShadowPrediction, ShadowSettlement]]] = {}
    for p, s in chosen.values():
        groups.setdefault((p.record["model_id"], p.horizon), []).append((p, s))
    metrics = []
    for (model, horizon), pairs in groups.items():
        result: dict[str, Any] = {
            "model_id": model,
            "horizon": horizon,
            "matured": len(pairs),
            "approved": False,
        }
        for target in ["future_return", "excess_return", "realized_volatility", "forward_drawdown"]:
            valid = [(p, s) for p, s in pairs if "expected_" + target in p.record]
            if valid:
                truth = np.array([s.outcome[target] for p, s in valid])
                result[target] = regression_metrics(
                    truth, np.array([p.record["expected_" + target] for p, s in valid])
                )
                result[target]["fixed_baseline"] = regression_metrics(
                    truth, np.array([p.record["baselines"][target] for p, s in valid])
                )
                intervals = [
                    (p, s)
                    for p, s in valid
                    if "lower_" + target in p.record and "upper_" + target in p.record
                ]
                if intervals:
                    result[target]["interval_coverage"] = float(
                        np.mean(
                            [
                                p.record["lower_" + target]
                                <= s.outcome[target]
                                <= p.record["upper_" + target]
                                for p, s in intervals
                            ]
                        )
                    )
                    result[target]["interval_count"] = len(intervals)
        for target in ["target", "absolute_target", "downside_target"]:
            truth = np.array([s.outcome[target] for p, s in pairs])
            result[target] = classification_metrics(
                truth, np.array([p.record["p_" + target] for p, s in pairs])
            )
            result[target]["fixed_prior"] = classification_metrics(
                truth, np.array([p.record["baselines"]["p_" + target] for p, s in pairs])
            )
        metrics.append(result)
    recent = list(
        session.scalars(
            select(ShadowPrediction).order_by(ShadowPrediction.generated_at.desc()).limit(limit)
        )
    )
    from collections import Counter

    statuses = dict(Counter(p.status for p in recent))
    drift = dict(Counter(flag["code"] for p in recent for flag in p.record.get("drift_flags", [])))
    return {
        "data": metrics,
        "record_status_counts": statuses,
        "input_drift_flags": drift,
        "pending_policy_approval": True,
        "rolling_limit": limit,
        "matured_cohorts": len(chosen),
        "limitation": "Descriptive overlapping cohorts; no independent-sample inference or automatic approval",
        "unavailable_reason": None if metrics else "No matured prospective outcomes yet",
    }


def replicate_batch(session: Session, settings: Settings, batch_id: str) -> str:
    rows = list(
        session.scalars(select(ShadowPrediction).where(ShadowPrediction.batch_id == batch_id))
    )
    if not rows:
        raise EquityError("shadow_batch_missing", "No committed shadow batch", 404)
    store = SnapshotStore(settings.data_dir / "curated")
    replica = [
        {
            "id": p.id,
            "batch_id": p.batch_id,
            "symbol": p.symbol,
            "horizon": p.horizon,
            "generated_at": p.generated_at.astimezone(UTC),
            "entry_session": p.entry_session,
            "exit_session": p.exit_session,
            "status": p.status,
            "record": json.dumps(p.record, sort_keys=True),
        }
        for p in rows
    ]
    with store.writer(
        "shadow_predictions",
        {"batch_id": batch_id, "database_commit_confirmed": True, "approved": False},
    ) as stage:
        pl.DataFrame(replica).write_parquet(stage / "predictions.parquet")
    return store.current("shadow_predictions").name


def publish_batch(session: Session, settings: Settings, batch_id: str) -> str:
    predictions = list(
        session.scalars(select(ShadowPrediction).where(ShadowPrediction.batch_id == batch_id))
    )
    rows = []
    for p in predictions:
        r = p.record
        rows.append(
            {
                "symbol": p.symbol,
                "horizon_sessions": p.horizon,
                "status": p.status,
                "available_at": datetime.fromisoformat(r["feature_cutoff_at"]).astimezone(UTC)
                if r.get("feature_cutoff_at")
                else p.generated_at.astimezone(UTC),
                "generated_at": p.generated_at.astimezone(UTC),
                "entry_session": p.entry_session,
                "exit_session": p.exit_session,
                "model_id": r["model_id"],
                "feature_snapshot": r["feature_snapshot"],
                "artifact_sha256": r["artifact_sha256"],
                "input_coverage": r.get("input_coverage", "unavailable"),
                "missing_inputs": r.get("missing_inputs", []),
                "reason": r["reason"],
                "approved": False,
                "action": "WAIT",
                "expected_return": r.get("expected_future_return"),
                "expected_excess_return": r.get("expected_excess_return"),
                "probability_positive": r.get("p_absolute_target"),
                "probability_outperform": r.get("p_target"),
                "probability_downside": r.get("p_downside_target"),
                "expected_volatility": r.get("expected_realized_volatility"),
                "expected_drawdown": r.get("expected_forward_drawdown"),
                "lower_return": r.get("lower_future_return"),
                "upper_return": r.get("upper_future_return"),
                "lower_volatility": r.get("lower_realized_volatility"),
                "upper_volatility": r.get("upper_realized_volatility"),
                "lower_drawdown": r.get("lower_forward_drawdown"),
                "upper_drawdown": r.get("upper_forward_drawdown"),
                "drift_flags": r.get("drift_flags", []),
            }
        )
    if not rows:
        raise EquityError("shadow_batch_missing", "No committed shadow batch", 404)
    store = SnapshotStore(settings.data_dir / "curated")
    with store.writer(
        "research_forecasts",
        {
            "batch_id": batch_id,
            "scope": "Separate native-missingness research candidate, never v2 repair or policy approval",
        },
    ) as stage:
        pl.DataFrame(
            rows,
            schema_overrides={
                "missing_inputs": pl.List(pl.String),
                "drift_flags": pl.List(pl.Struct({"feature": pl.String, "code": pl.String})),
            },
        ).write_parquet(stage / "forecasts.parquet")
    return store.current("research_forecasts").name
