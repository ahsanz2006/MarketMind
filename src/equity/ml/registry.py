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

    def activate_shadow(
        self, model_id: str, actor: str, reason: str, expected_event_id: str | None = None
    ) -> dict[str, Any]:
        """Atomic research selection with immutable audit history; never grants policy approval."""
        from datetime import UTC, datetime

        if not actor.strip() or not reason.strip() or len(actor) > 100 or len(reason) > 500:
            raise ValueError("Bounded operator and reason required")
        _, manifest = self.load(model_id)
        with FileLock(str(self.root / ".activation.lock"), timeout=0):
            pointer = self.root / "shadow.json"
            previous = json.loads(pointer.read_text()) if pointer.exists() else None
            if expected_event_id is not None and (
                previous is None or previous["event_id"] != expected_event_id
            ):
                raise EquityError(
                    "activation_conflict", "Shadow selection changed during rollback", 409
                )
            event = {
                "event_id": uuid4().hex,
                "at": datetime.now(UTC),
                "actor": actor,
                "reason": reason,
                "model_id": model_id,
                "sha256": manifest["sha256"],
                "previous_model_id": previous["model_id"] if previous else None,
                "channel": "shadow",
                "policy_approved": False,
            }
            atomic_json(self.root / "audit" / f"{event['event_id']}.json", event)
            atomic_json(pointer, event)
            return event

    def shadow(self) -> tuple[dict[str, Any], dict[str, Any]]:
        path = self.root / "shadow.json"
        if not path.exists():
            raise EquityError("shadow_unavailable", "No shadow model selected", 503)
        pointer = json.loads(path.read_text())
        artifact, manifest = self.load(pointer["model_id"])
        if manifest["sha256"] != pointer["sha256"]:
            raise EquityError("model_corrupt", "Shadow pointer checksum mismatch", 503)
        return artifact, manifest

    def rollback_shadow(self, actor: str, reason: str) -> dict[str, Any]:
        # Prior ID is from the current audit record, never an arbitrary supplied artifact path.
        pointer = json.loads((self.root / "shadow.json").read_text())
        previous = pointer.get("previous_model_id")
        if not previous:
            raise EquityError("rollback_unavailable", "No prior shadow model", 409)
        return self.activate_shadow(previous, actor, reason, expected_event_id=pointer["event_id"])
