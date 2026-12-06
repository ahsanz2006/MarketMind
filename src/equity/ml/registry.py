import json
import shutil
from pathlib import Path
from typing import Any
from uuid import uuid4

import joblib
from filelock import FileLock

from equity.core.errors import EquityError
from equity.data.storage import atomic_json, sha256


class Registry:
    def __init__(self, root: Path) -> None:
        self.root = root
        root.mkdir(parents=True, exist_ok=True)

    def save(self, artifact: dict[str, Any], report: dict[str, Any]) -> str:
        model_id = uuid4().hex
        stage = self.root / f".staging-{model_id}"
        stage.mkdir()
        package = Path(__file__).resolve().parents[1]
        sources = []
        for source in sorted(package.rglob("*.py")):
            relative = source.relative_to(package)
            target = stage / "source" / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            sources.append({"path": str(relative), "sha256": sha256(target)})
        report = {**report, "source_files": sources}
        lock = Path("uv.lock")
        if lock.exists():
            shutil.copy2(lock, stage / "uv.lock")
            report["lockfile_sha256"] = sha256(stage / "uv.lock")
        artifact.update(model_id=model_id, approved=False)
        joblib.dump(artifact, stage / "model.joblib")
        atomic_json(
            stage / "manifest.json",
            {
                **report,
                "model_id": model_id,
                "sha256": sha256(stage / "model.joblib"),
                "approved": False,
                "artifact_trust": "locally generated only; hashes do not make untrusted pickle safe",
            },
        )
        stage.rename(self.root / model_id)
        return model_id

    def load(self, model_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
        if len(model_id) != 32 or any(c not in "0123456789abcdef" for c in model_id):
            raise EquityError("invalid_model_id", "Invalid model identifier", 404)
        path = self.root / model_id
        if not (path / "manifest.json").exists():
            raise EquityError("model_not_found", "Model not found", 404)
        manifest = json.loads((path / "manifest.json").read_text())
        if sha256(path / "model.joblib") != manifest["sha256"]:
            raise EquityError("model_corrupt", "Model checksum mismatch", 503)
        # This directory must be writable only by trusted research processes.
        return joblib.load(path / "model.joblib"), manifest

    def record_review(self, model_id: str, evidence_path: Path) -> None:
        """Record an independent review. Does not mark a model investment-policy approved."""
        self.load(model_id)
        review = json.loads(evidence_path.read_text())
        required = (
            "reviewer",
            "data_quality",
            "temporal_integrity",
            "baseline_comparison",
            "calibration",
            "rights",
            "policy_validation",
        )
        if any(not review.get(k) for k in required):
            raise ValueError("Independent review evidence incomplete")
        with FileLock(str(self.root / ".review.lock")):
            atomic_json(self.root / model_id / "review.json", review)
