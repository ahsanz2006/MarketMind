"""SYNTHETIC fiscal/macro/risk/narrative contracts, not financial-performance claims."""

from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace

import numpy as np
import polars as pl
import pytest

from equity.data.macro import macro_timeline
from equity.data.statements import normalize_statements
from equity.data.valuation import valuation_percentile, valuation_rows
from equity.ml.narrative import classify_document, reviewed_accuracy
from equity.services.shadow import outcome_from_bars, predict_optional, schedule


def test_missing_exact_year_cpi_is_not_filled_from_neighbor_or_future_revision():
    f = pl.DataFrame(
        {
            "series": ["CPIAUCSL"] * 4,
            "period": [date(2025, 10, 1), date(2025, 9, 1), date(2026, 10, 1), date(2025, 10, 1)],
            "value": [None, 100.0, 110.0, 102.0],
            "available_at": [
                datetime(2025, 12, 19, tzinfo=UTC),
                datetime(2025, 10, 25, tzinfo=UTC),
                datetime(2026, 11, 11, tzinfo=UTC),
                datetime(2026, 12, 20, tzinfo=UTC),
            ],
        }
    )
    r = macro_timeline(f).sort("available_at")
    assert r["yoy"][2] is None
    assert r["yoy"][3] == pytest.approx(110 / 102 - 1)


def test_insurer_revenue_is_not_discarded_by_bank_policy():
    payload = {
        "cik": 1,
        "facts": {
            "us-gaap": {
                "Revenues": {
                    "units": {
                        "USD": [
                            {
                                "start": "2020-07-01",
                                "end": "2020-09-30",
                                "filed": "2020-11-01",
                                "val": 100,
                                "accn": "synthetic",
                                "form": "10-Q",
                                "fy": 2020,
                                "fp": "Q3",
                            }
                        ]
                    }
                }
            }
        },
    }
    result = normalize_statements(payload, "SYN", datetime(2021, 1, 1, tzinfo=UTC), [], bank=True)
    assert result.filter(pl.col("metric") == "revenue")["original_value"].to_list() == ["100"]
    from equity.data.fundamentals import normalize_facts

    assert (
        normalize_facts(payload, "SYN", datetime(2021, 1, 1, tzinfo=UTC), bank=True)
        .filter(pl.col("metric") == "revenue")
        .height
        == 1
    )


def test_provider_valuation_units_bank_suppression_and_no_forward_guess():
    result = valuation_rows(
        "SYN",
        {
            "metric": {
                "peTTM": 20,
                "pb": 2,
                "pfcfShareTTM": 10,
                "evEbitdaTTM": 15,
                "enterpriseValue": 500,
                "forwardPE": 8,
                "currentDividendYieldTTM": 2.5,
            }
        },
        datetime.now(UTC),
        "a" * 64,
        bank=True,
    )
    by = {r["metric"]: r for r in result}
    assert by["pe_ttm"]["value"] == "20"
    assert by["dividend_yield_ttm"]["unit"] == "percent"
    assert by["free_cash_flow_yield_ttm"]["value"] is None
    assert by["ev_ebitda_ttm"]["status"] == "unavailable"
    assert by["enterprise_value"]["value"] is None and by["forward_pe"]["value"] is None
    assert all(r["historical_point_in_time"] is False for r in result)
    assert valuation_percentile([], Decimal("20"), datetime.now(UTC), "SYN") is None


def test_prospective_schedule_requires_future_entry_and_exact_horizon():
    cutoff = datetime(2026, 12, 4, 21, 30, tzinfo=UTC)
    entry, exit_day = schedule(cutoff, datetime(2026, 12, 6, tzinfo=UTC), 7)
    assert entry == date(2026, 12, 7) and exit_day > entry
    with pytest.raises(ValueError, match="Missed"):
        schedule(cutoff, datetime(2026, 12, 7, 16, tzinfo=UTC), 7)


def test_realized_risk_outcomes_require_complete_aligned_bars():
    days = [date(2026, 12, 7), date(2026, 12, 8), date(2026, 12, 9)]
    rows = [
        dict(symbol=s, session=d, open=p, close=p, adj_close=p, low=p * 0.99)
        for s, prices in [("SYN", [100.0, 110.0, 99.0]), ("SPY", [100.0, 100.0, 100.0])]
        for d, p in zip(days, prices, strict=True)
    ]
    bars = pl.DataFrame(rows)
    prediction = SimpleNamespace(symbol="SYN", entry_session=days[0], exit_session=days[-1])
    r = outcome_from_bars(bars, prediction)
    assert r["future_return"] == pytest.approx(-0.01)
    assert r["forward_drawdown"] == pytest.approx(-0.1)
    assert r["realized_volatility"] == pytest.approx(
        np.std(np.log([1.1, 0.9]), ddof=1) * np.sqrt(252)
    )
    assert (
        outcome_from_bars(
            bars.filter(~((pl.col("symbol") == "SYN") & (pl.col("session") == days[1]))), prediction
        )
        is None
    )


