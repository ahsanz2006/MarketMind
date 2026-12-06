import hashlib
import platform
from datetime import UTC, date, datetime
from importlib.metadata import version
from typing import Any

import numpy as np
import polars as pl
from sklearn.base import BaseEstimator
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from equity.ml.features import FEATURES, validate_features
from equity.ml.registry import Registry
from equity.ml.validation import (
    chronological_split,
    classification_metrics,
    conformal_radius,
    regression_metrics,
    walk_forward,
)


def estimator(engine: str, classifier: bool = False) -> BaseEstimator:
    params: dict[str, Any] = {"random_state": 42}
    if engine in ("linear", "ridge", "elasticnet"):
        from sklearn.linear_model import ElasticNet, LinearRegression, Ridge

        if classifier:
            model = LogisticRegression(max_iter=2000, random_state=42)
        else:
            model = (
                LinearRegression()
                if engine == "linear"
                else Ridge(alpha=1.0)
                if engine == "ridge"
                else ElasticNet(alpha=0.001, l1_ratio=0.5, max_iter=5000, random_state=42)
            )
        return make_pipeline(StandardScaler(), model)
    if engine == "randomforest":
        from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor

        cls = RandomForestClassifier if classifier else RandomForestRegressor
        return cls(n_estimators=100, max_depth=6, min_samples_leaf=10, n_jobs=2, **params)
    if engine == "hist":
        cls = HistGradientBoostingClassifier if classifier else HistGradientBoostingRegressor
        return cls(
            max_iter=80,
            max_leaf_nodes=15,
            learning_rate=0.06,
            l2_regularization=2,
            early_stopping=False,
            **params,
        )
    if engine == "xgboost":
        from xgboost import XGBClassifier, XGBRegressor

        cls = XGBClassifier if classifier else XGBRegressor
        return cls(n_estimators=80, max_depth=3, n_jobs=2, tree_method="hist", **params)
    if engine == "lightgbm":
        from lightgbm import LGBMClassifier, LGBMRegressor

        cls = LGBMClassifier if classifier else LGBMRegressor
        return cls(n_estimators=80, num_leaves=15, n_jobs=2, verbosity=-1, **params)
    raise ValueError(
        "Supported engines: hist, linear, ridge, elasticnet, randomforest, xgboost, lightgbm"
    )


def positive_probability(model: Any, x: np.ndarray) -> np.ndarray:
    classes = list(model.classes_)
    return model.predict_proba(x)[:, classes.index(1)] if 1 in classes else np.zeros(len(x))


def panel_digest(frame: pl.DataFrame) -> str:
    # Bounded modeling panel only, never raw CSV. Include outcomes, schema, symbols and dates.
    import io

    stream = io.BytesIO()
    frame.write_ipc(stream, compression="uncompressed")
    return hashlib.sha256(stream.getvalue()).hexdigest()


