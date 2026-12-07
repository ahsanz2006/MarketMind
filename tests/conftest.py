"""All generated prices, headlines and statements in tests are SYNTHETIC contract fixtures."""

import os
import subprocess
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import numpy as np
import polars as pl
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url

from equity.core.clock import sessions

os.environ.setdefault("POLARS_MAX_THREADS", "2")
os.environ.setdefault("OMP_NUM_THREADS", "2")


@pytest.fixture
def synthetic_bars() -> pl.DataFrame:
    from datetime import date

    days = sessions(date(2015, 1, 1), date(2023, 12, 29))
    rng = np.random.default_rng(123)
    records = []
    for symbol in ("SYN", "TST", "SPY"):
        prices = 100 * np.exp(np.cumsum(rng.normal(0.0002, 0.014, len(days))))
        for day, price in zip(days, prices, strict=True):
            records.append(
                {
                    "symbol": symbol,
                    "session": day,
                    "open": price * 0.999,
                    "high": price * 1.01,
                    "low": price * 0.985,
                    "close": price,
                    "adj_close": price,
                    "volume": 1000.0,
                    "observed_at": datetime(2026, 1, 1, tzinfo=UTC),
                }
            )
    return pl.DataFrame(records)


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[str]:
    base = os.environ.get("TEST_DATABASE_URL")
    if not base:
        pytest.skip("TEST_DATABASE_URL not set; PostgreSQL integration not executed")
    schema = "equity_test_" + uuid4().hex
    engine = create_engine(base, isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        conn.execute(text(f'CREATE SCHEMA "{schema}"'))
    url = str(
        make_url(base)
        .update_query_dict({"options": f"-csearch_path={schema}"})
        .render_as_string(hide_password=False)
    )
    env = {**os.environ, "EQUITY_DATABASE_URL": url}
    try:
        subprocess.run(
            [str(Path(".venv/bin/alembic").resolve()), "upgrade", "head"],
            env=env,
            check=True,
            capture_output=True,
        )
        yield url
    finally:
        with engine.connect() as conn:
            conn.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        engine.dispose()


@pytest.fixture
def pg(postgres_url: str) -> Iterator[Engine]:
    engine = create_engine(postgres_url, hide_parameters=True)
    with engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE shadow_settlements, shadow_predictions, portfolio_signal_states, refresh_credentials, login_sessions, accounts, rate_buckets, valuation_snapshots, watchlists, ledger, alerts, job_runs, portfolios"
            )
        )
    yield engine
    engine.dispose()
