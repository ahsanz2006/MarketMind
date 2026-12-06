import hashlib
import json
import os
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import duckdb
from filelock import FileLock

from equity.core.config import Settings
from equity.core.errors import EquityError


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        with tmp.open("w") as stream:
            json.dump(value, stream, indent=2, default=str, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


@contextmanager
def analytics(
    settings: Settings, database: str = ":memory:"
) -> Iterator[duckdb.DuckDBPyConnection]:
    spill = settings.state_dir / "spill" / uuid4().hex
    spill.mkdir(parents=True, exist_ok=True)
    conn = duckdb.connect(
        database,
        config={
            "TimeZone": "UTC",
            "memory_limit": settings.duckdb_memory,
            "threads": settings.threads,
            "temp_directory": str(spill.resolve()),
            "max_temp_directory_size": "20GB",
            "preserve_insertion_order": False,
        },
    )
    try:
        yield conn
    finally:
        conn.close()
        shutil.rmtree(spill, ignore_errors=True)


class SnapshotStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        # Readers may have an empty read-only mount. Only writers create directories.

    @contextmanager
    def writer(self, dataset: str, metadata: dict[str, Any]) -> Iterator[Path]:
        if not dataset.replace("_", "").isalnum():
            raise ValueError("Invalid dataset name")
        base = self.root / dataset
        base.mkdir(parents=True, exist_ok=True)
        with FileLock(str(base / ".writer.lock"), timeout=0):
            sid = uuid4().hex
            stage = base / f".staging-{sid}"
            stage.mkdir()
            try:
                yield stage
                files = sorted(stage.rglob("*.parquet"))
                if not files:
                    raise EquityError("empty_snapshot", "No accepted Parquet output")
                manifest = {
                    "id": sid,
                    "dataset": dataset,
                    "created_at": datetime.now(UTC),
                    "transform_version": "1",
                    "metadata": metadata,
                    "files": [
                        {
                            "path": str(f.relative_to(stage)),
                            "bytes": f.stat().st_size,
                            "sha256": sha256(f),
                        }
                        for f in files
                    ],
                }
                atomic_json(stage / "manifest.json", manifest)
                stage.rename(base / sid)
                atomic_json(base / "current.json", {"id": sid})
            finally:
                if stage.exists():
                    shutil.rmtree(stage)

    def current(self, dataset: str, verify: bool = False) -> Path:
        if not dataset.replace("_", "").isalnum():
            raise ValueError("Invalid dataset name")
        base = self.root / dataset
        pointer = base / "current.json"
        if not pointer.exists():
            raise EquityError("dataset_unavailable", f"Dataset unavailable: {dataset}", 503)
        sid = json.loads(pointer.read_text())["id"]
        return self.resolve(dataset, sid, verify)

    def resolve(self, dataset: str, sid: str, verify: bool = False) -> Path:
        """Resolve immutable provenance independently of a later active snapshot."""
        if not dataset.replace("_", "").isalnum():
            raise ValueError("Invalid dataset name")
        base = self.root / dataset
        if len(sid) != 32 or any(c not in "0123456789abcdef" for c in sid):
            raise EquityError("invalid_manifest", "Invalid snapshot pointer", 503)
        path = base / sid
        if not (path / "manifest.json").exists():
            raise EquityError("snapshot_missing", "Referenced snapshot unavailable", 503)
        manifest = json.loads((path / "manifest.json").read_text())
        if verify:
            for item in manifest["files"]:
                file = (path / item["path"]).resolve()
                if not file.is_relative_to(path.resolve()) or sha256(file) != item["sha256"]:
                    raise EquityError("snapshot_corrupt", "Snapshot checksum mismatch", 503)
        return path
