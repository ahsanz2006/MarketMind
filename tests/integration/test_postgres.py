from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal as D
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import sessionmaker

from equity.api.app import create_app
from equity.core.config import Settings
from equity.core.errors import EquityError
from equity.domain.ledger import Transaction, replay
from equity.jobs.runner import run_job
from equity.services.alerts import record_alert
from equity.services.db import JobRun
from equity.services.portfolio import append_transaction, create_portfolio, transactions

pytestmark = pytest.mark.postgres
TOKEN = "synthetic-test-token-with-at-least-thirty-two-characters"


def tx(kind, **kwargs):
    return Transaction(kind=kind, occurred_at=datetime(2020, 1, 1, tzinfo=UTC), **kwargs)


def test_idempotency_rollback_ownership_and_append_only(pg):
    factory = sessionmaker(pg)
    deposit = tx("DEPOSIT", amount="100")
    with factory.begin() as session:
        portfolio = create_portfolio(session, "owner", "Synthetic")
        pid = portfolio.id
        row, duplicate = append_transaction(session, pid, "owner", deposit)
        assert not duplicate and row.sequence == 1
    with factory.begin() as session:
        _, duplicate = append_transaction(session, pid, "owner", deposit)
        assert duplicate
    with pytest.raises(EquityError), factory.begin() as session:
        append_transaction(session, pid, "other", tx("WITHDRAW", amount="1"))
    with pytest.raises(EquityError), factory.begin() as session:
        append_transaction(session, pid, "owner", tx("WITHDRAW", amount="101"))
    with factory() as session:
        assert len(transactions(session, pid)) == 1
    with pytest.raises(DBAPIError), pg.begin() as conn:
        conn.execute(text("DELETE FROM ledger WHERE id=:id"), {"id": str(deposit.id)})


def test_concurrent_overspend_serialized(pg):
    factory = sessionmaker(pg)
    with factory.begin() as session:
        pid = create_portfolio(session, "owner", "Synthetic").id
        append_transaction(session, pid, "owner", tx("DEPOSIT", amount="100"))

    def buy(_):
        try:
            with factory.begin() as session:
                append_transaction(
                    session, pid, "owner", tx("BUY", symbol="SYN", quantity="1", price="80")
                )
            return True
        except EquityError:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(buy, range(2))) == 1
    with factory() as session:
        assert replay(transactions(session, pid), {}).cash == D(20)


def test_concurrent_uuid_collision_across_portfolios_is_conflict(pg):
    factory = sessionmaker(pg)
    event = tx("DEPOSIT", amount="100")
    with factory.begin() as session:
        pids = [create_portfolio(session, "owner", "Synthetic").id for _ in range(2)]

    def append(pid):
        try:
            with factory.begin() as session:
                append_transaction(session, pid, "owner", event)
            return 201
        except EquityError as exc:
            return exc.status

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(append, pids)) == [201, 409]


def test_api_contracts(pg, tmp_path):
    settings = Settings(
        database_url=pg.url.render_as_string(hide_password=False),
        api_token=TOKEN,
        data_dir=tmp_path / "Data",
        state_dir=tmp_path / "state",
    )
    headers = {"Authorization": "Bearer " + TOKEN}
    with TestClient(create_app(settings)) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/v1/portfolios").status_code == 401
        created = client.post("/v1/portfolios", json={"name": "Synthetic"}, headers=headers)
        assert created.status_code == 201, created.text
        pid = created.json()["id"]
        payload = {
            "id": str(uuid4()),
            "kind": "DEPOSIT",
            "amount": "500.00",
            "occurred_at": "2020-01-01T00:00:00Z",
        }
        route = f"/v1/portfolios/{pid}/transactions"
        assert client.post(route, json=payload, headers=headers).status_code == 201
        assert client.post(route, json=payload, headers=headers).json()["duplicate"]
        assert (
            client.post(route, json={**payload, "amount": "999"}, headers=headers).status_code
            == 409
        )
        assert client.post(route, json={"kind": "BUY"}, headers=headers).status_code == 422
        value = client.get(f"/v1/portfolios/{pid}", headers=headers).json()
        assert value["valuation"]["nav"] == "500.00000000"
        assert client.get("/v1/signals", headers=headers).status_code == 503
        assert client.get("/ready", headers=headers).status_code == 503
        assert (
            client.post("/v1/portfolios", content=b"x" * 70000, headers=headers).status_code == 413
        )
        assert client.get("/v1/news?limit=100000", headers=headers).status_code == 422
        assert client.get(f"/v1/portfolios/{uuid4()}", headers=headers).status_code == 404


