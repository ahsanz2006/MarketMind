"""Synthetic accounting and temporal regressions found in the completion audit."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from equity.core.config import Settings
from equity.data.fundamentals import known_facts, normalize_facts
from equity.domain.ledger import Transaction, replay
from equity.services.db import ValuationSnapshot
from equity.services.history import ledger_digest, performance


def test_latest_revision_precedes_tag_preference():
    base = {
        "start": "2020-01-01",
        "end": "2020-03-31",
        "form": "10-Q",
        "accn": "first",
        "filed": "2020-05-01",
        "val": 10,
    }
    payload = {
        "facts": {
            "us-gaap": {
                "NetIncomeLoss": {"units": {"USD": [base]}},
                "ProfitLoss": {
                    "units": {
                        "USD": [{**base, "accn": "revised", "filed": "2020-08-01", "val": 20}]
                    }
                },
            }
        }
    }
    facts = normalize_facts(payload, "SYN", datetime.now(UTC))
    assert known_facts(facts, datetime(2020, 9, 1, tzinfo=UTC))["value"][0] == 20
    assert (
        known_facts(facts, datetime(2020, 9, 1, tzinfo=UTC), first_reported=True)["value"][0] == 10
    )


def test_thread_budget_and_utc_normalization():
    with pytest.raises(ValueError):
        Settings(threads=3)
    with pytest.raises(ValueError):
        Settings(duckdb_memory="3GB")
    tx = Transaction(kind="DEPOSIT", amount="100", occurred_at="2020-01-01T05:00:00+05:00")
    assert tx.occurred_at == datetime(2020, 1, 1, tzinfo=UTC)
    assert tx.model_dump(mode="json")["occurred_at"].endswith("Z")


def snapshot(at, txs, nav):
    value = replay(txs, {})
    # Explicitly synthetic NAV scenarios, not real marks.
    value = value.model_copy(update={"nav": Decimal(nav)})
    return ValuationSnapshot(
        id=str(at),
        portfolio_id="synthetic",
        valued_at=at,
        mark_session=at.date(),
        bars_snapshot=None,
        ledger_sha256=ledger_digest(txs, at),
        valuation=value.model_dump(mode="json"),
        benchmark_adjusted_close=Decimal(100),
    )


def test_recorded_performance_removes_contributions_and_invalidates():
    start = datetime(2020, 1, 1, tzinfo=UTC)
    txs = [Transaction(kind="DEPOSIT", amount="100", occurred_at=start)]
    first = snapshot(start, txs, "100")
    txs.append(Transaction(kind="DEPOSIT", amount="100", occurred_at=start + timedelta(days=183)))
    last = snapshot(start + timedelta(days=366), txs, "200")
    result = performance([first, last], txs, [])
    assert result["linked_modified_dietz_return"] == 0
    assert result["time_weighted_return"] is None
    assert result["money_weighted_return_annualized"] == pytest.approx(0, abs=1e-8)
    assert performance([first, last], txs, [first.id])["available"] is False
    last.valuation = {**last.valuation, "nav": "210"}
    assert performance([first, last], txs, [])["linked_modified_dietz_return"] == pytest.approx(
        10 / 150
    )


def test_same_day_xirr_is_unknown_and_missing_history_is_unknown():
    start = datetime(2020, 1, 1, tzinfo=UTC)
    txs = [Transaction(kind="DEPOSIT", amount="100", occurred_at=start)]
    rows = [snapshot(start, txs, "100"), snapshot(start + timedelta(hours=1), txs, "100")]
    result = performance(rows, txs, [])
    assert result["time_weighted_return"] == 0
    assert result["money_weighted_return_annualized"] is None
    assert performance([], [], [])["available"] is False


def test_benchmark_gaps_invalidate_features_and_labels(synthetic_bars):
    import polars as pl

    from equity.ml.features import build_panel

    days = synthetic_bars.filter(pl.col("symbol") == "SPY")["session"]
    bars = synthetic_bars.filter(~((pl.col("symbol") == "SPY") & (pl.col("session") == days[100])))
    panel = build_panel(bars, horizon=3)
    assert panel.filter(pl.col("session") == days[98])["target"].null_count() == 2
    assert panel.filter(pl.col("session") == days[101])["market_ret_21"].null_count() == 2


def test_earnings_release_order_cannot_leak():
    import polars as pl

    from equity.ml.earnings import quarterly_targets

    q = pl.DataFrame(
        {
            "symbol": ["SYN", "SYN"],
            "fiscal_index": [1, 2],
            "first_release_at": [
                datetime(2020, 6, 1, tzinfo=UTC),
                datetime(2020, 5, 1, tzinfo=UTC),
            ],
            "eps_first_reported": [1.0, 2.0],
        }
    )
    with pytest.raises(ValueError, match="increase"):
        quarterly_targets(q)


def test_sec_refresh_retains_prior_issuers_and_fact_vintages(tmp_path, monkeypatch):
    import polars as pl

    from equity.data.storage import SnapshotStore
    from equity.jobs import pipelines

    settings = Settings(data_dir=tmp_path / "Data", state_dir=tmp_path / "state")
    fact = {
        "start": "2020-01-01",
        "end": "2020-03-31",
        "form": "10-Q",
        "accn": "first",
        "filed": "2020-05-01",
        "val": 10,
    }

    class SyntheticAdapter:
        revision = False

        def __init__(self, settings):
            pass

        def ticker_map(self):
            return {"SYN": 1, "TST": 2}

        def sec(self, cik, submissions=False):
            if submissions:
                return {"filings": {"recent": {}}}
            value = (
                {**fact, "accn": "later", "filed": "2020-08-01", "val": 20}
                if self.revision
                else fact
            )
            return {"facts": {"us-gaap": {"NetIncomeLoss": {"units": {"USD": [value]}}}}}

    monkeypatch.setattr(pipelines, "Adapters", SyntheticAdapter)
    pipelines.ingest_sec(settings, ["SYN", "TST"])
    SyntheticAdapter.revision = True
    pipelines.ingest_sec(settings, ["SYN"])
    source = SnapshotStore(settings.data_dir / "curated").current("fundamentals", verify=True)
    assert pl.read_parquet(source / "SYN.parquet").height == 2
    assert pl.read_parquet(source / "TST.parquet")["value"][0] == 10
