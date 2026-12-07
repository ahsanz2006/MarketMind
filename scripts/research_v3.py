# ruff: noqa: E402
"""Run fixed development-only v3 protocol, preserving every frozen v2 artifact/report."""

import os

for name in ["POLARS_MAX_THREADS", "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"]:
    os.environ[name] = "2"

from pathlib import Path

import polars as pl

from equity.core.config import Settings
from equity.core.resources import heavy_work
from equity.data.macro import join_macro
from equity.data.storage import SnapshotStore, atomic_json, sha256
from equity.ml.features import temporal_join
from equity.ml.registry import Registry
from equity.ml.research_v3 import GROUPS, add_filing_features, fit_candidate, risk_targets
from equity.ml.technical import advanced_panel


@heavy_work
def main() -> None:
    settings = Settings()
    store = SnapshotStore(settings.data_dir / "curated")
    protocol = Path("docs/reports/research-protocol-v3.json")
    report_path = Path("docs/reports/development-research-v3.json")
    if report_path.exists():
        raise RuntimeError("V3 results already recorded; do not silently rerun")
    sources = {
        d: store.current(d, verify=True)
        for d in ["bars", "financial_indicators_v3", "macro", "events"]
    }
    bars = (
        pl.scan_parquet(str(sources["bars"] / "*.parquet"))
        .filter(pl.col("session") >= pl.date(2010, 1, 1))
        .collect(engine="streaming")
    )
    financial = pl.scan_parquet(str(sources["financial_indicators_v3"] / "*.parquet")).collect(
        engine="streaming"
    )
    # Recompute exact calendar lags into a new in-memory timeline; never promote old pointers.
    from equity.data.macro import macro_timeline

    macro = macro_timeline(
        pl.scan_parquet(str(sources["macro"] / "*.parquet"))
        .filter(pl.col("series") != "VIXCLS")
        .collect(engine="streaming")
    )
    events = pl.scan_parquet(str(sources["events"] / "*.parquet")).collect(engine="streaming")
    report = {
        "protocol_sha256": sha256(protocol),
        "frozen_v2_untouched": True,
        "horizons": {},
        "valuation_arm": "BLOCKED: historical comparable PIT valuation basis absent",
        "prospective_models": {},
    }
    lineage = {name: path.name for name, path in sources.items()}
    lineage["protocol_sha256"] = sha256(protocol)
    for h in [7, 30, 90, 180, 252]:
        panel = advanced_panel(bars, h)
        cols = [c for c in financial.columns if c not in ["symbol", "available_at"]]
        panel = temporal_join(panel, financial, cols).with_columns(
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
        panel = add_filing_features(join_macro(panel, macro), events).join(
            risk_targets(bars, h), on=["symbol", "session"], validate="1:1"
        )
        with store.writer(f"features_v3_{h}", lineage) as stage:
            panel.write_parquet(stage / "panel.parquet")
        source = store.current(f"features_v3_{h}")
        report["horizons"][str(h)] = {}
        arms = GROUPS if h in [90, 180, 252] else {"combined": GROUPS["combined"]}
        for arm, columns in arms.items():
            atomic_json(Path("var/research-v3-progress.json"), {"horizon": h, "arm": arm})
            root = settings.data_dir / "research_models/v3"
            model_id, result = fit_candidate(
                panel,
                columns,
                h,
                Registry(root),
                {**lineage, "feature_snapshot": source.name},
                risk=arm == "combined",
            )
            report["horizons"][str(h)][arm] = {
                "model_id": model_id,
                "artifact_sha256": sha256(root / model_id / "model.joblib"),
                **result,
            }
            if arm == "combined":
                report["prospective_models"][str(h)] = {
                    "model_id": model_id,
                    "artifact_sha256": sha256(root / model_id / "model.joblib"),
                    "feature_snapshot": source.name,
                }
            atomic_json(Path("var/research-v3-development-checkpoint.json"), report)
    atomic_json(report_path, report)
    print({"horizons": list(report["horizons"]), "final_outcomes_read": False})


if __name__ == "__main__":
    main()
