"""Reproduce the fixed historical candidate without changing features, parameters or holdout protocol."""

from datetime import date
from pathlib import Path

import numpy as np
import polars as pl

from equity.core.config import get_settings
from equity.data.storage import SnapshotStore, atomic_json
from equity.ml.registry import Registry
from equity.ml.training import fit_market

settings = get_settings()
store = SnapshotStore(settings.data_dir / "curated")
registry = Registry(settings.data_dir / "models")
original = "1535e9ca51904f03b58d40707c2a0c84"
_, original_manifest = registry.load(original)
source = store.resolve("features", original_manifest["snapshot"], verify=True)
panel = pl.read_parquet(source / "panel.parquet")
model_id, report, scored = fit_market(
    panel, date(2019, 1, 1), date(2021, 1, 1), registry, source_manifest=source.name
)
previous = pl.read_parquet(registry.root / original / "holdout.parquet").sort(["session", "symbol"])
scored = scored.sort(["session", "symbol"])
columns = [c for c in scored.columns if c.startswith(("p_", "expected_", "lower_", "upper_"))]
max_difference = 0.0
for column in columns:
    assert np.allclose(previous[column].to_numpy(), scored[column].to_numpy(), rtol=0, atol=1e-12)
    max_difference = max(
        max_difference,
        float(np.max(np.abs(previous[column].to_numpy() - scored[column].to_numpy()))),
    )
_, manifest = registry.load(model_id)
atomic_json(
    Path("docs/reports/reproducibility.json"),
    {
        "original_model_id": original,
        "reproduction_model_id": model_id,
        "rows": scored.height,
        "prediction_columns": columns,
        "absolute_tolerance": 1e-12,
        "max_absolute_difference": max_difference,
        "status": "passed",
        "approved": False,
        "source_files_archived": len(manifest["source_files"]),
        "lockfile_sha256": manifest["lockfile_sha256"],
        "interpretation": "Fixed protocol repeated only for reproducibility; holdout already observed; no tuning or promotion",
    },
)
print("Fixed-protocol prediction reproducibility passed")