def test_optional_missing_candidate_does_not_change_required_data_or_approval():
    class Regressor:
        def predict(self, x):
            assert np.isnan(x[0, 1])
            return np.array([0.01])

    artifact = {
        "features": ["technical", "optional"],
        "required_features": ["technical"],
        "regressors": {"future_return": Regressor()},
        "radii": {"future_return": 0.1},
        "classifiers": {},
        "calibrators": {},
    }
    r = predict_optional(artifact, {"technical": 1.0, "optional": None})
    assert r["status"] == "available" and r["action"] == "WAIT" and r["approved"] is False
    assert r["input_coverage"] == "partial_optional"
    assert (
        predict_optional(artifact, {"technical": None, "optional": 1.0})["status"] == "unavailable"
    )


def test_narrative_semantics_do_not_make_unreviewed_truth_or_completed_acquisition():
    rows = classify_document(
        "Synthetic Corp entered an agreement to acquire a firm. The board appointed a chief executive officer. It suspended its financial outlook.",
        "SYN",
        "https://www.sec.gov/example",
        "a" * 64,
    )
    by = {r["event_type"]: r for r in rows}
    assert by["acquisition"]["stage"] == "proposed"
    completed = classify_document(
        "Synthetic Corp completed its acquisition of a firm.",
        "SYN",
        "https://www.sec.gov/example",
        "c" * 64,
    )
    assert completed[0]["stage"] == "completed"
    assert "executive_appointment" in by and "guidance_withdrawal" in by
    assert all(r["narrative_human_reviewed"] is False and r["severity"] is None for r in rows)
    assert (
        reviewed_accuracy([{"predicted_labels": ["acquisition"], "human_reviewed": False}])[
            "accuracy"
        ]
        is None
    )
    assert not classify_document(
        "The officers appoint an attorney in fact to sign documents.",
        "SYN",
        "https://www.sec.gov/example",
        "b" * 64,
    )


def test_cached_sec_policy_and_restatements_survive_refresh_without_reports(tmp_path, monkeypatch):
    from equity.core.config import Settings
    from equity.data.storage import SnapshotStore, atomic_json
    from equity.jobs import financial_inputs

    monkeypatch.setattr(financial_inputs, "SYMBOLS", ("SYN",))
    settings = Settings(_env_file=None, data_dir=tmp_path, state_dir=tmp_path / "state")
    store = SnapshotStore(tmp_path / "curated")
    fact = {
        "start": "2020-07-01",
        "end": "2020-09-30",
        "filed": "2020-11-01",
        "val": 100,
        "accn": "synthetic-original",
        "form": "10-Q",
        "fy": 2020,
        "fp": "Q3",
    }
    payload = {"cik": 1, "facts": {"us-gaap": {"Revenues": {"units": {"USD": [fact]}}}}}
    observed = datetime(2021, 1, 1, tzinfo=UTC)
    old = normalize_statements(payload, "SYN", observed, [], bank=True)
    with store.writer("statements", {"synthetic": True}) as stage:
        old.write_parquet(stage / "SYN.parquet")
    with store.writer("filings", {"synthetic": True}) as stage:
        pl.DataFrame(
            schema={
                "accession": pl.String,
                "accepted_at": pl.Datetime("us", "UTC"),
                "report_date": pl.Date,
                "primary_document": pl.String,
            }
        ).write_parquet(stage / "SYN.parquet")
    raw = tmp_path / "raw/api/sec"
    atomic_json(
        raw / "submissions.json", {"observed_at": observed, "payload": {"cik": 1, "sic": "6324"}}
    )
    atomic_json(raw / "facts-original.json", {"observed_at": observed, "payload": payload})
    assert financial_inputs.issuer_policy(settings)["SYN"]["bank_policy"] is True
    financial_inputs.normalize_cached_financials(settings)
    revised = {**fact, "val": 110, "accn": "synthetic-restatement", "filed": "2022-01-03"}
    payload["facts"]["us-gaap"]["Revenues"]["units"]["USD"] = [revised]
    atomic_json(
        raw / "facts-revised.json",
        {"observed_at": datetime(2022, 1, 4, tzinfo=UTC), "payload": payload},
    )
    financial_inputs.normalize_cached_financials(settings)
    result = pl.read_parquet(store.current("statements_v3") / "SYN.parquet")
    assert set(result["original_value"]) == {"100", "110"}
    assert result.filter(pl.col("original_value") == "100")["observed_at"].item() == observed
    assert pl.read_parquet(store.current("statements") / "SYN.parquet").equals(old)
