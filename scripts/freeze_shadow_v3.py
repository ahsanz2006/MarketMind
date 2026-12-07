"""Freeze numerical training baselines once, without modifying archived candidate artifacts."""

import json
from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
import polars as pl

from equity.core.config import Settings
from equity.data.storage import SnapshotStore, atomic_json, sha256
from equity.ml.research_v3 import development_rows
from equity.ml.technical import ADVANCED_TECHNICAL
from equity.ml.training import panel_digest
from equity.ml.validation import chronological_split

settings = Settings()
report = json.loads(Path("docs/reports/development-research-v3.json").read_text())
selection = report["prospective_models"]
store = SnapshotStore(settings.data_dir / "curated")
for h, model in selection.items():
    path = settings.data_dir / "research_models/v3" / model["model_id"]
    manifest = json.loads((path / "manifest.json").read_text())
    source = store.resolve(f"features_v3_{h}", model["feature_snapshot"], verify=True)
    panel = development_rows(pl.read_parquet(source / "panel.parquet")).drop_nulls(
        [
            *ADVANCED_TECHNICAL,
            "future_return",
            "excess_return",
            "absolute_target",
            "target",
            "downside_target",
            "realized_volatility",
            "forward_drawdown",
            "label_end",
        ]
    )
    if manifest["lineage"]["feature_snapshot"] != source.name:
        raise RuntimeError("Training snapshot mismatch")
    legacy_digest_matches = panel_digest(panel) == manifest["panel_sha256"]
    train, cal, development = chronological_split(panel, date(2018, 1, 1), date(2020, 1, 1))
    if {
        "train": train.height,
        "calibration": cal.height,
        "development": development.height,
    } != manifest["rows"]:
        raise RuntimeError("Training population mismatch")
    values = {
        target: float(train[target].mean())
        for target in ["future_return", "excess_return", "realized_volatility", "forward_drawdown"]
    }
    values.update(
        {
            "p_" + target: float(train[target].mean())
            for target in ["target", "absolute_target", "downside_target"]
        }
    )
    references = {}
    for feature in manifest["features"]:
        values_array = train[feature].to_numpy().astype(float)
        references[feature] = {
            "mean": float(np.nanmean(values_array)) if np.isfinite(values_array).any() else None,
            "std": float(np.nanstd(values_array)) if np.isfinite(values_array).any() else None,
            "missing_rate": float(np.isnan(values_array).mean()),
        }
    baseline = path / "baselines.json"
    if baseline.exists():
        raise RuntimeError("Baselines already frozen")
    atomic_json(
        baseline,
        {
            "frozen_at": datetime.now(UTC),
            "training_panel_sha256": manifest["panel_sha256"],
            "feature_file_sha256": sha256(source / "panel.parquet"),
            "decoded_panel_sha256": panel_digest(panel.rechunk()),
            "legacy_ipc_digest_matches_after_parquet": legacy_digest_matches,
            "legacy_digest_note": "IPC physical null buffers/chunks are not a canonical Parquet roundtrip fingerprint; immutable source file identity and split populations checked",
            "values": values,
            "features": references,
        },
    )
    model["baselines_sha256"] = sha256(baseline)
atomic_json(Path("docs/reports/prospective-model-selection-v3.json"), selection)
atomic_json(settings.state_dir / "candidate-selection-v3.json", selection)
print({"frozen_models": len(selection), "final_outcomes_used": False})
