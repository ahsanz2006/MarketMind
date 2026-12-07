"""Bounded encrypted local PostgreSQL backup; restore only into a new named database."""

import os
import re
import shutil
import subprocess
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from cryptography.fernet import Fernet
from sqlalchemy import text
from sqlalchemy.engine import Connection, make_url

from equity.core.config import Settings
from equity.data.storage import atomic_json, sha256
from equity.services.db import make_engine

MAX_BACKUP_BYTES = 128 * 1024 * 1024


def private_file(path: Path, content: bytes) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())


def docker_command(container: str, *arguments: str, stdin: bytes | None = None) -> bytes:
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}", container):
        raise ValueError("Explicit Docker container name required")
    executable = shutil.which("docker")
    if executable is None:
        raise RuntimeError("Docker CLI must be on PATH")
    result = subprocess.run(
        [executable, "exec", "-i", container, *arguments],
        input=stdin,
        capture_output=True,
        timeout=300,
    )
    if result.returncode:
        # pg_restore stderr may contain personal ledger content, connection info or failed SQL.
        raise RuntimeError("PostgreSQL container operation failed; inspect privately")
    return result.stdout


def fingerprint(settings: Settings, connection: Connection | None = None) -> dict[str, Any]:
    """Schema, counts and record hashes; no private ledger contents in receipts."""
    import hashlib
    import json

    if connection is None:
        engine = make_engine(settings.database_url.get_secret_value())
        try:
            with engine.connect() as own_connection:
                return fingerprint(settings, own_connection)
        finally:
            engine.dispose()
    output: dict[str, Any] = {
        "revision": connection.scalar(text("SELECT version_num FROM alembic_version"))
    }
    for table in (
        "accounts",
        "portfolios",
        "ledger",
        "watchlists",
        "alerts",
        "valuation_snapshots",
        "shadow_predictions",
        "shadow_settlements",
        "portfolio_signal_states",
    ):
        digest = hashlib.sha256()
        count = 0
        order = "portfolio_id,symbol" if table == "portfolio_signal_states" else "id"
        rows = connection.execution_options(stream_results=True).execute(
            text(f'SELECT row_to_json(t)::text FROM (SELECT * FROM "{table}" ORDER BY {order}) t')
        )
        for row in rows:
            digest.update(
                json.dumps(json.loads(row[0]), sort_keys=True, separators=(",", ":")).encode()
            )
            digest.update(b"\n")
            count += 1
        output[table] = {"rows": count, "sha256": digest.hexdigest()}
    return output


def backup(settings: Settings, container: str, key_file: Path, destination: Path) -> Path:
    url = make_url(settings.database_url.get_secret_value())
    if not url.database or not url.username:
        raise ValueError("Explicit database and role required")
    if destination.is_symlink() or key_file.is_symlink():
        raise ValueError("Backup paths must not be symbolic links")
    destination.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not key_file.exists():
        key_file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        private_file(key_file, Fernet.generate_key())
    if key_file.stat().st_mode & 0o077:
        raise ValueError("Encryption key must be accessible only by its owner")
    # Server-side custom archive is written to a temporary file, never emitted to logs.
    name = "equity_" + uuid4().hex + ".dump"
    remote = "/tmp/" + name
    archive = destination / (name + ".fernet")
    client = shutil.which("docker")
    if client is None:
        raise RuntimeError("Docker CLI must be on PATH")
    source_engine = make_engine(settings.database_url.get_secret_value())
    source_connection = source_engine.connect().execution_options(isolation_level="REPEATABLE READ")
    try:
        snapshot = source_connection.scalar(text("SELECT pg_export_snapshot()"))
        source_fingerprint = fingerprint(settings, source_connection)
        docker_command(container, "install", "-m", "600", "/dev/null", remote)
        docker_command(
            container,
            "pg_dump",
            "-U",
            url.username,
            "-d",
            url.database,
            "--format=custom",
            "--snapshot=" + str(snapshot),
            "--file=" + remote,
        )
        docker_command(container, "pg_restore", "--list", remote)
        size = int(docker_command(container, "stat", "-c", "%s", remote))
        if size > MAX_BACKUP_BYTES:
            raise ValueError(
                "Backup exceeds 128 MiB encryption bound; use an operator-managed streaming backup service"
            )
        with tempfile.TemporaryDirectory(prefix="equity-backup-") as temporary:
            plain = Path(temporary) / "dump"
            result = subprocess.run(
                [client, "cp", container + ":" + remote, str(plain)],
                capture_output=True,
                timeout=300,
            )
            if result.returncode:
                raise RuntimeError("Cannot copy backup archive")
            plain.chmod(0o600)
            private_file(archive, Fernet(key_file.read_bytes()).encrypt(plain.read_bytes()))
        atomic_json(
            archive.with_suffix(".json"),
            {
                "created_at": datetime.now(UTC),
                "encrypted_sha256": sha256(archive),
                "cipher": "cryptography.fernet authenticated encryption",
                "format": "pg_dump custom",
                "fingerprint": source_fingerprint,
                "limit_bytes": MAX_BACKUP_BYTES,
            },
        )
        archive.with_suffix(".json").chmod(0o600)
        return archive
    finally:
        source_connection.close()
        source_engine.dispose()
        docker_command(container, "rm", "-f", remote)


def restore(
    settings: Settings, container: str, archive: Path, key_file: Path, database: str
) -> Settings:
    if not re.fullmatch(r"restore_[a-z0-9_]{1,50}", database):
        raise ValueError("Restoration requires a new restore_* database")
    if archive.stat().st_size > MAX_BACKUP_BYTES * 2:
        raise ValueError("Encrypted backup exceeds bounded restore limit")
    cipher = Fernet(key_file.read_bytes())
    encrypted = archive.read_bytes()
    import json

    manifest = json.loads(archive.with_suffix(".json").read_text())
    if sha256(archive) != manifest["encrypted_sha256"]:
        raise ValueError("Backup integrity mismatch")
    plain = cipher.decrypt(encrypted)  # Authentication checked before any SQL restoration.
    url = make_url(settings.database_url.get_secret_value())
    role = url.username or "equity"
    # CREATE DATABASE fails if the target exists; no DROP or overwrite path is present.
    docker_command(container, "createdb", "-U", role, database)
    docker_command(
        container,
        "pg_restore",
        "-U",
        role,
        "--dbname=" + database,
        "--no-owner",
        "--exit-on-error",
        stdin=plain,
    )
    target = settings.model_copy(
        update={
            "database_url": settings.database_url.__class__(
                url.set(database=database).render_as_string(hide_password=False)
            )
        }
    )
    if fingerprint(target) != manifest["fingerprint"]:
        raise RuntimeError("Restored row-count/schema/hash reconciliation failed")
    return target
