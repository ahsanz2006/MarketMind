"""Development-only candidates with native optional missingness; no v2 final selection is changed."""

from datetime import date, timedelta
from typing import Any

import numpy as np
import polars as pl
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from threadpoolctl import threadpool_limits

from equity.core.clock import sessions
from equity.ml.registry import Registry
from equity.ml.technical import ADVANCED_TECHNICAL
from equity.ml.training import estimator, panel_digest, positive_probability
from equity.ml.validation import (
    chronological_split,
    classification_metrics,
    conformal_radius,
    regression_metrics,
)

FINANCIAL = ["revenue_yoy", "net_income_yoy", "eps_yoy", "profit_margin", "liabilities_assets"]
MACRO = [
    "macro_FEDFUNDS",
    "macro_CPIAUCSL_yoy",
    "macro_UNRATE",
    "macro_T10Y2Y",
    "macro_GDPC1_yoy",
    "macro_INDPRO_yoy",
]
EVENTS = ["filing_count_21d", "leadership_filing_count_90d"]
GROUPS = {
    "technical": ADVANCED_TECHNICAL,
    "fundamentals": FINANCIAL,
    "macro": MACRO,
    "filing_events": EVENTS,
    "combined": [*ADVANCED_TECHNICAL, *FINANCIAL, *MACRO, *EVENTS],
}


def risk_targets(bars: pl.DataFrame, horizon: int) -> pl.DataFrame:
    parts = []
    market_dates = bars.filter(pl.col("symbol") == "SPY").sort("session")["session"].to_list()
    grid = pl.DataFrame({"session": market_dates})
    for key, source in bars.filter(pl.col("symbol") != "SPY").group_by("symbol"):
        frame = grid.join(source, on="session", how="left").sort("session")
        ao = (frame["open"] * frame["adj_close"] / frame["close"]).to_numpy()
        vol = np.full(len(ao), np.nan)
        drawdown = np.full(len(ao), np.nan)
        if len(ao) > horizon + 1:
            windows = np.lib.stride_tricks.sliding_window_view(ao, horizon + 1)[1:]
            good = np.isfinite(windows).all(axis=1) & (windows > 0).all(axis=1)
            selected = windows[good]
            indices = np.flatnonzero(good)
            vol[indices] = np.std(np.diff(np.log(selected), axis=1), axis=1, ddof=1) * np.sqrt(252)
            drawdown[indices] = np.min(
                selected / np.maximum.accumulate(selected, axis=1) - 1, axis=1
            )
        parts.append(
            pl.DataFrame(
                {
                    "symbol": [key[0]] * len(ao),
                    "session": market_dates,
                    "realized_volatility": vol,
                    "forward_drawdown": drawdown,
                }
            ).with_columns(pl.col("realized_volatility", "forward_drawdown").fill_nan(None))
        )
    return pl.concat(parts)


def add_filing_features(panel: pl.DataFrame, events: pl.DataFrame) -> pl.DataFrame:
    parts = []
    for key, frame in panel.group_by("symbol"):
        known = events.filter(pl.col("symbol") == key[0]).unique(["accession", "event_type"])
        cutoffs = np.array([v.timestamp() for v in frame["cutoff_at"]])
        columns = []
        for name, days, kind in [
            (EVENTS[0], 21, None),
            (EVENTS[1], 90, "leadership_or_compensation_filing"),
        ]:
            selected = known if kind is None else known.filter(pl.col("event_type") == kind)
            times = np.sort(np.unique([v.timestamp() for v in selected["first_publicly_known_at"]]))
            values = np.searchsorted(times, cutoffs, side="left") - np.searchsorted(
                times, cutoffs - days * 86400, side="left"
            )
            columns.append(pl.Series(name, values))
        parts.append(frame.with_columns(columns))
    return pl.concat(parts)


def development_rows(panel: pl.DataFrame) -> pl.DataFrame:
    cal, test = date(2018, 1, 1), date(2020, 1, 1)
    before_cal = sessions(cal - timedelta(days=25), cal - timedelta(days=1))[-5]
    before_test = sessions(test - timedelta(days=25), test - timedelta(days=1))[-5]
    return panel.filter(
        (pl.col("session") < date(2024, 1, 1)) & (pl.col("label_end") < date(2024, 1, 1))
    ).filter(
        ((pl.col("session") < cal) & (pl.col("label_end") < before_cal))
        | (
            (pl.col("session") >= cal)
            & (pl.col("session") < test)
            & (pl.col("label_end") < before_test)
        )
        | (pl.col("session") >= test)
    )


