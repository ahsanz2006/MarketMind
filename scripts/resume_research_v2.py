# ruff: noqa: E402
"""Locked-protocol research. Existing 2021-23 is development; final outcomes are evaluated once."""

import os

for variable in (
    "POLARS_MAX_THREADS",
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
):
    os.environ[variable] = "2"

import json
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl

from equity.core.clock import sessions
from equity.core.config import Settings
from equity.core.resources import heavy_work
from equity.data.storage import SnapshotStore, atomic_json, sha256
from equity.ml.backtest import daily_simulation
from equity.ml.earnings import fit_earnings, quarterly_targets
from equity.ml.evaluation import evaluate_holdout
from equity.ml.registry import Registry
from equity.ml.technical import ADVANCED_TECHNICAL
from equity.ml.training import fit_market
from equity.ml.validation import chronological_split

FINANCIAL = ["revenue_yoy", "net_income_yoy", "eps_yoy", "profit_margin", "liabilities_assets"]
MACRO = [
    "macro_FEDFUNDS",
    "macro_CPIAUCSL_yoy",
    "macro_UNRATE",
    "macro_T10Y2Y",
    "macro_GDPC1_yoy",
    "macro_INDPRO_yoy",
]
NEWS = ["news_count_21d", "news_sentiment_21d", "news_negative_21d", "news_sources_21d"]
ENGINES = ["linear", "ridge", "elasticnet", "randomforest", "hist", "xgboost", "lightgbm"]


def embargo(panel: pl.DataFrame, cal: date, test: date) -> pl.DataFrame:
    def before(day: date) -> date:
        return sessions(day - timedelta(days=25), day - timedelta(days=1))[-5]

    return panel.filter(
        ((pl.col("session") < cal) & (pl.col("label_end") < before(cal)))
        | (
            (pl.col("session") >= cal)
            & (pl.col("session") < test)
            & (pl.col("label_end") < before(test))
        )
        | (pl.col("session") >= test)
    )


def market_trial(
    panel: pl.DataFrame,
    features: list[str],
    engine: str,
    horizon: int,
    root: Path,
    source: str,
    cal: date = date(2019, 1, 1),
    test: date = date(2021, 1, 1),
) -> dict[str, Any]:
    panel = embargo(panel, cal, test)
    started = time.perf_counter()
    model, report, scored = fit_market(
        panel,
        cal,
        test,
        Registry(root),
        features=features,
        engine=engine,
        horizon=horizon,
        source_manifest=source,
    )
    eligible = panel.drop_nulls(
        features
        + [
            "target",
            "absolute_target",
            "downside_target",
            "future_return",
            "excess_return",
            "label_end",
        ]
    )
    train, _, _ = chronological_split(eligible, cal, test)
    diagnostics = evaluate_holdout(scored, eligible, float(train["target"].mean()))
    manifest = json.loads((root / model / "manifest.json").read_text())
    return {
        "model_id": model,
        "artifact_sha256": manifest["sha256"],
        "root": str(root),
        "engine": engine,
        "features": features,
        "rows": report["rows"],
        "metrics": report["metrics"],
        "evaluation": diagnostics,
        "training_seconds": time.perf_counter() - started,
        "parameters": report["parameters"],
        "seed": 42,
        "source_snapshot": source,
        "approved": False,
    }


