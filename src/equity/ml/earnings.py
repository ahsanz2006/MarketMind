from datetime import date, datetime
from typing import Any

import numpy as np
import polars as pl
from threadpoolctl import threadpool_limits

from equity.ml.features import validate_features
from equity.ml.registry import Registry
from equity.ml.training import estimator, panel_digest
from equity.ml.validation import chronological_split, conformal_radius, regression_metrics


def quarterly_targets(quarters: pl.DataFrame, metric: str = "eps") -> pl.DataFrame:
    """One independently reconciled FIRST-REPORTED row per issuer/fiscal index.

    Fiscal indices must be supplied by the issuer calendar normalizer; do not infer FY from comparative
    SEC fy/fp labels. No annual-to-Q4 or basic-to-diluted EPS conversion is performed.
    """
    if metric not in (
        "revenue",
        "net_income",
        "eps",
        "operating_income",
        "revenue_growth",
        "net_income_growth",
        "margin_change",
    ):
        raise ValueError("Unsupported reconciled quarterly objective")
    required = ["symbol", "fiscal_index", "first_release_at", f"{metric}_first_reported"]
    if not set(required).issubset(quarters.columns):
        raise ValueError("Reconciled fiscal indices and first-reported outcomes required")
    if quarters.unique(["symbol", "fiscal_index"]).height != quarters.height:
        raise ValueError("Duplicate fiscal quarter")
    q = quarters.sort(["symbol", "fiscal_index"])
    clock_type = q.schema["first_release_at"]
    if not isinstance(clock_type, pl.Datetime) or clock_type.time_zone != "UTC":
        raise ValueError("Quarterly release timestamps must be UTC")
    if q.select(
        pl.any_horizontal(pl.col("symbol", "fiscal_index", "first_release_at").is_null()).any()
    ).item():
        raise ValueError("Known issuer, fiscal index and release timestamps required")
    if q.filter(
        pl.col("first_release_at") <= pl.col("first_release_at").shift(1).over("symbol")
    ).height:
        raise ValueError("First releases must increase with issuer fiscal indices")
    value = f"{metric}_first_reported"
    # Calendar-key joins preserve a known prior-year quarter even when an intervening quarter is
    # missing. Missing quarters are never synthesized, and next targets still require exact +1.
    following = q.select(
        "symbol",
        (pl.col("fiscal_index") - 1).alias("fiscal_index"),
        pl.col(value).alias(f"next_{metric}"),
        pl.col("first_release_at").alias("next_release_at"),
    )
    lag4 = q.select(
        "symbol",
        (pl.col("fiscal_index") + 4).alias("fiscal_index"),
        pl.col(value).alias(f"{metric}_lag4"),
    )
    seasonal = q.select(
        "symbol",
        (pl.col("fiscal_index") + 3).alias("fiscal_index"),
        pl.col(value).alias("seasonal_baseline"),
    )
    return (
        q.join(following, on=["symbol", "fiscal_index"], how="left", validate="1:1")
        .join(lag4, on=["symbol", "fiscal_index"], how="left", validate="1:1")
        .join(seasonal, on=["symbol", "fiscal_index"], how="left", validate="1:1")
        .with_columns(
            pl.col("first_release_at").dt.date().alias("session"),
            pl.col("next_release_at").dt.date().alias("label_end"),
        )
    )


def fit_earnings(
    panel: pl.DataFrame,
    metric: str,
    features: list[str],
    calibration_start: date,
    test_start: date,
    registry: Registry,
    engine: str = "hist",
) -> tuple[str, dict[str, Any]]:
    validate_features(features)
    target = f"next_{metric}"
    rows = panel.drop_nulls(features + [target, "label_end", "seasonal_baseline"])
    train, cal, test = chronological_split(rows, calibration_start, test_start)
    model = estimator(engine)
    with threadpool_limits(limits=2):
        model.fit(train.select(features).to_numpy(), train[target].to_numpy())
        prediction = model.predict(test.select(features).to_numpy())
        radius = conformal_radius(
            cal[target].to_numpy(), model.predict(cal.select(features).to_numpy())
        )
    y = test[target].to_numpy()
    metrics = {
        **regression_metrics(y, prediction),
        "seasonal_baseline": regression_metrics(y, test["seasonal_baseline"].to_numpy()),
        "last_quarter_baseline": regression_metrics(y, test[f"{metric}_first_reported"].to_numpy()),
        "interval_coverage": float((np.abs(y - prediction) <= radius).mean()),
        "interval_radius": radius,
        "interval_nominal": 0.9,
    }
    report = {
        "task": "quarterly_earnings",
        "metric": metric,
        "features": features,
        "panel_sha256": panel_digest(rows),
        "calibration_start": calibration_start,
        "test_start": test_start,
        "metrics": metrics,
        "rows": {"train": train.height, "calibration": cal.height, "test": test.height},
        "limitations": [
            "Requires independently reconciled issuer fiscal periods",
            "No MAPE on zero/negative profit",
            "Intervals can fail under temporal regime change",
        ],
    }
    model_id = registry.save(
        {
            "regressor": model,
            "features": features,
            "radius": radius,
            "task": "quarterly_earnings",
            "metric": metric,
            "inference_not_before": cal["next_release_at"].max(),
        },
        report,
    )
    test.select("symbol", "fiscal_index", target, "next_release_at").with_columns(
        pl.Series("prediction", prediction)
    ).write_parquet(registry.root / model_id / "holdout.parquet")
    return model_id, report


def infer_earnings(
    artifact: dict[str, Any],
    quarters: pl.DataFrame,
    cutoff: datetime,
    max_release_age_days: int = 180,
) -> pl.DataFrame:
    """Next-quarter candidate forecasts from previously released, reconciled first-report facts."""
    from datetime import UTC, datetime

    if artifact.get("task") != "quarterly_earnings":
        raise ValueError("Quarterly earnings model required")
    if cutoff.tzinfo is None or cutoff > datetime.now(UTC):
        raise ValueError("Non-future timezone-aware cutoff required")
    if cutoff <= artifact["inference_not_before"]:
        raise ValueError("Cutoff precedes calibration outcome availability")
    metric = artifact["metric"]
    known = quarters.filter(pl.col("first_release_at") < cutoff)
    panel = (
        quarterly_targets(known, metric)
        .sort(["symbol", "fiscal_index"])
        .unique("symbol", keep="last")
    )
    panel = panel.filter(
        (pl.lit(cutoff) - pl.col("first_release_at")).dt.total_days() <= max_release_age_days
    )
    panel = panel.drop_nulls(artifact["features"])
    if panel.is_empty():
        raise ValueError("No current, complete, reconciled quarterly inputs")
    with threadpool_limits(limits=2):
        prediction = artifact["regressor"].predict(panel.select(artifact["features"]).to_numpy())
    return panel.select("symbol", "fiscal_index", "first_release_at").with_columns(
        (pl.col("fiscal_index") + 1).alias("forecast_fiscal_index"),
        pl.Series("prediction", prediction),
        pl.Series("lower_bound", prediction - artifact["radius"]),
        pl.Series("upper_bound", prediction + artifact["radius"]),
        pl.lit(cutoff).alias("cutoff_at"),
        pl.lit(metric).alias("metric"),
        pl.lit(artifact["model_id"]).alias("model_id"),
        pl.lit(False).alias("approved"),
        pl.lit("WAIT").alias("action"),
        pl.lit("Next reported fiscal quarter; unapproved research estimate").alias("horizon"),
    )