def test_alert_dedupe_and_job_failure_history(pg, tmp_path):
    factory = sessionmaker(pg)
    with factory.begin() as session:
        first = record_alert(
            session, "owner", "synthetic:2020-01-01", "SYN", "warning", {"source": "synthetic"}
        )
        second = record_alert(
            session, "owner", "synthetic:2020-01-01", "SYN", "warning", {"source": "synthetic"}
        )
        assert first.id == second.id
    assert run_job("synthetic", lambda: {"rows": 1}, factory, tmp_path) == {"rows": 1}

    def fail():
        raise RuntimeError("synthetic failure")

    with pytest.raises(RuntimeError):
        run_job("synthetic", fail, factory, tmp_path)
    with factory() as session:
        rows = session.scalars(select(JobRun).order_by(JobRun.started_at)).all()
        assert [r.status for r in rows] == ["succeeded", "failed"]
        assert rows[1].detail == {"error_type": "RuntimeError"}


def test_schedule_leases_and_interval(pg, tmp_path):
    from equity.jobs.scheduler import schedule_tick

    factory = sessionmaker(pg)
    settings = Settings(state_dir=tmp_path, data_dir=tmp_path / "Data")
    calls = []

    def task():
        calls.append(1)
        return {"rows": 1}

    now = datetime(2020, 1, 1, tzinfo=UTC)
    assert (
        schedule_tick(settings, factory, {"synthetic": (60, task)}, now)["synthetic"]["status"]
        == "succeeded"
    )
    assert schedule_tick(settings, factory, {"synthetic": (60, task)}, now) == {}
    assert len(calls) == 1


def test_backdated_transaction_replays_before_commit(pg):
    factory = sessionmaker(pg)
    with factory.begin() as session:
        pid = create_portfolio(session, "owner", "Synthetic").id
        append_transaction(
            session,
            pid,
            "owner",
            Transaction(kind="DEPOSIT", amount="100", occurred_at=datetime(2020, 2, 1, tzinfo=UTC)),
        )
    with pytest.raises(EquityError), factory.begin() as session:
        append_transaction(
            session,
            pid,
            "owner",
            Transaction(
                kind="BUY",
                symbol="SYN",
                quantity="1",
                price="50",
                occurred_at=datetime(2020, 1, 1, tzinfo=UTC),
            ),
        )
    with factory() as session:
        assert len(transactions(session, pid)) == 1


def test_risk_limits_are_owned_and_persisted(pg, tmp_path):
    settings = Settings(
        database_url=pg.url.render_as_string(hide_password=False),
        api_token=TOKEN,
        data_dir=tmp_path / "Data",
        state_dir=tmp_path / "state",
    )
    headers = {"Authorization": "Bearer " + TOKEN}
    with TestClient(create_app(settings)) as client:
        pid = client.post("/v1/portfolios", json={"name": "Synthetic"}, headers=headers).json()[
            "id"
        ]
        response = client.put(
            f"/v1/portfolios/{pid}/risk-limits", json={"max_position_weight": 0.6}, headers=headers
        )
        assert response.status_code == 200 and response.json()["max_position_weight"] == 0.6
        assert (
            client.put(
                f"/v1/portfolios/{uuid4()}/risk-limits", json={}, headers=headers
            ).status_code
            == 404
        )


def test_migration_roundtrip_isolated_schema(pg, postgres_url):
    import os
    import subprocess
    from pathlib import Path

    # postgres_url is a fixture-created UUID schema, never a user's application schema.
    env = {**os.environ, "EQUITY_DATABASE_URL": postgres_url}
    command = str(Path(".venv/bin/alembic").resolve())
    for target in ("base", "head"):
        direction = "downgrade" if target != "head" else "upgrade"
        subprocess.run([command, direction, target], env=env, check=True, capture_output=True)
    with pg.connect() as conn:
        assert (
            conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
            == "0004_watchlists_valuations"
        )


def test_migrations_have_no_public_schema_fallback(pg):
    with pg.connect() as conn:
        schema = conn.execute(text("SELECT current_schema()")).scalar()
        assert schema.startswith("equity_test_")
        assert conn.execute(text("SHOW search_path")).scalar() == schema
        version_schema = conn.execute(
            text(
                "SELECT n.nspname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE c.oid='alembic_version'::regclass"
            )
        ).scalar()
        assert version_schema == schema
