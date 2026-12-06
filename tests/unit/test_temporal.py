from datetime import UTC, date, datetime

import polars as pl
import pytest
from polars.testing import assert_frame_equal

from equity.core.clock import completed_session
from equity.data.fundamentals import known_facts, normalize_facts, normalize_macro
from equity.ml.earnings import quarterly_targets
from equity.ml.features import FEATURES, build_panel, temporal_join, validate_features
from equity.ml.validation import chronological_split


def test_future_perturbation(synthetic_bars):
    cutoff = date(2020, 1, 2)
    before = build_panel(synthetic_bars)
    changed = synthetic_bars.with_columns(
        pl.when(pl.col("session") > cutoff)
        .then(pl.col("adj_close") * 2)
        .otherwise(pl.col("adj_close"))
        .alias("adj_close")
    )
    after = build_panel(changed)
    assert_frame_equal(
        before.filter(pl.col("session") <= cutoff).select("symbol", "session", *FEATURES),
        after.filter(pl.col("session") <= cutoff).select("symbol", "session", *FEATURES),
    )
    assert before.filter(pl.col("session") == date(2023, 12, 29))["target"].null_count() == 2


def test_next_open_label_and_missing_sessions(synthetic_bars):
    panel = build_panel(synthetic_bars, horizon=3)
    row = panel.filter(pl.col("symbol") == "SYN").row(80, named=True)
    bars = synthetic_bars.filter(pl.col("symbol") == "SYN").sort("session")
    expected = bars["open"][84] / bars["open"][81] - 1
    assert row["future_return"] == pytest.approx(expected)
    removed = bars["session"][81]
    incomplete = build_panel(
        synthetic_bars.filter(~((pl.col("symbol") == "SYN") & (pl.col("session") == removed))),
        horizon=3,
    )
    assert (
        incomplete.filter((pl.col("symbol") == "SYN") & (pl.col("session") == row["session"]))[
            "future_return"
        ][0]
        is None
    )


def test_purge_boundaries(synthetic_bars):
    panel = build_panel(synthetic_bars).drop_nulls(["label_end"])
    train, cal, test = chronological_split(panel, date(2019, 1, 1), date(2021, 1, 1))
    assert train["label_end"].max() < date(2019, 1, 1)
    assert cal["label_end"].max() < date(2021, 1, 1)
    assert test["session"].min() >= date(2021, 1, 1)
    assert not set(train["session"]) & set(cal["session"])


def test_exact_availability_is_excluded():
    instant = datetime(2020, 1, 2, tzinfo=UTC)
    left = pl.DataFrame({"symbol": ["SYN"], "cutoff_at": [instant]})
    right = pl.DataFrame({"symbol": ["SYN"], "available_at": [instant], "profit": [10.0]})
    assert temporal_join(left, right, ["profit"])["profit"][0] is None


def test_sec_restatement_and_duration():
    base = {
        "start": "2020-01-01",
        "end": "2020-03-31",
        "form": "10-Q",
        "accn": "first",
        "filed": "2020-05-01",
        "val": 10,
    }
    revised = {**base, "accn": "revised", "filed": "2020-08-01", "val": 99}
    annual = {**base, "start": "2019-01-01", "val": 500}
    data = {"facts": {"us-gaap": {"NetIncomeLoss": {"units": {"USD": [base, revised, annual]}}}}}
    facts = normalize_facts(data, "SYN", datetime.now(UTC))
    assert facts.height == 2
    assert known_facts(facts, datetime(2020, 5, 1, 23, tzinfo=UTC)).is_empty()
    assert known_facts(facts, datetime(2020, 6, 1, tzinfo=UTC))["value"][0] == 10
    assert known_facts(facts, datetime(2020, 9, 1, tzinfo=UTC))["value"][0] == 99


def test_macro_vintage_not_period_date():
    payload = {
        "observations": [
            {
                "date": "2020-01-01",
                "realtime_start": "2020-02-14",
                "realtime_end": "2020-02-14",
                "value": ".",
            }
        ]
    }
    frame = normalize_macro(payload, "SYN", datetime.now(UTC))
    assert frame["value"][0] is None
    assert frame["available_at"][0].date() == date(2020, 2, 15)


def test_quarter_gaps_do_not_create_targets():
    q = pl.DataFrame(
        {
            "symbol": ["SYN"] * 3,
            "fiscal_index": [1, 2, 4],
            "first_release_at": [datetime(2020, m, 1, tzinfo=UTC) for m in (1, 4, 10)],
            "eps_first_reported": [1.0, 2.0, 3.0],
        }
    )
    result = quarterly_targets(q)
    assert result["next_eps"].to_list() == [2.0, None, None]


def test_seasonal_quarter_lags_use_fiscal_keys_across_missing_periods():
    q = pl.DataFrame(
        {
            "symbol": ["SYN"] * 4,
            "fiscal_index": [1, 2, 4, 5],
            "first_release_at": [
                datetime(2020, 1, 1, tzinfo=UTC),
                datetime(2020, 4, 1, tzinfo=UTC),
                datetime(2020, 10, 1, tzinfo=UTC),
                datetime(2021, 1, 1, tzinfo=UTC),
            ],
            "eps_first_reported": [1.0, 2.0, 4.0, 5.0],
        }
    )
    output = quarterly_targets(q)
    assert output["next_eps"].to_list() == [2.0, None, 5.0, None]
    assert output["eps_lag4"][-1] == 1
    assert output["seasonal_baseline"][2] == 1


@pytest.mark.parametrize(
    "features", [["future_return"], ["next_eps"], ["target"], ["ret_1", "ret_1"], []]
)
def test_feature_allowlist(features):
    with pytest.raises(ValueError):
        validate_features(features)


def test_calendar_holiday_early_close():
    assert completed_session(datetime(2026, 11, 27, 18, 15, tzinfo=UTC)) == date(2026, 11, 25)
    assert completed_session(datetime(2026, 11, 27, 18, 31, tzinfo=UTC)) == date(2026, 11, 27)
    assert completed_session(datetime(2026, 12, 6, 12, tzinfo=UTC)) == date(2026, 12, 4)


def test_first_report_uses_earliest_tag_not_later_preferred_tag():
    first = {
        "start": "2020-01-01",
        "end": "2020-03-31",
        "form": "10-Q",
        "accn": "earliest",
        "filed": "2020-05-01",
        "val": 10,
    }
    later = {**first, "accn": "later", "filed": "2020-06-01", "val": 20}
    payload = {
        "facts": {
            "us-gaap": {
                "ProfitLoss": {"units": {"USD": [first]}},
                "NetIncomeLoss": {"units": {"USD": [later]}},
            }
        }
    }
    facts = normalize_facts(payload, "SYN", datetime.now(UTC))
    assert (
        known_facts(facts, datetime(2020, 8, 1, tzinfo=UTC), first_reported=True)["value"][0] == 10
    )


def test_growth_levels_do_not_bridge_missing_fiscal_quarters():
    from equity.ml.financial_growth import growth_levels

    q = pl.DataFrame(
        {
            "symbol": ["SYN"] * 4,
            "fiscal_index": [1, 2, 5, 7],
            "revenue_first_reported": [100.0, 200.0, 120.0, 140.0],
            "net_income_first_reported": [-10.0, 20.0, -5.0, 14.0],
        }
    )
    result = growth_levels(q).sort("fiscal_index")
    assert result["revenue_growth_first_reported"][2] == pytest.approx(0.2)
    assert result["net_income_growth_first_reported"][2] == pytest.approx(0.5)
    assert result["margin_change_first_reported"][2] is None
    assert result["margin_change_first_reported"][3] is None
