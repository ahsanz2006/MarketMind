import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

from filelock import FileLock
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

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
        now = datetime.now(UTC)
        run_id = str(uuid4())
        with factory.begin() as session:
            abandoned = session.scalars(
                select(JobRun).where(
                    JobRun.status == "running", JobRun.started_at < now - timedelta(hours=2)
                )
            ).all()
            for old in abandoned:
                old.status = "abandoned"
                old.finished_at = now
            session.add(JobRun(id=run_id, name=name, started_at=now, status="running", detail={}))
        log.info("job_started")
        try:
            result = work()
        except Exception as exc:
            with factory.begin() as session:
                row = session.get(JobRun, run_id)
                assert row is not None
                row.status = "failed"
                row.finished_at = datetime.now(UTC)
                row.detail = {
                    "error_type": type(exc).__name__
                }  # No raw exception secrets/payloads.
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