def fit_market(
    panel: pl.DataFrame,
    calibration_start: date,
    test_start: date,
    registry: Registry,
    features: list[str] | None = None,
    engine: str = "hist",
    max_rows: int = 500_000,
    horizon: int = 21,
    source_manifest: str = "",
) -> tuple[str, dict[str, Any], pl.DataFrame]:
    features = features or FEATURES
    validate_features(features)
    if panel.height > max_rows:
        raise ValueError(
            "Modeling panel exceeds explicit memory/row budget; filter universe/date range"
        )
    targets = [
        "target",
        "absolute_target",
        "downside_target",
        "excess_return",
        "future_return",
        "label_end",
    ]
    rows = panel.drop_nulls(features + targets).sort(["session", "symbol"])
    rows = rows.filter(
        pl.all_horizontal(
            [pl.col(c).is_finite() for c in features + ["excess_return", "future_return"]]
        )
    )
    train, cal, test = chronological_split(rows, calibration_start, test_start)
    if train["target"].n_unique() < 2 or cal["target"].n_unique() < 2:
        raise ValueError("Relative return requires two classes in train and calibration")
    x, xc, xt = (f.select(features).to_numpy() for f in (train, cal, test))
    artifact: dict[str, Any] = {
        "features": features,
        "horizon": horizon,
        "classifiers": {},
        "regressors": {},
        "calibrators": {},
        "radii": {},
        "engine": engine,
    }
    report: dict[str, Any] = {
        "created_at": datetime.now(UTC),
        "python": platform.python_version(),
        "packages": {p: version(p) for p in ("numpy", "scikit-learn", "polars", "joblib")},
        "features": features,
        "horizon_sessions": horizon,
        "seed": 42,
        "engine": engine,
        "parameters": estimator(engine).get_params(),
        "snapshot": source_manifest,
        "panel_sha256": panel_digest(rows),
        "calibration_start": calibration_start,
        "test_start": test_start,
        "rows": {
            "train": train.height,
            "calibration": cal.height,
            "test": test.height,
            "input": panel.height,
            "eligible": rows.height,
        },
        "metrics": {},
        "development_folds": [],
        "limitations": [
            "Fixed survivor-selected watchlist",
            "Vendor-adjusted retrospective prices",
            "Overlapping labels; uncertainty must use date blocks",
            "Historical research only; not approved",
            "Residual intervals have no exchangeability guarantee under regime shifts",
        ],
    }
    scored = test.select(
        "symbol",
        "session",
        "entry_session",
        "label_end",
        "future_return",
        "excess_return",
        "benchmark_return",
    )
    with threadpool_limits(limits=2):
        # Development evaluation never touches the final calibration/holdout periods.
        years = sorted(set(d.year for d in train["session"].to_list()))
        boundaries = [date(y, 1, 1) for y in years[-4:] if date(y, 1, 1) < calibration_start]
        for tr, va in walk_forward(rows, boundaries, calibration_start):
            if tr["target"].n_unique() < 2:
                continue
            model = estimator(engine, True)
            model.fit(tr.select(features).to_numpy(), tr["target"].to_numpy())
            p = positive_probability(model, va.select(features).to_numpy())
            report["development_folds"].append(
                {
                    "start": va["session"].min(),
                    "end": va["session"].max(),
                    "train_rows": tr.height,
                    "validation_rows": va.height,
                    **classification_metrics(va["target"].to_numpy(), p),
                }
            )
        for name in ("target", "absolute_target", "downside_target"):
            y = train[name].to_numpy()
            model = (
                estimator(engine, True)
                if len(np.unique(y)) == 2
                else DummyClassifier(strategy="prior")
            )
            model.fit(x, y)
            pc = positive_probability(model, xc)
            raw = positive_probability(model, xt)
            calibrator = None
            if cal[name].n_unique() == 2 and len(np.unique(pc)) > 1:
                calibrator = LogisticRegression(random_state=42)
                calibrator.fit(pc.reshape(-1, 1), cal[name].to_numpy())
                p = positive_probability(calibrator, raw.reshape(-1, 1))
            else:
                p = raw
            artifact["classifiers"][name] = model
            artifact["calibrators"][name] = calibrator
            metrics = classification_metrics(test[name].to_numpy(), p)
            metrics["calibration_available"] = calibrator is not None
            prior = np.full(test.height, float(train[name].to_numpy().mean()))
            metrics["constant_prior"] = classification_metrics(test[name].to_numpy(), prior)
            report["metrics"][name] = metrics
            scored = scored.with_columns(pl.Series(f"p_{name}", p))
        baseline = make_pipeline(
            StandardScaler(), LogisticRegression(max_iter=1000, random_state=42)
        )
        baseline.fit(x, train["target"].to_numpy())
        report["metrics"]["linear_baseline"] = classification_metrics(
            test["target"].to_numpy(), positive_probability(baseline, xt)
        )
        for name in ("excess_return", "future_return"):
            reg = estimator(engine)
            reg.fit(x, train[name].to_numpy())
            cp, pred = reg.predict(xc), reg.predict(xt)
            radius = conformal_radius(cal[name].to_numpy(), cp)
            artifact["regressors"][name] = reg
            artifact["radii"][name] = radius
            ytest = test[name].to_numpy()
            report["metrics"][name] = {
                **regression_metrics(ytest, pred),
                "zero_baseline": regression_metrics(ytest, np.zeros(len(ytest))),
                "train_mean_baseline": regression_metrics(
                    ytest, np.full(len(ytest), float(train[name].to_numpy().mean()))
                ),
                "interval_nominal": 0.9,
                "interval_coverage": float((np.abs(ytest - pred) <= radius).mean()),
                "interval_radius": radius,
            }
            scored = scored.with_columns(
                pl.Series(f"expected_{name}", pred),
                pl.Series(f"lower_{name}", pred - radius),
                pl.Series(f"upper_{name}", pred + radius),
            )
        # Global explanation uses development/calibration evidence, not holdout-based model selection.
        sample_x, sample_y = (
            xc[-min(2000, len(xc)) :],
            cal["excess_return"].to_numpy()[-min(2000, len(xc)) :],
        )
        importance = permutation_importance(
            artifact["regressors"]["excess_return"],
            sample_x,
            sample_y,
            n_repeats=3,
            random_state=42,
            scoring="neg_mean_absolute_error",
            n_jobs=1,
        )
        report["global_permutation_importance"] = dict(
            zip(features, importance.importances_mean.tolist(), strict=True)
        )
    model_id = registry.save(artifact, report)
    scored = scored.with_columns(pl.lit(model_id).alias("model_id"))
    scored.write_parquet(registry.root / model_id / "holdout.parquet", compression="zstd")
    return model_id, report, scored


