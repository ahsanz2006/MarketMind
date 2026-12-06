"""Additional growth objectives on exposed development only; final period is not reused."""

import os

os.environ.setdefault("POLARS_MAX_THREADS", "2")
os.environ.setdefault("OMP_NUM_THREADS", "2")

from datetime import date
from pathlib import Path

import polars as pl
from research_v2 import ENGINES, embargo

from equity.core.config import Settings
from equity.core.resources import heavy_work
from equity.data.storage import SnapshotStore, atomic_json
from equity.ml.earnings import fit_earnings, quarterly_targets
from equity.ml.financial_growth import growth_levels
from equity.ml.registry import Registry


@heavy_work
def main() -> None:
    settings = Settings()
    source = SnapshotStore(settings.data_dir / "curated").current("quarters", verify=True)
    quarters = growth_levels(pl.scan_parquet(str(source / "*.parquet")).collect(engine="streaming"))
    report = {
        "source_snapshot": source.name,
        "development_only": True,
        "final_evaluation": "BLOCKED: additional objectives were not frozen before final outcomes became exposed; await future data",
        "approval": False,
        "objectives": {},
    }
    for metric in ("revenue_growth", "net_income_growth", "margin_change"):
        panel = quarterly_targets(quarters, metric).filter(
            (pl.col("session") < date(2024, 1, 1)) & (pl.col("label_end") < date(2024, 1, 1))
        )
        results = {}
        for engine in ENGINES:
            model, result = fit_earnings(
                embargo(panel, date(2019, 1, 1), date(2021, 1, 1)),
                metric,
                [f"{metric}_first_reported", f"{metric}_lag4"],
                date(2019, 1, 1),
                date(2021, 1, 1),
                Registry(settings.data_dir / "research_models/growth_development"),
                engine,
            )
            results[engine] = {
                "model_id": model,
                "rows": result["rows"],
                "metrics": result["metrics"],
                "approved": False,
            }
        report["objectives"][metric] = results
        atomic_json(Path("docs/reports/growth-development-v2.json"), report)
    print({"objectives": list(report["objectives"]), "final_period_reused": False})


if __name__ == "__main__":
    main()
