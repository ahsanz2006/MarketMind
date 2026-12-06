from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Event
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from equity.core.errors import EquityError
from equity.jobs.runner import run_job
from equity.services.db import JobRun

pytestmark = pytest.mark.postgres


def test_retry_dead_letter_and_recent_abandoned_recovery(pg, tmp_path):
    factory = sessionmaker(pg)
    with factory.begin() as session:
        session.add(
            JobRun(
                id=str(uuid4()),
                name="recovery",
                status="running",
                started_at=datetime.now(UTC),
                attempt=1,
                detail={},
            )
        )
    assert run_job("recovery", lambda: {"ok": True}, factory, tmp_path) == {"ok": True}
    with factory() as session:
        rows = session.scalars(
            select(JobRun).where(JobRun.name == "recovery").order_by(JobRun.started_at)
        ).all()
        assert [r.status for r in rows] == ["abandoned", "succeeded"]
        assert rows[-1].attempt == 2

    def fail():
        raise ValueError("SYNTHETIC secret must not enter job detail")

    for _ in range(3):
        with pytest.raises(ValueError):
            run_job("failure", fail, factory, tmp_path)
    with pytest.raises(EquityError, match="exhausted"):
        run_job("failure", lambda: {"unexpected": True}, factory, tmp_path)
    with factory() as session:
        rows = session.scalars(
            select(JobRun).where(JobRun.name == "failure").order_by(JobRun.started_at)
        ).all()
        assert [r.attempt for r in rows] == [1, 2, 3]
        assert rows[-1].status == "dead_letter"
        assert all(r.detail == {"error_type": "ValueError"} for r in rows)


def test_database_lease_prevents_duplicate_workers_with_separate_state_dirs(pg, tmp_path):
    factory = sessionmaker(pg)
    entered, release = Event(), Event()

    def work():
        entered.set()
        assert release.wait(10)
        return {"ok": True}

    with ThreadPoolExecutor(max_workers=2) as pool:
        future = pool.submit(run_job, "first", work, factory, tmp_path / "host1")
        try:
            assert entered.wait(10)
            with pytest.raises(EquityError, match="database lease"):
                run_job("second", lambda: {"unexpected": True}, factory, tmp_path / "host2")
        finally:
            release.set()
        assert future.result() == {"ok": True}
