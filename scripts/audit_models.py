# ruff: noqa: E402
"""Frozen-model diagnostics and pre-2019 technical ablations; no holdout tuning or promotion."""

import json
import os
from datetime import date
from pathlib import Path

# Set before importing numerical libraries; direct scripts do not enter equity.cli.
for variable in (
    "POLARS_MAX_THREADS",
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
):
    os.environ[variable] = "1" if os.environ.get(variable) == "1" else "2"

import numpy as np  # noqa: E402
import polars as pl
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from equity.core.config import Settings
from equity.core.resources import heavy_work
from equity.data.storage import SnapshotStore, atomic_json
from equity.ml.features import FEATURES
from equity.ml.multimodal import add_news
from equity.ml.registry import Registry
from equity.ml.training import ablate, positive_probability
from equity.ml.validation import (
    block_bootstrap_mean,
    chronological_split,
    classification_metrics,
    regression_metrics,
)

MODEL = "1535e9ca51904f03b58d40707c2a0c84"


def paired_ablations(root: Path, result: dict) -> dict:
    arms = result["groups"]
    reference = pl.read_parquet(root / arms["technical_all"]["model_id"] / "holdout.parquet")
    comparisons = {}
    for name, arm in arms.items():
        if name == "technical_all":
            continue
        frame = pl.read_parquet(root / arm["model_id"] / "holdout.parquet").join(
            reference.select(
                "symbol",
                "session",
                pl.col("p_target").alias("p_reference"),
                pl.col("expected_excess_return").alias("r_reference"),
            ),
            on=["symbol", "session"],
            validate="1:1",
        )
        daily = (
            frame.with_columns(
                (
                    ((pl.col("excess_return") > 0).cast(pl.Int8) - pl.col("p_target")) ** 2
                    - ((pl.col("excess_return") > 0).cast(pl.Int8) - pl.col("p_reference")) ** 2
                ).alias("brier_delta"),
                (
                    (pl.col("excess_return") - pl.col("expected_excess_return")).abs()
                    - (pl.col("excess_return") - pl.col("r_reference")).abs()
                ).alias("mae_delta"),
            )
            .group_by("session")
            .agg(pl.col("brier_delta", "mae_delta").mean())
            .sort("session")
        )
        comparisons[name] = {
            column: {
                "mean": float(daily[column].mean()),
                "date_block_95_interval": list(
                    block_bootstrap_mean(daily[column].to_numpy(), block_size=21, draws=1000)
                ),
                "date_count": daily.height,
            }
            for column in ("brier_delta", "mae_delta")
        }
    return {
        "reference": "technical_all",
        "negative_favors_comparison_arm": True,
        "block_sessions": 21,
        "seed": 42,
        "comparisons": comparisons,
    }


