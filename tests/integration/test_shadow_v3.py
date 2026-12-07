"""SYNTHETIC immutable records, notification ownership and API pagination checks."""

from datetime import UTC, date, datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

import polars as pl
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import sessionmaker

from equity.api.app import create_app
from equity.core.config import Settings
from equity.services.db import Alert, ShadowPrediction, ShadowSettlement
from equity.services.portfolio import create_portfolio
from equity.services.shadow import record_batch, rolling_metrics
from equity.services.signal_transitions import signal_transitions

pytestmark = pytest.mark.postgres
TOKEN = "synthetic-v3-owner-token-with-over-thirty-two-characters"


def test_failed_shadow_is_immutable_idempotent_and_not_a_fake_forecast(pg, tmp_path):
    settings = Settings(_env_file=None, data_dir=tmp_path, state_dir=tmp_path / "state")
    selection = {
        "7": {"model_id": "a" * 32, "artifact_sha256": "0" * 64, "feature_snapshot": "b" * 32}
    }
    batch = str(uuid4())
    factory = sessionmaker(pg)
    with factory.begin() as session:
        result = record_batch(session, settings, selection, batch)
        assert result["failed"] == 20 and result["available"] == 0
    with factory.begin() as session:
        assert record_batch(session, settings, selection, batch)["duplicate"] is True
        assert rolling_metrics(session)["data"] == []
    with pytest.raises(DBAPIError), pg.begin() as connection:
        connection.execute(text("UPDATE shadow_predictions SET status='available'"))


def test_notifications_are_private_state_changes_and_require_approval_for_actions(pg):
    factory = sessionmaker(pg)
    with factory.begin() as session:
        pid = create_portfolio(session, "owner", "SYNTHETIC").id
        assert signal_transitions(session, pid, "other", ["SYN"], [], "v1") == 0
        assert (
            signal_transitions(
                session,
                pid,
                "owner",
                ["SYN"],
                [{"symbol": "SYN", "action": "HOLD", "approved": True}],
                "v1",
            )
            == 0
        )
        assert (
            signal_transitions(
                session,
                pid,
                "owner",
                ["SYN"],
                [{"symbol": "SYN", "action": "SELL", "approved": False}],
                "v2",
            )
            == 1
        )
    with factory() as session:
        row = session.scalar(select(Alert))
        assert row.owner_id == "owner"
        assert row.evidence["current_action"] == "WAIT"
        assert row.evidence["notification_class"] == "rule_based_state_change"


def test_snapshot_filters_precision_and_shadow_unavailable_contract(pg, tmp_path):
    from equity.data.storage import SnapshotStore
    from equity.data.valuation import valuation_rows

    settings = Settings(
        _env_file=None,
        database_url=pg.url.render_as_string(hide_password=False),
        api_token=TOKEN,
        data_dir=tmp_path,
        state_dir=tmp_path / "state",
    )
    store = SnapshotStore(tmp_path / "curated")
    rows = valuation_rows(
        "SYN", {"metric": {"peTTM": 15, "pb": 3}}, datetime.now(ZoneInfo("Asia/Karachi")), "a" * 64
    )
    with store.writer("valuations", {"synthetic": True}) as stage:
        pl.DataFrame(rows).write_parquet(stage / "values.parquet")
    with TestClient(create_app(settings)) as client:
        headers = {"Authorization": "Bearer " + TOKEN}
        response = client.get(
            "/v1/valuations",
            params={"symbol": "SYN", "metric": "pe_ttm", "direction": "asc", "sort_by": "metric"},
            headers=headers,
        )
        assert response.status_code == 200, response.text
        assert response.json()["data"][0]["value"] == "15"
        assert response.json()["freshness"]["source_created_at"]
        assert (
            client.get(
                "/v1/valuations", params={"sort_by": "password_hash"}, headers=headers
            ).status_code
            == 422
        )
        assert (
            client.get("/v1/research/shadow/metrics", headers=headers).json()["matured_cohorts"]
            == 0
        )
        assert client.get("/v1/admin/research/shadow/record", headers=headers).status_code == 405


