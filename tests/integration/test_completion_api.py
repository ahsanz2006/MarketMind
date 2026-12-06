"""Synthetic contracts for the completion audit. Uses only the disposable test schema."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import sessionmaker

from equity.api.app import create_app
from equity.core.config import Settings
from equity.domain.ledger import Transaction
from equity.services.db import Watchlist
from equity.services.portfolio import append_transaction, create_portfolio

pytestmark = pytest.mark.postgres
TOKEN = "synthetic-local-token-for-contract-testing-only"
HEADERS = {"Authorization": "Bearer " + TOKEN}


def config(pg, tmp_path, owner="one"):
    return Settings(
        database_url=pg.url.render_as_string(hide_password=False),
        api_token=TOKEN,
        owner_id=owner,
        data_dir=tmp_path / "Data",
        state_dir=tmp_path / "state",
    )


def test_watchlists_crud_and_owner_isolation(pg, tmp_path):
    with TestClient(create_app(config(pg, tmp_path))) as client:
        assert client.get("/v1/watchlists").status_code == 401
        row = client.post(
            "/v1/watchlists",
            json={"name": "Synthetic", "symbols": ["AAPL", "AAPL", "MSFT"]},
            headers=HEADERS,
        )
        assert row.status_code == 201 and row.json()["symbols"] == ["AAPL", "MSFT"]
        wid = row.json()["id"]
        assert (
            client.put(
                f"/v1/watchlists/{wid}", json={"name": "Changed", "symbols": []}, headers=HEADERS
            ).status_code
            == 200
        )
        assert client.get("/v1/watchlists", headers=HEADERS).json()[0]["name"] == "Changed"
        assert (
            client.post(
                "/v1/watchlists", json={"name": "Bad", "symbols": ["/etc"]}, headers=HEADERS
            ).status_code
            == 422
        )
    with TestClient(create_app(config(pg, tmp_path, "two"))) as client:
        assert client.get("/v1/watchlists", headers=HEADERS).json() == []
        assert client.delete(f"/v1/watchlists/{wid}", headers=HEADERS).status_code == 404
        assert (
            client.put(
                f"/v1/watchlists/{wid}", json={"name": "Bad", "symbols": []}, headers=HEADERS
            ).status_code
            == 404
        )
    with TestClient(create_app(config(pg, tmp_path))) as client:
        assert client.delete(f"/v1/watchlists/{wid}", headers=HEADERS).status_code == 204
    with sessionmaker(pg)() as session:
        assert session.scalar(select(Watchlist)) is None


def test_recorded_cash_history_backdates_and_sequences(pg, tmp_path):
    with TestClient(create_app(config(pg, tmp_path))) as client:
        pid = client.post("/v1/portfolios", json={"name": "Synthetic"}, headers=HEADERS).json()[
            "id"
        ]
        route = f"/v1/portfolios/{pid}"
        payload = {
            "id": str(uuid4()),
            "kind": "DEPOSIT",
            "amount": "100",
            "occurred_at": "2020-01-01T05:00:00+05:00",
        }
        assert (
            client.post(route + "/transactions", json=payload, headers=HEADERS).status_code == 201
        )
        tx = client.get(route + "/transactions", headers=HEADERS).json()[0]
        assert tx["sequence"] == 1 and tx["occurred_at"].endswith("Z")
        assert client.get(route + "/performance", headers=HEADERS).json()["available"] is False
        saved = client.post(route + "/valuations", headers=HEADERS)
        assert saved.status_code == 201, saved.text
        sid = saved.json()["id"]
        assert saved.json()["valuation"]["nav"] == "100.00000000"
        assert client.post(route + "/valuations", headers=HEADERS).status_code == 201
        stats = client.get(route + "/performance", headers=HEADERS).json()
        assert stats["available"] and stats["time_weighted_return"] == 0
        assert stats["money_weighted_return_annualized"] is None
        assert (
            client.post(
                route + "/transactions",
                json={**payload, "id": str(uuid4()), "amount": "10"},
                headers=HEADERS,
            ).status_code
            == 201
        )
        stats = client.get(route + "/performance", headers=HEADERS).json()
        assert not stats["available"] and sid in stats["invalidated_snapshot_ids"]
        with pytest.raises(DBAPIError), pg.begin() as conn:
            conn.execute(text("DELETE FROM valuation_snapshots WHERE id=:id"), {"id": sid})
    with TestClient(create_app(config(pg, tmp_path, "two"))) as client:
        for suffix in ("/valuations", "/performance", "/transactions"):
            assert client.get(route + suffix, headers=HEADERS).status_code == 404


def test_missing_marks_prevent_recording_and_openapi_errors(pg, tmp_path):
    with sessionmaker(pg).begin() as session:
        pid = create_portfolio(session, "one", "Synthetic").id
        for data in (
            {"kind": "DEPOSIT", "amount": "100"},
            {"kind": "BUY", "symbol": "SYN", "quantity": "1", "price": "10"},
        ):
            append_transaction(
                session,
                pid,
                "one",
                Transaction(occurred_at=datetime(2020, 1, 1, tzinfo=UTC), **data),
            )
    with TestClient(create_app(config(pg, tmp_path))) as client:
        assert client.post(f"/v1/portfolios/{pid}/valuations", headers=HEADERS).status_code == 503
        schema = client.get("/openapi.json").json()
        errors = schema["paths"]["/v1/watchlists"]["post"]["responses"]
        assert errors["422"]["content"]["application/json"]["schema"]["$ref"].endswith("ErrorOut")
        bar = schema["components"]["schemas"]["PriceBar"]["properties"]["close"]
        assert bar["type"] == "string"


def test_readiness_rejects_reachable_unmigrated_database(pg, tmp_path):
    from sqlalchemy.engine import make_url

    empty = "equity_empty_" + uuid4().hex
    with pg.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA "{empty}"'))
    settings = config(pg, tmp_path)
    url = make_url(settings.database_url.get_secret_value()).update_query_dict(
        {"options": f"-csearch_path={empty}"}
    )
    settings = settings.model_copy(
        update={
            "database_url": type(settings.database_url)(url.render_as_string(hide_password=False))
        }
    )
    try:
        with TestClient(create_app(settings)) as client:
            response = client.get("/ready", headers=HEADERS)
            assert response.status_code == 503 and response.json()["database"] is False
    finally:
        with pg.begin() as conn:
            conn.execute(text(f'DROP SCHEMA "{empty}" CASCADE'))


def test_ingestion_to_model_risk_and_recorded_valuation(pg, tmp_path, synthetic_bars, monkeypatch):
    """Complete SYNTHETIC flow; it does not validate live feeds or financial performance."""
    from datetime import date

    import polars as pl

    from equity.data.storage import SnapshotStore
    from equity.jobs import pipelines
    from equity.ml.registry import Registry
    from equity.ml.training import fit_market

    settings = config(pg, tmp_path)

    class SyntheticAdapter:
        def __init__(self, settings):
            pass

        def prices(self, symbol, start, end):
            return synthetic_bars.filter(pl.col("symbol") == symbol)

    monkeypatch.setattr(pipelines, "Adapters", SyntheticAdapter)
    for module in ("equity.jobs.pipelines", "equity.services.research", "equity.services.history"):
        monkeypatch.setattr(module + ".completed_session", lambda: date(2023, 12, 29))
    pipelines.refresh_prices(settings, ["SYN", "TST", "SPY"], date(2015, 1, 1))
    pipelines.build_features(settings, ["SYN", "TST", "SPY"], date(2015, 1, 1))
    store = SnapshotStore(settings.data_dir / "curated")
    panel = pl.read_parquet(store.current("features") / "panel.parquet")
    model_id, _, _ = fit_market(
        panel, date(2019, 1, 1), date(2021, 1, 1), Registry(settings.data_dir / "models")
    )
    pipelines.predict(settings, model_id)
    with TestClient(create_app(settings)) as client:
        signals = client.get("/v1/signals", headers=HEADERS)
        assert signals.status_code == 200 and all(
            row["action"] == "WAIT" for row in signals.json()["data"]
        )
        assert signals.json()["validation_status"] == "unapproved_research"
        tech = client.get("/v1/companies/SYN/technicals", headers=HEADERS)
        assert tech.status_code == 200 and "ret_21" in tech.json()["indicators"]
        scan = client.get("/v1/scanner?limit=1", headers=HEADERS)
        assert scan.status_code == 200 and len(scan.json()["data"]) == 1
        assert "not a market-wide" in scan.json()["coverage"]
        bars = client.get("/v1/companies/SYN", headers=HEADERS).json()["price_history"]
        assert isinstance(bars[0]["close"], str)
        pid = client.post("/v1/portfolios", json={"name": "Synthetic"}, headers=HEADERS).json()[
            "id"
        ]
        route = f"/v1/portfolios/{pid}"
        for data in (
            {"kind": "DEPOSIT", "amount": "1000"},
            {"kind": "BUY", "symbol": "SYN", "quantity": "1", "price": "100"},
        ):
            assert (
                client.post(
                    route + "/transactions",
                    json={**data, "occurred_at": "2020-01-01T00:00:00Z"},
                    headers=HEADERS,
                ).status_code
                == 201
            )
        assert client.get(route, headers=HEADERS).json()["valuation"]["nav"] is not None
        assert client.get(route + "/risk", headers=HEADERS).json()["available"]
        assert client.post(route + "/valuations", headers=HEADERS).status_code == 201
        assert len(client.get(route + "/valuations", headers=HEADERS).json()["data"]) == 1