@heavy_work
def main() -> None:
    settings = Settings()
    registry = Registry(settings.data_dir / "models")
    artifact, manifest = registry.load(MODEL)
    store = SnapshotStore(settings.data_dir / "curated")
    snapshot = store.resolve("features", manifest["snapshot"], verify=True)
    panel = pl.read_parquet(snapshot / "panel.parquet")
    assert panel.height <= settings.max_train_rows
    required = FEATURES + [
        "target",
        "absolute_target",
        "downside_target",
        "excess_return",
        "future_return",
        "label_end",
    ]
    rows = (
        panel.drop_nulls(required)
        .filter(
            pl.all_horizontal(
                [pl.col(c).is_finite() for c in FEATURES + ["excess_return", "future_return"]]
            )
        )
        .sort("session", "symbol")
    )
    train, cal, test = chronological_split(rows, date(2019, 1, 1), date(2021, 1, 1))
    splits = {"train": train, "calibration": cal, "observed_holdout": test}
    report = {
        "model_id": MODEL,
        "protocol": "Frozen existing artifact; fixed logistic/Ridge(alpha=1) comparisons declared before execution. Observed holdout diagnostic only; no selection, tuning or approval.",
        "snapshot": snapshot.name,
        "rows": {name: frame.height for name, frame in splits.items()},
        "tasks": {},
        "calibrators": {
            name: {"coefficient": model.coef_.tolist(), "intercept": model.intercept_.tolist()}
            if model is not None
            else None
            for name, model in artifact["calibrators"].items()
        },
        "feature_distributions": {},
        "holdout_by_year": {},
        "ablations": {},
    }
    with threadpool_limits(limits=2):
        for target, candidate in artifact["classifiers"].items():
            baseline = make_pipeline(
                StandardScaler(), LogisticRegression(max_iter=1000, random_state=42)
            )
            baseline.fit(train.select(FEATURES).to_numpy(), train[target].to_numpy())
            result = {}
            for name, frame in splits.items():
                x = frame.select(FEATURES).to_numpy()
                probability = positive_probability(candidate, x)
                raw_metrics = classification_metrics(frame[target].to_numpy(), probability)
                calibrator = artifact["calibrators"][target]
                if calibrator is not None:
                    probability = positive_probability(calibrator, probability.reshape(-1, 1))
                result[name] = {
                    "raw_uncalibrated_candidate": raw_metrics,
                    "candidate": classification_metrics(frame[target].to_numpy(), probability),
                    "fixed_linear": classification_metrics(
                        frame[target].to_numpy(), positive_probability(baseline, x)
                    ),
                    "train_prior": classification_metrics(
                        frame[target].to_numpy(), np.full(frame.height, train[target].mean())
                    ),
                }
            report["tasks"][target] = result
        for target, candidate in artifact["regressors"].items():
            baseline = make_pipeline(StandardScaler(), Ridge(alpha=1.0))
            baseline.fit(train.select(FEATURES).to_numpy(), train[target].to_numpy())
            result = {}
            for name, frame in splits.items():
                x, y = frame.select(FEATURES).to_numpy(), frame[target].to_numpy()
                prediction = candidate.predict(x)
                result[name] = {
                    "candidate": regression_metrics(y, prediction),
                    "fixed_ridge": regression_metrics(y, baseline.predict(x)),
                    "zero": regression_metrics(y, np.zeros(len(y))),
                    "train_mean": regression_metrics(y, np.full(len(y), train[target].mean())),
                    "interval_coverage": float(
                        (np.abs(y - prediction) <= artifact["radii"][target]).mean()
                    ),
                    "interval_radius": artifact["radii"][target],
                }
            report["tasks"][target] = result
        for feature in FEATURES:
            values = {}
            for name, frame in splits.items():
                x = frame[feature].to_numpy()
                values[name] = {
                    "mean": float(x.mean()),
                    "std": float(x.std()),
                    "q05": float(np.quantile(x, 0.05)),
                    "median": float(np.median(x)),
                    "q95": float(np.quantile(x, 0.95)),
                }
            values["test_mean_shift_in_train_std"] = (
                values["observed_holdout"]["mean"] - values["train"]["mean"]
            ) / values["train"]["std"]
            values["input_missing_rows"] = panel[feature].null_count()
            report["feature_distributions"][feature] = values
        saved = pl.read_parquet(registry.root / MODEL / "holdout.parquet")
        actual = test.join(
            saved.select("symbol", "session", "p_target", "expected_excess_return"),
            on=["symbol", "session"],
            validate="1:1",
        )
        for year in sorted(actual["session"].dt.year().unique().to_list()):
            frame = actual.filter(pl.col("session").dt.year() == year)
            report["holdout_by_year"][str(year)] = {
                "rows": frame.height,
                "dates": frame["session"].n_unique(),
                "relative": classification_metrics(
                    frame["target"].to_numpy(), frame["p_target"].to_numpy()
                ),
                "excess_mae": regression_metrics(
                    frame["excess_return"].to_numpy(), frame["expected_excess_return"].to_numpy()
                ),
            }
        report["holdout_regimes"] = {}
        for name, condition in {
            "trailing_market_positive": pl.col("market_ret_21") > 0,
            "trailing_market_nonpositive": pl.col("market_ret_21") <= 0,
        }.items():
            frame = actual.filter(condition)
            report["holdout_regimes"][name] = {
                "rows": frame.height,
                "relative": classification_metrics(
                    frame["target"].to_numpy(), frame["p_target"].to_numpy()
                ),
                "excess_mae": regression_metrics(
                    frame["excess_return"].to_numpy(), frame["expected_excess_return"].to_numpy()
                ),
            }
        # All arms share rows and purged dates; these dates were part of historical development.
        development = panel.filter(
            (pl.col("session") < date(2019, 1, 1)) & (pl.col("label_end") < date(2019, 1, 1))
        )
        groups = {
            "technical_all": FEATURES,
            "momentum_only": ["ret_1", "ret_5", "ret_21", "ret_63"],
            "relative_only": ["market_ret_21", "relative_21"],
            "volatility_volume_trend": ["vol_21", "volume_ratio", "ma_ratio"],
        }
        report["ablations"]["technical_development_only"] = ablate(
            development,
            groups,
            date(2016, 1, 1),
            date(2018, 1, 1),
            Registry(settings.data_dir / "audit_models"),
            max_rows=settings.max_train_rows,
            source_manifest=snapshot.name,
        )
        report["ablations"]["paired_development_uncertainty"] = paired_ablations(
            settings.data_dir / "audit_models", report["ablations"]["technical_development_only"]
        )
    news_path = store.current("scored_news", verify=True)
    news = pl.scan_parquet(str(news_path / "*.parquet")).collect()
    try:
        add_news(panel.head(1), news)
    except ValueError as exc:
        report["ablations"]["news"] = {
            "status": "BLOCKED",
            "reason": str(exc),
            "verified_historical_rows": 0,
            "news_end": str(news["published_at"].max()),
        }
    for name in ("fundamentals", "macro", "combined"):
        report["ablations"][name] = {
            "status": "BLOCKED",
            "reason": "No reconciled point-in-time financial/macro panel and verified NLP vintage. No fitted model or metrics fabricated.",
        }
    report["approval"] = False
    report["global_calibration_permutation_importance"] = manifest["global_permutation_importance"]
    atomic_json(Path("docs/reports/completion-model-diagnostics.json"), report)
    print(
        json.dumps(
            {
                "model": MODEL,
                "rows": report["rows"],
                "approved": False,
                "technical_ablation_arms": len(groups),
            }
        )
    )


if __name__ == "__main__":
    main()