def fit_candidate(
    panel: pl.DataFrame,
    features: list[str],
    horizon: int,
    registry: Registry,
    lineage: dict[str, Any],
    risk: bool = False,
) -> tuple[str, dict[str, Any]]:
    targets = ["future_return", "excess_return", "absolute_target", "target", "downside_target"]
    if risk:
        targets += ["realized_volatility", "forward_drawdown"]
    rows = development_rows(panel).drop_nulls([*ADVANCED_TECHNICAL, *targets, "label_end"])
    train, cal, test = chronological_split(rows, date(2018, 1, 1), date(2020, 1, 1))
    x, xc, xt = [f.select(features).to_numpy().astype(float) for f in [train, cal, test]]
    if np.isinf(x).any() or np.isinf(xc).any() or np.isinf(xt).any():
        raise ValueError("Infinite candidate features")
    artifact: dict[str, Any] = {
        "features": features,
        "horizon": horizon,
        "classifiers": {},
        "calibrators": {},
        "regressors": {},
        "radii": {},
        "missing_policy": "Native HistGradientBoosting NaN routing; no observation imputation",
        "required_features": ADVANCED_TECHNICAL,
        "inference_not_before": cal["label_end"].max(),
    }
    metrics = {}
    scored = test.select("symbol", "session", "label_end", *targets)
    with threadpool_limits(limits=2):
        for target in ["target", "absolute_target", "downside_target"]:
            model = (
                estimator("hist", True)
                if train[target].n_unique() > 1
                else DummyClassifier(strategy="prior")
            )
            model.fit(x, train[target].to_numpy())
            cp = positive_probability(model, xc)
            calibrator = None
            prediction = positive_probability(model, xt)
            if cal[target].n_unique() > 1 and np.unique(cp).size > 1:
                calibrator = LogisticRegression(random_state=42).fit(
                    cp.reshape(-1, 1), cal[target].to_numpy()
                )
                prediction = positive_probability(calibrator, prediction.reshape(-1, 1))
            artifact["classifiers"][target], artifact["calibrators"][target] = model, calibrator
            metrics[target] = classification_metrics(test[target].to_numpy(), prediction)
            metrics[target]["train_prior"] = classification_metrics(
                test[target].to_numpy(),
                np.full(test.height, float(train[target].to_numpy().mean())),
            )
            scored = scored.with_columns(pl.Series("p_" + target, prediction))
        for target in [
            "future_return",
            "excess_return",
            *(["realized_volatility", "forward_drawdown"] if risk else []),
        ]:
            model = estimator("hist").fit(x, train[target].to_numpy())
            prediction = model.predict(xt)
            radius = conformal_radius(cal[target].to_numpy(), model.predict(xc))
            artifact["regressors"][target], artifact["radii"][target] = model, radius
            metrics[target] = {
                **regression_metrics(test[target].to_numpy(), prediction),
                "train_mean_baseline": regression_metrics(
                    test[target].to_numpy(),
                    np.full(test.height, float(train[target].to_numpy().mean())),
                ),
                "interval_radius": radius,
                "interval_coverage": float(
                    (np.abs(test[target].to_numpy() - prediction) <= radius).mean()
                ),
            }
            if target == "realized_volatility":
                metrics[target]["trailing_21_baseline"] = regression_metrics(
                    test[target].to_numpy(), test["vol_21"].to_numpy()
                )
            scored = scored.with_columns(pl.Series("expected_" + target, prediction))
    metrics["momentum_sign"] = classification_metrics(
        test["target"].to_numpy(), (test["relative_21"].to_numpy() > 0).astype(float)
    )
    report = {
        "task": "stock_return_and_risk" if risk else "stock_return",
        "horizon_sessions": horizon,
        "features": features,
        "lineage": lineage,
        "panel_sha256": panel_digest(rows),
        "train_before": "2018-01-01",
        "calibration_before": "2020-01-01",
        "development_outcomes_before": "2024-01-01",
        "rows": {"train": train.height, "calibration": cal.height, "development": test.height},
        "metrics": metrics,
        "optional_missing_counts": {name: int(train[name].null_count()) for name in features},
        "approved": False,
        "seed": 42,
        "limitations": [
            "Survivor-selected universe; retrospective adjusted prices",
            "Optional missing-data routing is a separate candidate, not a repair or approval of frozen v2",
            "No evaluation/tuning against exposed 2025+ final outcomes",
            "Intervals and classification calibration may drift; not a financial distress probability",
        ],
    }
    model_id = registry.save(artifact, report)
    scored.write_parquet(registry.root / model_id / "development.parquet")
    return model_id, report
