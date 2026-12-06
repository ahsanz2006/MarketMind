from datetime import UTC, date, datetime

import numpy as np
import polars as pl
import pytest

from equity.data.fundamentals import financial_releases, normalize_facts
from equity.ml.earnings import fit_earnings, quarterly_targets
from equity.ml.multimodal import add_macro, add_news
from equity.ml.registry import Registry


def test_financial_ratios_use_aligned_periods():
    def fact(value):
        return {
            "start": "2019-01-01",
            "end": "2019-03-31",
            "form": "10-Q",
            "filed": "2019-05-01",
            "accn": "synthetic",
            "val": value,
        }

    data = {
        "facts": {
            "us-gaap": {
                "Revenues": {"units": {"USD": [fact(100)]}},
                "NetIncomeLoss": {"units": {"USD": [fact(20)]}},
                "Assets": {"units": {"USD": [fact(200)]}},
                "Liabilities": {"units": {"USD": [fact(50)]}},
            }
        }
    }
    releases = financial_releases(normalize_facts(data, "SYN", datetime.now(UTC)))
    assert releases["profit_margin"][0] == pytest.approx(0.2)
    assert releases["liabilities_assets"][0] == pytest.approx(0.25)
    assert releases["revenue_yoy"][0] is None


def test_multimodal_joins_do_not_leak_after_cutoff():
    cutoff = datetime(2020, 1, 10, tzinfo=UTC)
    panel = pl.DataFrame({"symbol": ["SYN"], "session": [date(2020, 1, 9)], "cutoff_at": [cutoff]})
    vintages = pl.DataFrame(
        {
            "series": ["RATE", "RATE"],
            "period": [date(2019, 12, 1)] * 2,
            "vintage": [date(2020, 1, 1), date(2020, 2, 1)],
            "value": [1.0, 99.0],
            "available_at": [datetime(2020, 1, 2, tzinfo=UTC), datetime(2020, 2, 2, tzinfo=UTC)],
        }
    )
    assert add_macro(panel, vintages)["macro_RATE"][0] == 1
    news = pl.DataFrame(
        {
            "symbol": ["SYN", "SYN"],
            "available_at": [datetime(2020, 1, 9, tzinfo=UTC), cutoff],
            "sentiment": [0.5, -0.9],
            "event_cluster_id": ["synthetic-a", "synthetic-b"],
        }
    )
    news = news.with_columns(
        pl.lit(datetime(2020, 1, 1, tzinfo=UTC)).alias("sentiment_model_available_at"),
        pl.lit(True).alias("sentiment_vintage_verified"),
    )
    result = add_news(panel, news)
    assert result["sentiment_7d"][0] == 0.5 and result["news_count_7d"][0] == 1
    assert result["news_coverage_unknown"][0]


def test_quarterly_training_on_explicit_synthetic_fiscal_calendar(tmp_path):
    rng = np.random.default_rng(22)
    records = []
    for symbol in ("SYN", "TST", "FIX", "MOCK"):
        for index in range(64):
            year, quarter = 2006 + index // 4, index % 4
            value = float(index * 0.01 + rng.normal(0, 0.1))
            records.append(
                {
                    "symbol": symbol,
                    "fiscal_index": index,
                    "first_release_at": datetime(year, quarter * 3 + 1, 20, tzinfo=UTC),
                    "eps_first_reported": value,
                }
            )
    panel = quarterly_targets(pl.DataFrame(records))
    model_id, report = fit_earnings(
        panel,
        "eps",
        ["eps_first_reported", "eps_lag4"],
        date(2016, 1, 1),
        date(2019, 1, 1),
        Registry(tmp_path),
    )
    assert report["metrics"]["mae"] >= 0 and report["rows"]["test"] > 30
    artifact, manifest = Registry(tmp_path).load(model_id)
    assert artifact["task"] == "quarterly_earnings" and not manifest["approved"]
    from equity.ml.earnings import infer_earnings

    forecasts = infer_earnings(artifact, pl.DataFrame(records), datetime(2022, 1, 1, tzinfo=UTC))
    assert forecasts.height == 4 and forecasts["action"].to_list() == ["WAIT"] * 4
    assert (forecasts["forecast_fiscal_index"] == 64).all()
    with pytest.raises(ValueError, match="availability"):
        infer_earnings(artifact, pl.DataFrame(records), datetime(2018, 1, 1, tzinfo=UTC))
    with pytest.raises(ValueError, match="availability"):
        infer_earnings(artifact, pl.DataFrame(records), artifact["inference_not_before"])
    with pytest.raises(ValueError, match="current"):
        infer_earnings(artifact, pl.DataFrame(records), datetime(2024, 1, 1, tzinfo=UTC))


def test_unverified_nlp_vintage_cannot_enter_forecasts():
    panel = pl.DataFrame(
        {
            "symbol": ["SYN"],
            "session": [date(2020, 1, 9)],
            "cutoff_at": [datetime(2020, 1, 10, tzinfo=UTC)],
        }
    )
    news = pl.DataFrame(
        {
            "symbol": ["SYN"],
            "available_at": [datetime(2020, 1, 9, tzinfo=UTC)],
            "sentiment": [0.5],
            "event_cluster_id": ["synthetic"],
            "sentiment_model_available_at": [datetime(2020, 1, 1, tzinfo=UTC)],
            "sentiment_vintage_verified": [False],
        }
    )
    with pytest.raises(ValueError, match="vintage"):
        add_news(panel, news)
    news = news.with_columns(
        pl.lit(True).alias("sentiment_vintage_verified"),
        pl.lit(datetime(2021, 1, 1, tzinfo=UTC)).alias("sentiment_model_available_at"),
    )
    assert add_news(panel, news)["news_count_7d"][0] is None
    # A newly available model must not make year-old articles appear freshly published.
    later = panel.with_columns(pl.lit(datetime(2021, 1, 2, tzinfo=UTC)).alias("cutoff_at"))
    assert add_news(later, news)["news_count_7d"][0] is None
