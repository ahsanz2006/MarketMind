"""Post-run descriptive diagnostics. Does not select parameters, tune or promote the heldout candidate."""

import json
from datetime import date
from pathlib import Path

import polars as pl

from equity.core.config import get_settings
from equity.data.storage import SnapshotStore, atomic_json, sha256
from equity.ml.backtest import daily_simulation
from equity.ml.evaluation import evaluate_holdout
from equity.ml.features import scan_bars
from equity.ml.registry import Registry
from equity.ml.validation import chronological_split

settings = get_settings()
store = SnapshotStore(settings.data_dir / "curated")
run = json.loads(Path("var/logs/historical-training.json").read_text())
model_id = run["model_id"]
registry = Registry(settings.data_dir / "models")
artifact, manifest = registry.load(model_id)
path = registry.root / model_id
features = store.resolve("features", manifest["snapshot"], verify=True)
panel = pl.read_parquet(features / "panel.parquet")
train, _, _ = chronological_split(
    panel.drop_nulls(artifact["features"] + ["target", "label_end"]),
    date.fromisoformat(manifest["calibration_start"]),
    date.fromisoformat(manifest["test_start"]),
)
pred = pl.read_parquet(path / "holdout.parquet")
report = evaluate_holdout(pred, panel, float(train["target"].to_numpy().mean()))
report["model_id"] = model_id
report["lockfile_sha256"] = sha256(Path("uv.lock"))
report["source_manifests"] = {
    "bars": json.loads((features / "manifest.json").read_text())["metadata"]["bars_snapshot"],
    "features": features.name,
    "news": store.current("news").name,
}
feature_manifest = json.loads((features / "manifest.json").read_text())
bars_source = store.resolve("bars", feature_manifest["metadata"]["bars_snapshot"], verify=True)
bars = (
    scan_bars(bars_source)
    .filter(pl.col("session") >= pred["session"].min())
    .collect(engine="streaming")
)
report["cost_sensitivity"] = {}
for cost in (0, 10, 20, 50):
    _, metrics = daily_simulation(pred, bars, cost_bps=cost)
    report["cost_sensitivity"][str(cost)] = metrics
atomic_json(path / "evaluation.json", report)
atomic_json(Path("docs/reports/historical-evaluation.json"), report)
# Durable review summaries, without serializing executable artifacts into source control.
atomic_json(Path("docs/reports/historical-model.json"), manifest)
atomic_json(
    Path("docs/reports/historical-backtest.json"), json.loads((path / "backtest.json").read_text())
)
print(json.dumps({"model_id": model_id, "diagnostics": str(path / "evaluation.json")}, indent=2))
