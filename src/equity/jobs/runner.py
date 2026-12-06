import logging
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from filelock import FileLock
from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from equity.core.errors import EquityError
from equity.services.db import JobRun

log = logging.getLogger(__name__)


def run_job(
    name: str, work: Callable[[], dict[str, Any]], factory: sessionmaker[Session], state_dir: Path
) -> dict[str, Any]:
    if not name.replace("_", "").isalnum():
        raise ValueError("Invalid job name")
    state_dir.mkdir(parents=True, exist_ok=True)
    # A single host heavy-work lock prevents ETL/NLP/training resource contention.
    with FileLock(str(state_dir / "heavy-job.lock"), timeout=0):
        # PostgreSQL connection-scoped lease complements the shared-volume host lease.
        with factory() as lease:
            acquired = lease.scalar(text("SELECT pg_try_advisory_lock(732612909)"))
            if not acquired:
                raise EquityError("job_busy", "Another analytics job holds the database lease", 409)
            try:
                return _execute_job(name, work, factory)
            finally:
                lease.execute(text("SELECT pg_advisory_unlock(732612909)"))


def _execute_job(
    name: str, work: Callable[[], dict[str, Any]], factory: sessionmaker[Session]
) -> dict[str, Any]:
    now = datetime.now(UTC)
    run_id = str(uuid4())
    with factory.begin() as session:
        abandoned = session.scalars(select(JobRun).where(JobRun.status == "running")).all()
        for old in abandoned:
            old.status = "abandoned"
            old.finished_at = now
        previous = session.scalar(
            select(JobRun).where(JobRun.name == name).order_by(JobRun.started_at.desc()).limit(1)
        )
        if previous is not None and previous.status == "dead_letter":
            raise EquityError(
                "job_suspended", "Job exhausted retries; operator intervention required", 409
            )
        attempt = (
            previous.attempt + 1
            if previous is not None and previous.status in ("failed", "abandoned")
            else 1
        )
        session.add(
            JobRun(
                id=run_id, name=name, started_at=now, status="running", attempt=attempt, detail={}
            )
        )
    log.info("job_started")
    try:
        result = work()
    except Exception as exc:
        with factory.begin() as session:
            row = session.get(JobRun, run_id)
            assert row is not None
            row.status = "dead_letter" if row.attempt >= 3 else "failed"
            row.finished_at = datetime.now(UTC)
            row.detail = {"error_type": type(exc).__name__}  # No raw exception secrets/payloads.
        log.error("job_failed")
        raise
    with factory.begin() as session:
        row = session.get(JobRun, run_id)
        assert row is not None
        row.status = "succeeded"
        row.finished_at = datetime.now(UTC)
        row.detail = result
    log.info("job_succeeded")
    return result
