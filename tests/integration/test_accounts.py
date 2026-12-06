"""Synthetic disposable accounts; never use real credentials in tests."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from equity.api.app import create_app
from equity.core.config import Settings
from equity.core.errors import EquityError
from equity.services.auth import Credentials, create_account, login, refresh
from equity.services.db import Alert, LoginSession

pytestmark = pytest.mark.postgres
PASSWORD = "synthetic-long-test-password"


def test_accounts_isolation_rotation_replay_and_roles(pg, tmp_path):
    settings = Settings(
        _env_file=None,
        auth_mode="accounts",
        allow_registration=True,
        auth_requests_per_minute=100,
        database_url=pg.url.render_as_string(hide_password=False),
        data_dir=tmp_path / "data",
        state_dir=tmp_path / "state",
        api_token="x" * 40,
        cors_origins=["https://frontend.example"],
    )
    with TestClient(create_app(settings)) as client:

        def register(username):
            r = client.post("/v1/auth/register", json={"username": username, "password": PASSWORD})
            assert r.status_code == 201, r.text
            assert "password" not in r.text
            return r.json()

        alice, _bob = register("Alice"), register("bob")
        assert alice["username"] == "alice" and alice["role"] == "user"
        assert (
            client.post(
                "/v1/auth/register",
                json={"username": "root", "password": PASSWORD, "role": "admin"},
            ).status_code
            == 422
        )
        assert (
            client.get(
                "/v1/portfolios", headers={"Authorization": "Bearer " + "x" * 40}
            ).status_code
            == 401
        )
        assert (
            client.post(
                "/v1/auth/login", json={"username": "alice", "password": "wrong-password-value"}
            ).status_code
            == 401
        )

        def sign_in(username):
            r = client.post("/v1/auth/login", json={"username": username, "password": PASSWORD})
            assert r.status_code == 200, r.text
            assert r.headers["cache-control"] == "no-store"
            return r.json()

        a, b = sign_in("alice"), sign_in("bob")
        ah, bh = ({"Authorization": "Bearer " + t["access_token"]} for t in (a, b))
        assert client.get("/v1/auth/me", headers=ah).json()["id"] == alice["id"]
        pid = client.post("/v1/portfolios", json={"name": "Synthetic"}, headers=ah).json()["id"]
        wid = client.post(
            "/v1/watchlists", json={"name": "Synthetic", "symbols": ["AAPL"]}, headers=ah
        ).json()["id"]
        for suffix in (
            "",
            "/risk",
            "/transactions",
            "/valuations",
            "/performance",
            "/intelligence",
            "/industry-exposure",
        ):
            assert client.get(f"/v1/portfolios/{pid}{suffix}", headers=bh).status_code == 404
        assert (
            client.put(
                f"/v1/watchlists/{wid}", json={"name": "Intrusion", "symbols": []}, headers=bh
            ).status_code
            == 404
        )
        assert client.delete(f"/v1/watchlists/{wid}", headers=bh).status_code == 404
        assert client.get("/v1/portfolios", headers=bh).json() == []
        factory = sessionmaker(pg)
        aid = str(uuid4())
        with factory.begin() as session:
            session.add(
                Alert(
                    id=aid,
                    owner_id=alice["id"],
                    dedupe_key="synthetic",
                    severity="info",
                    evidence={},
                    created_at=datetime.now(UTC),
                )
            )
        assert client.get("/v1/alerts", headers=bh).json() == []
        assert client.post(f"/v1/alerts/{aid}/acknowledge", headers=bh).status_code == 404
        assert client.get("/v1/admin/jobs", headers=ah).status_code == 403
        rotated = client.post("/v1/auth/refresh", json={"refresh_token": a["refresh_token"]})
        assert rotated.status_code == 200, rotated.text
        fresh = {"Authorization": "Bearer " + rotated.json()["access_token"]}
        assert client.get("/v1/auth/me", headers=ah).status_code == 401
        assert client.get("/v1/auth/me", headers=fresh).status_code == 200
        assert (
            client.post("/v1/auth/refresh", json={"refresh_token": a["refresh_token"]}).status_code
            == 401
        )
        assert client.get("/v1/auth/me", headers=fresh).status_code == 401
        assert client.post("/v1/auth/logout", headers=bh).status_code == 204
        assert client.get("/v1/auth/me", headers=bh).status_code == 401
        assert (
            client.post("/v1/auth/refresh", json={"refresh_token": b["refresh_token"]}).status_code
            == 401
        )
        c = sign_in("alice")
        ch = {"Authorization": "Bearer " + c["access_token"]}
        assert client.post("/v1/auth/logout-all", headers=ch).status_code == 204
        assert client.get("/v1/auth/me", headers=ch).status_code == 401
        with factory() as session:
            create_account(
                session, Credentials(username="operator", password=SecretStr(PASSWORD)), admin=True
            )
        operator = sign_in("operator")
        assert (
            client.get(
                "/v1/admin/jobs", headers={"Authorization": "Bearer " + operator["access_token"]}
            ).status_code
            == 200
        )
        cors = client.options(
            "/v1/auth/login",
            headers={"Origin": "https://frontend.example", "Access-Control-Request-Method": "POST"},
        )
        assert cors.headers["access-control-allow-origin"] == "https://frontend.example"
        assert (
            "access-control-allow-origin"
            not in client.get("/health", headers={"Origin": "https://evil.example"}).headers
        )


def test_expiration_disabled_registration_and_persistent_limits(pg, tmp_path):
    settings = Settings(
        _env_file=None,
        auth_mode="accounts",
        auth_requests_per_minute=2,
        database_url=pg.url.render_as_string(hide_password=False),
        data_dir=tmp_path / "data",
    )
    factory = sessionmaker(pg)
    with factory() as session:
        account = create_account(
            session, Credentials(username="synthetic", password=SecretStr(PASSWORD))
        )
        tokens = login(
            session, Credentials(username="synthetic", password=SecretStr(PASSWORD)), settings
        )
        row = session.scalar(select(LoginSession).where(LoginSession.account_id == account.id))
        row.access_expires_at = datetime.now(UTC) - timedelta(seconds=1)
        session.commit()
    with TestClient(create_app(settings)) as client:
        assert (
            client.get(
                "/v1/auth/me", headers={"Authorization": "Bearer " + tokens.access_token}
            ).status_code
            == 401
        )
        assert (
            client.post(
                "/v1/auth/register", json={"username": "new-user", "password": PASSWORD}
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/v1/auth/login", json={"username": "synthetic", "password": PASSWORD}
            ).status_code
            == 200
        )
    # A fresh app/process shares the same PostgreSQL buckets.
    with TestClient(create_app(settings)) as client:
        assert (
            client.post(
                "/v1/auth/login", json={"username": "synthetic", "password": PASSWORD}
            ).status_code
            == 429
        )


def test_concurrent_refresh_has_single_winner_and_revokes_family(pg):
    settings = Settings(_env_file=None, auth_mode="accounts")
    factory = sessionmaker(pg, expire_on_commit=False)
    with factory() as session:
        create_account(session, Credentials(username="synthetic", password=SecretStr(PASSWORD)))
        token = login(
            session, Credentials(username="synthetic", password=SecretStr(PASSWORD)), settings
        )

    def rotate(_):
        with factory() as session:
            try:
                return refresh(session, token.refresh_token, settings)
            except EquityError:
                return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(rotate, range(2)))
    assert sum(r is not None for r in results) == 1
    with factory() as session:
        assert session.scalar(select(LoginSession)).revoked_at is not None