def test_matured_synthetic_outcomes_append_vintages_and_freeze_baselines(pg, tmp_path):
    from equity.data.storage import SnapshotStore
    from equity.services.shadow import settle

    settings = Settings(_env_file=None, data_dir=tmp_path, state_dir=tmp_path / "state")
    store = SnapshotStore(tmp_path / "curated")
    days = [date(2020, 1, 6), date(2020, 1, 7), date(2020, 1, 8)]
    bars = pl.DataFrame(
        [
            dict(
                symbol=s,
                session=d,
                open=p,
                high=p * 1.01,
                low=p * 0.99,
                close=p,
                adj_close=p,
                volume=1000.0,
                observed_at=datetime(2020, 1, 9, tzinfo=UTC),
            )
            for s, values in [("SYN", [100.0, 110.0, 99.0]), ("SPY", [100.0, 100.0, 100.0])]
            for d, p in zip(days, values, strict=True)
        ]
    )
    with store.writer("bars", {"synthetic": True}) as stage:
        bars.write_parquet(stage / "bars.parquet")
    record = {
        "model_id": "a" * 32,
        "approved": False,
        "action": "WAIT",
        "p_target": 0.5,
        "p_absolute_target": 0.5,
        "p_downside_target": 0.5,
        "expected_future_return": 0.0,
        "expected_excess_return": 0.0,
        "expected_realized_volatility": 0.1,
        "expected_forward_drawdown": -0.1,
        "baselines": {
            "future_return": 0.0,
            "excess_return": 0.0,
            "realized_volatility": 0.1,
            "forward_drawdown": -0.1,
            "p_target": 0.5,
            "p_absolute_target": 0.5,
            "p_downside_target": 0.5,
        },
    }
    factory = sessionmaker(pg)
    pid = str(uuid4())
    with factory.begin() as session:
        session.add(
            ShadowPrediction(
                id=pid,
                batch_id=str(uuid4()),
                symbol="SYN",
                horizon=2,
                generated_at=datetime(2020, 1, 3, 22, tzinfo=UTC),
                entry_session=days[0],
                exit_session=days[-1],
                status="available",
                record=record,
            )
        )
    with factory.begin() as session:
        assert settle(session, settings)["settled_new_vintages"] == 1
    with factory.begin() as session:
        assert settle(session, settings)["settled_new_vintages"] == 0
        assert rolling_metrics(session)["matured_cohorts"] == 1
    with store.writer("bars", {"synthetic": True, "revision": True}) as stage:
        bars.write_parquet(stage / "bars.parquet")
    with factory.begin() as session:
        assert settle(session, settings)["settled_new_vintages"] == 1
    with factory() as session:
        assert len(list(session.scalars(select(ShadowSettlement)))) == 2
        assert rolling_metrics(session)["matured_cohorts"] == 1
    with pytest.raises(DBAPIError), pg.begin() as connection:
        connection.execute(text("DELETE FROM shadow_settlements"))


def test_transaction_page_watermark_survives_backdated_insert(pg, tmp_path):
    settings = Settings(
        _env_file=None,
        database_url=pg.url.render_as_string(hide_password=False),
        api_token=TOKEN,
        data_dir=tmp_path,
        state_dir=tmp_path / "state",
    )
    headers = {"Authorization": "Bearer " + TOKEN}
    with TestClient(create_app(settings)) as client:
        pid = client.post(
            "/v1/portfolios", json={"name": "Synthetic watermark"}, headers=headers
        ).json()["id"]
        for day in [3, 4]:
            assert (
                client.post(
                    f"/v1/portfolios/{pid}/transactions",
                    json={
                        "kind": "DEPOSIT",
                        "amount": "100",
                        "occurred_at": f"2020-01-0{day}T00:00:00Z",
                    },
                    headers=headers,
                ).status_code
                == 201
            )
        first = client.get(
            f"/v1/portfolios/{pid}/transactions/page", params={"limit": 1}, headers=headers
        )
        assert first.status_code == 200, first.text
        watermark = first.json()["sequence_watermark"]
        assert watermark == 2 and first.json()["next_offset"] == 1
        client.post(
            f"/v1/portfolios/{pid}/transactions",
            json={"kind": "DEPOSIT", "amount": "50", "occurred_at": "2020-01-01T00:00:00Z"},
            headers=headers,
        )
        second = client.get(
            f"/v1/portfolios/{pid}/transactions/page",
            params={"offset": 1, "limit": 1, "sequence_watermark": watermark},
            headers=headers,
        )
        assert second.json()["data"][0]["sequence"] == 2
        assert second.json()["next_offset"] is None
        assert client.get("/v1/portfolios/page", headers=headers).json()["data"][0]["id"] == pid
        assert client.get("/v1/watchlists/page", headers=headers).status_code == 200
        assert (
            client.get(f"/v1/portfolios/{pid}/valuations/page", headers=headers).status_code == 200
        )


def test_worker_refresh_failure_is_recorded_and_published_without_stale_fallback(
    pg, tmp_path, monkeypatch
):
    from equity.data.storage import SnapshotStore, atomic_json
    from equity.jobs import shadow

    settings = Settings(_env_file=None, data_dir=tmp_path / "data", state_dir=tmp_path / "state")
    selection = {
        "7": {"model_id": "a" * 32, "artifact_sha256": "b" * 64, "feature_snapshot": "c" * 32}
    }
    atomic_json(settings.state_dir / "candidate-selection-v3.json", selection)

    def unavailable(*args):
        raise ValueError("Synthetic missing source")

    monkeypatch.setattr(shadow, "refresh_shadow_features", unavailable)
    monkeypatch.setattr(shadow, "settle", lambda *args: {"settled_new_vintages": 0})
    result = shadow.shadow_tick(settings, sessionmaker(pg))
    assert result["failed"] == 20 and result["available"] == 0
    rows = pl.read_parquet(
        SnapshotStore(settings.data_dir / "curated").current("research_forecasts")
        / "forecasts.parquet"
    )
    assert rows["reason"].unique().to_list() == ["feature_refresh_unavailable"]
    assert rows["expected_return"].null_count() == 20
    assert rows["generated_at"].dtype.time_zone == "UTC"
    assert shadow.shadow_tick(settings, sessionmaker(pg))["duplicate"] is True