@heavy_work
def main() -> None:
    settings = Settings()
    store = SnapshotStore(settings.data_dir / "curated")
    report_path = Path("docs/reports/research-v2-results.json")
    marker = Path("var/final-holdout-v2-resume.claim")
    if marker.exists() or report_path.exists():
        raise RuntimeError("Final evaluation already resumed; no automatic rerun permitted")
    frozen = json.loads(Path("docs/reports/research-v2-frozen-selection.json").read_text())
    protocol = Path("docs/reports/research-protocol-v2.json")
    if sha256(protocol) != frozen["protocol_sha256"]:
        raise RuntimeError("Frozen protocol changed")
    for family in ("final", "financial_final"):
        root = settings.data_dir / "research_models" / family
        if root.exists() and list(root.glob("*/holdout.parquet")):
            raise RuntimeError("Final artifacts already exist; manual stage recovery required")
    report = json.loads(Path("docs/reports/research-v2-development.json").read_text())
    report["recovery"] = {
        "reason": "Original run failed before final training while serializing an undefined development rank correlation",
        "frozen_selection_preserved": True,
        "development_retrained": False,
        "original_script_sha256": sha256(
            settings.data_dir / "research_models/protocol_v2/research_v2.py"
        ),
        "resume_script_sha256": sha256(Path(__file__)),
    }
    report["financial_development"] = {}
    # Original completed 21 fits are ordered within each metric by the locked engine loop.
    root = settings.data_dir / "research_models/financial_development"
    manifests = sorted(root.glob("*/manifest.json"), key=lambda p: p.stat().st_mtime_ns)
    for metric in ("revenue", "net_income", "eps"):
        files = [p for p in manifests if json.loads(p.read_text()).get("metric") == metric]
        if len(files) != len(ENGINES):
            raise RuntimeError(
                "Incomplete development artifacts; cannot reconstruct engine ordering"
            )
        report["financial_development"][metric] = {}
        for engine, path in zip(ENGINES, files, strict=True):
            manifest = json.loads(path.read_text())
            if sha256(path.parent / "model.joblib") != manifest["sha256"]:
                raise RuntimeError("Development artifact hash mismatch")
            report["financial_development"][metric][engine] = {
                "model_id": manifest["model_id"],
                "root": str(root),
                "engine": engine,
                "artifact_sha256": manifest["sha256"],
                "rows": manifest["rows"],
                "metrics": manifest["metrics"],
                "approved": False,
                "engine_recovery": "Locked loop order and filesystem creation order; no development refit",
            }
    groups = {
        "technical": ADVANCED_TECHNICAL,
        "fundamental": FINANCIAL,
        "macro": MACRO,
        "news_events": NEWS,
        "technical_fundamental": [*ADVANCED_TECHNICAL, *FINANCIAL],
        "technical_news": [*ADVANCED_TECHNICAL, *NEWS],
        "technical_fundamental_macro": [*ADVANCED_TECHNICAL, *FINANCIAL, *MACRO],
        "combined": [*ADVANCED_TECHNICAL, *FINANCIAL, *MACRO, *NEWS],
    }
    report["ablations"] = {"matched_input_rows": 8418, "historically_deployable": False}
    root = settings.data_dir / "research_models/retrospective"
    for path in root.glob("*/manifest.json"):
        manifest = json.loads(path.read_text())
        name = next(name for name, values in groups.items() if values == manifest["features"])
        report["ablations"][name] = {
            "model_id": manifest["model_id"],
            "root": str(root),
            "features": manifest["features"],
            "artifact_sha256": manifest["sha256"],
            "rows": manifest["rows"],
            "metrics": manifest["metrics"],
            "approved": False,
        }
    selected, financial_selected = frozen["stock"], frozen["financial"]
    panels = {}
    for horizon in (7, 30, 90):
        source = store.current(f"features_v2_{horizon}", verify=True)
        panels[horizon] = (pl.read_parquet(source / "panel.parquet"), source.name)
    quarter_source = store.current("quarters", verify=True)
    q = pl.scan_parquet(str(quarter_source / "*.parquet")).collect(engine="streaming")
    marker.write_text(json.dumps({"started_at": str(datetime.now(UTC)), "frozen": frozen}))
    atomic_json(report_path, report)
    for horizon_text, selection in selected.items():
        horizon = int(horizon_text)
        panel, source_id = panels[horizon]
        features = [*ADVANCED_TECHNICAL, *FINANCIAL, *MACRO]
        report["final"][horizon_text] = {}
        for objective, engine in selection.items():
            atomic_json(
                Path("var/research-v2-progress.json"),
                {"stage": "locked_final_stock", "horizon": horizon, "objective": objective},
            )
            trial = market_trial(
                panel,
                features,
                engine,
                horizon,
                settings.data_dir / "research_models/final",
                source_id,
                date(2024, 1, 1),
                date(2025, 1, 1),
            )
            trial["frozen_objective"] = objective
            trial["approval_reasons"] = [
                "Independent policy and rights review absent",
                "Point-in-time universe/delisting/price vintages absent",
                "No approved valuation/event evidence orchestration",
            ]
            report["final"][horizon_text][objective] = trial
            if objective == "return":
                root = Path(trial["root"]) / trial["model_id"]
                pred = pl.read_parquet(root / "holdout.parquet").join(
                    panel.select("symbol", "session", "ret_21"),
                    on=["symbol", "session"],
                    how="left",
                    validate="1:1",
                )
                bars = (
                    pl.scan_parquet(str(store.current("bars") / "*.parquet"))
                    .filter(pl.col("session") >= pred["session"].min())
                    .collect(engine="streaming")
                )
                results = {}
                for strategy in ("model", "equal_weight", "momentum", "cash"):
                    curve, metrics = daily_simulation(
                        pred,
                        bars,
                        top_k=5,
                        cost_bps=20,
                        rebalance_sessions=horizon,
                        strategy=strategy,
                    )
                    curve.write_parquet(root / f"daily-{strategy}.parquet")
                    returns = (
                        np.diff(np.r_[1.0, curve["nav"].to_numpy()])
                        / np.r_[1.0, curve["nav"].to_numpy()][:-1]
                    )
                    downside = float(np.sqrt(np.mean(np.minimum(returns, 0) ** 2)))
                    metrics["metrics"]["sortino_zero_target"] = (
                        float(returns.mean() / downside * np.sqrt(252)) if downside > 0 else None
                    )
                    years = (curve["session"][-1] - curve["session"][0]).days / 365.25
                    metrics["metrics"]["cagr"] = (
                        float(curve["nav"][-1] ** (1 / years) - 1) if years > 0 else None
                    )
                    metrics["metrics"]["positive_daily_fraction"] = float((returns > 0).mean())
                    results[strategy] = metrics
                results["cost_sensitivity"] = {}
                for cost in (0, 50):
                    _, metrics = daily_simulation(pred, bars, 5, cost, horizon, "model")
                    results["cost_sensitivity"][str(cost)] = metrics
                report["backtests"][horizon_text] = results
            atomic_json(report_path, report)
    for metric, engine in financial_selected.items():
        panel = quarterly_targets(q, metric)
        root = settings.data_dir / "research_models/financial_final"
        model, result = fit_earnings(
            embargo(panel, date(2024, 1, 1), date(2025, 1, 1)),
            metric,
            [f"{metric}_first_reported", f"{metric}_lag4"],
            date(2024, 1, 1),
            date(2025, 1, 1),
            Registry(root),
            engine,
        )
        scored = pl.read_parquet(root / model / "holdout.parquet")
        truth = panel.select(
            "symbol", "fiscal_index", "seasonal_baseline", f"{metric}_first_reported"
        )
        scored = scored.join(truth, on=["symbol", "fiscal_index"], validate="1:1")
        per_company = []
        for key, frame in scored.group_by("symbol"):
            errors = frame["prediction"].to_numpy() - frame[f"next_{metric}"].to_numpy()
            per_company.append(
                {
                    "symbol": key[0],
                    "observations": frame.height,
                    "mae": float(np.abs(errors).mean()),
                    "rmse": float(np.sqrt(np.mean(errors**2))),
                    "bias": float(errors.mean()),
                }
            )
            historical = panel.filter(
                (pl.col("symbol") == key[0])
                & (pl.col("session") < date(2024, 1, 1))
                & (pl.col("label_end") < date(2024, 1, 1))
            ).drop_nulls([f"next_{metric}"])
            scale = (
                float(np.abs(historical[f"next_{metric}"].to_numpy()).mean())
                if historical.height
                else 0.0
            )
            per_company[-1]["mae_over_training_mean_absolute_outcome"] = (
                float(np.abs(errors).mean() / scale) if scale > 0 else None
            )
        deltas = np.abs(
            scored["prediction"].to_numpy() - scored[f"next_{metric}"].to_numpy()
        ) - np.abs(scored["seasonal_baseline"].to_numpy() - scored[f"next_{metric}"].to_numpy())
        clustered = (
            scored.with_columns(
                pl.Series("mae_delta", deltas),
                pl.col("next_release_at").dt.truncate("1q").alias("release_quarter"),
            )
            .group_by("release_quarter")
            .agg(pl.col("mae_delta").sum().alias("error_sum"), pl.len().alias("count"))
        )
        intervals = []
        rng = np.random.default_rng(42)
        for _ in range(1000):
            indices = rng.integers(0, clustered.height, size=clustered.height)
            intervals.append(
                float(
                    clustered["error_sum"].to_numpy()[indices].sum()
                    / clustered["count"].to_numpy()[indices].sum()
                )
            )
        report["financial_final"][metric] = {
            "model_id": model,
            "root": str(root),
            "engine": engine,
            "rows": result["rows"],
            "metrics": result["metrics"],
            "by_company": per_company,
            "approval": False,
            "target_basis": "First available SEC filing, not IR first release",
            "relative_mae_vs_seasonal": result["metrics"]["mae"]
            / result["metrics"]["seasonal_baseline"]["mae"]
            if result["metrics"]["seasonal_baseline"]["mae"] > 0
            else None,
            "paired_mae_delta_vs_seasonal": {
                "mean": float(deltas.mean()),
                "release_quarter_bootstrap_95_interval": [
                    float(np.quantile(intervals, 0.025)),
                    float(np.quantile(intervals, 0.975)),
                ],
                "clusters": clustered.height,
                "draws": 1000,
                "seed": 42,
                "limitation": "Few release-quarter clusters; exploratory, not proof of forecasting superiority",
            },
        }
        atomic_json(report_path, report)
    report["finished_at"] = datetime.now(UTC)
    report["current_policy_distribution"] = {
        "WAIT": 20,
        "BUY": 0,
        "HOLD": 0,
        "SELL": 0,
        "reason": "All candidates remain unapproved; no thresholds weakened",
    }
    atomic_json(report_path, report)
    print(
        json.dumps(
            {
                "stock_horizons": list(report["final"]),
                "financial_metrics": list(report["financial_final"]),
                "ablation_matched_rows": report["ablations"]["matched_input_rows"],
                "approved": False,
            }
        )
    )


if __name__ == "__main__":
    main()
