"""Saved development predictions only; no exposed final outcomes or model refits."""

import json
from pathlib import Path

import numpy as np
import polars as pl

from equity.core.config import Settings
from equity.core.resources import heavy_work
from equity.data.storage import SnapshotStore, atomic_json
from equity.ml.validation import block_bootstrap_mean


@heavy_work
def main() -> None:
    settings = Settings()
    store = SnapshotStore(settings.data_dir / "curated")
    report = json.loads(Path("docs/reports/development-research-v3.json").read_text())
    results = {}
    for horizon in [90, 180, 252]:
        result = report["horizons"][str(horizon)]["combined"]
        root = settings.data_dir / "research_models/v3" / result["model_id"]
        frame = pl.read_parquet(root / "development.parquet")
        assert str(frame["label_end"].max()) < "2024-01-01"
        baseline = json.loads((root / "baselines.json").read_text())["values"]
        source = store.resolve(
            f"features_v3_{horizon}", result["lineage"]["feature_snapshot"], verify=True
        )
        frame = frame.join(
            pl.read_parquet(source / "panel.parquet").select("symbol", "session", "vol_21"),
            on=["symbol", "session"],
            validate="1:1",
        )
        output = {}
        for target in ["future_return", "realized_volatility", "forward_drawdown"]:
            truth = frame[target].to_numpy()
            candidate = frame["expected_" + target].to_numpy()
            naive = (
                frame["vol_21"].to_numpy()
                if target == "realized_volatility"
                else np.full(frame.height, baseline[target])
            )
            dates = (
                frame.select("session")
                .with_columns(pl.Series("delta", np.abs(truth - candidate) - np.abs(truth - naive)))
                .group_by("session")
                .agg(pl.col("delta").mean())
                .sort("session")
            )
            output[target] = {
                "paired_mae_delta": float(dates["delta"].mean()),
                "date_block_95_interval": list(
                    block_bootstrap_mean(dates["delta"].to_numpy(), block_size=horizon, draws=1000)
                ),
                "block_sessions": horizon,
                "dates": dates.height,
                "baseline": "trailing_21_session_volatility"
                if target == "realized_volatility"
                else "fixed_training_mean",
            }
        results[str(horizon)] = output
    atomic_json(
        Path("docs/reports/risk-uncertainty-v3.json"),
        {
            "development_only": True,
            "horizons": results,
            "interpretation": "Negative favors candidate; few independent long-horizon blocks, selection and regime limits remain; no automatic approval",
        },
    )
    print({"horizons": list(results), "final_outcomes_used": False})


if __name__ == "__main__":
    main()