def infer(artifact: dict[str, Any], rows: pl.DataFrame) -> pl.DataFrame:
    features = artifact["features"]
    validate_features(features)
    clean = rows.drop_nulls(features).filter(
        pl.all_horizontal([pl.col(c).is_finite() for c in features])
    )
    if clean.is_empty():
        raise ValueError("No complete inference rows")
    x = clean.select(features).to_numpy()
    out = clean.select("symbol", "session", "cutoff_at")
    with threadpool_limits(limits=2):
        for name, model in artifact["classifiers"].items():
            p = positive_probability(model, x)
            cal = artifact["calibrators"][name]
            if cal is not None:
                p = positive_probability(cal, p.reshape(-1, 1))
            out = out.with_columns(pl.Series(f"p_{name}", p))
        for name, model in artifact["regressors"].items():
            prediction = model.predict(x)
            radius = artifact["radii"][name]
            out = out.with_columns(
                pl.Series(f"expected_{name}", prediction),
                pl.Series(f"lower_{name}", prediction - radius),
                pl.Series(f"upper_{name}", prediction + radius),
            )
    return out.with_columns(
        pl.lit(artifact["model_id"]).alias("model_id"),
        pl.lit("WAIT").alias("action"),
        pl.lit(False).alias("approved"),
    )


def ablate(
    panel: pl.DataFrame,
    groups: dict[str, list[str]],
    calibration_start: date,
    test_start: date,
    registry: Registry,
    **kwargs: Any,
) -> dict[str, Any]:
    """Predeclare groups. Match exact eligible rows across every comparison arm."""
    union = sorted(set(c for fields in groups.values() for c in fields))
    validate_features(union)
    matched = panel.drop_nulls(union).filter(
        pl.all_horizontal([pl.col(c).is_finite() for c in union])
    )
    if matched.is_empty():
        raise ValueError("No matched multimodal coverage")
    results = {}
    for name, fields in groups.items():
        model_id, report, _ = fit_market(
            matched, calibration_start, test_start, registry, features=fields, **kwargs
        )
        results[name] = {"model_id": model_id, "rows": report["rows"], "metrics": report["metrics"]}
    return {"matched_rows": matched.height, "input_rows": panel.height, "groups": results}
