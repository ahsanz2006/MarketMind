"""Actual encrypted backup/restore of a labeled synthetic ledger into new disposable databases."""

import json
import os
import subprocess
import time
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from cryptography.fernet import InvalidToken
from pydantic import SecretStr
from sqlalchemy.engine import make_url

from equity.core.config import Settings
from equity.data.storage import atomic_json
from equity.domain.ledger import Transaction, replay
from equity.services.backup import backup, docker_command, fingerprint, restore
from equity.services.db import (
    PortfolioSignalState,
    ShadowPrediction,
    ShadowSettlement,
    make_engine,
    sessions_for,
)
from equity.services.portfolio import append_transaction, create_portfolio, transactions

pytestmark = pytest.mark.postgres


def test_actual_encrypted_backup_and_isolated_restore(tmp_path):
    container = os.environ.get("TEST_BACKUP_CONTAINER")
    base = os.environ.get("TEST_DATABASE_URL")
    if not container or not base:
        pytest.skip("Actual restore requires TEST_BACKUP_CONTAINER and TEST_DATABASE_URL")
    source_name, target_name = "backup_test_" + uuid4().hex, "restore_" + uuid4().hex
    role = make_url(base).username or "equity"
    settings = Settings(
        _env_file=None,
        database_url=SecretStr(
            make_url(base).set(database=source_name).render_as_string(hide_password=False)
        ),
    )
    docker_command(container, "createdb", "-U", role, source_name)
    started = time.perf_counter()
    try:
        subprocess.run(
            [str(Path(".venv/bin/alembic").resolve()), "upgrade", "head"],
            env={**os.environ, "EQUITY_DATABASE_URL": settings.database_url.get_secret_value()},
            capture_output=True,
            check=True,
        )
        engine = make_engine(settings.database_url.get_secret_value())
        factory = sessions_for(engine)
        with factory.begin() as session:
            pid = create_portfolio(
                session, "synthetic-backup-owner", "SYNTHETIC recovery fixture"
            ).id
            values = [
                dict(kind="DEPOSIT", amount="1000"),
                dict(kind="BUY", symbol="SYN", quantity="2.5", price="100", fee="1.25"),
                dict(kind="DIVIDEND", symbol="SYN", amount="3.21"),
                dict(kind="SPLIT", symbol="SYN", quantity="2"),
                dict(kind="SELL", symbol="SYN", quantity="1.25", price="60", fee=".50"),
                dict(kind="WITHDRAW", amount="50"),
                dict(kind="FEE", amount="2"),
            ]
            for index, payload in enumerate(values):
                append_transaction(
                    session,
                    pid,
                    "synthetic-backup-owner",
                    Transaction(occurred_at=datetime(2020, 1, index + 1, tzinfo=UTC), **payload),
                )
            prediction_id = str(uuid4())
            stamp = datetime(2020, 1, 1, tzinfo=UTC)
            session.add(
                ShadowPrediction(
                    id=prediction_id,
                    batch_id=str(uuid4()),
                    symbol="SYN",
                    horizon=7,
                    generated_at=stamp,
                    entry_session=date(2020, 1, 2),
                    exit_session=date(2020, 1, 13),
                    status="available",
                    record={
                        "synthetic": True,
                        "approved": False,
                        "action": "WAIT",
                        "reason": "synthetic backup fixture",
                    },
                )
            )
            session.flush()
            session.add(
                ShadowSettlement(
                    id=str(uuid4()),
                    prediction_id=prediction_id,
                    bars_snapshot="a" * 32,
                    evaluated_at=datetime(2020, 1, 14, tzinfo=UTC),
                    outcome={"synthetic": True, "future_return": 0.0},
                )
            )
            session.add(
                PortfolioSignalState(
                    portfolio_id=pid,
                    symbol="SYN",
                    action="WAIT",
                    source_version="synthetic-v3",
                    observed_at=stamp,
                )
            )
        with factory() as session:
            original = replay(transactions(session, pid), {"SYN": Decimal("61.25")})
        engine.dispose()
        key = tmp_path / "private.key"
        archive = backup(settings, container, key, tmp_path / "backups")
        before = fingerprint(settings)
        target = restore(settings, container, archive, key, target_name)
        assert fingerprint(target) == before
        restored_engine = make_engine(target.database_url.get_secret_value())
        with sessions_for(restored_engine)() as session:
            restored = replay(transactions(session, pid), {"SYN": Decimal("61.25")})
            assert original == restored
        restored_engine.dispose()
        # Existing restore target cannot be overwritten.
        with pytest.raises(RuntimeError):
            restore(settings, container, archive, key, target_name)
        # Authentication rejects corruption even if an attacker changes the public digest receipt.
        cipher = bytearray(archive.read_bytes())
        cipher[-10] ^= 1
        archive.write_bytes(cipher)
        manifest = json.loads(archive.with_suffix(".json").read_text())
        from equity.data.storage import sha256

        manifest["encrypted_sha256"] = sha256(archive)
        archive.with_suffix(".json").write_text(json.dumps(manifest))
        with pytest.raises(InvalidToken):
            restore(settings, container, archive, key, "restore_corrupt_" + uuid4().hex)
        receipt = {
            "fixture": "SYNTHETIC only; original working database untouched",
            "encrypted_backup": True,
            "isolated_restore": True,
            "existing_target_rejected": True,
            "authenticated_corruption_rejected": True,
            "schema_counts_hashes_equal": True,
            "ledger_replay_equal": True,
            "ledger_rows": before["ledger"]["rows"],
            "revision": before["revision"],
            "elapsed_seconds": time.perf_counter() - started,
            "cash": str(restored.cash),
            "nav": str(restored.nav),
            "holdings": len(restored.holdings),
            "key_owner_only": not bool(key.stat().st_mode & 0o077),
        }
        receipt_path = os.environ.get("BACKUP_RECEIPT_PATH")
        if receipt_path:
            atomic_json(Path(receipt_path), receipt)
    finally:
        docker_command(container, "dropdb", "-U", role, "--if-exists", target_name)
        docker_command(container, "dropdb", "-U", role, "--if-exists", source_name)
