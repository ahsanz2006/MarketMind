"""SYNTHETIC feature/entity/event fixtures, not real corporate events or price results."""

from datetime import UTC, date, datetime, timedelta

import polars as pl
import pytest
from polars.testing import assert_frame_equal

from equity.ml.intelligence import cluster_news, entities, event_candidates, news_features
from equity.ml.technical import ADVANCED_TECHNICAL, advanced_panel


def test_advanced_technical_future_invariance_and_ranges(synthetic_bars):
    before = advanced_panel(synthetic_bars, horizon=7)
    cutoff = date(2020, 1, 2)
    changed = synthetic_bars.with_columns(
        [
            pl.when(pl.col("session") > cutoff).then(pl.col(c) * 2).otherwise(pl.col(c)).alias(c)
            for c in ("open", "high", "low", "close", "adj_close")
        ]
    )
    after = advanced_panel(changed, horizon=7)
    assert_frame_equal(
        before.filter(pl.col("session") <= cutoff).select("symbol", "session", *ADVANCED_TECHNICAL),
        after.filter(pl.col("session") <= cutoff).select("symbol", "session", *ADVANCED_TECHNICAL),
    )
    assert before["rsi_14"].drop_nulls().is_between(0, 100).all()
    assert before["atr_14"].drop_nulls().min() >= 0


def test_near_duplicates_and_multicompany_are_candidates():
    instant = datetime(2020, 1, 1, tzinfo=UTC)
    rows = []
    for i, title in enumerate(
        [
            "Synthetic Apple and Microsoft announce commercial contract",
            "Synthetic Apple and Microsoft announce a commercial contract",
            "Synthetic Apple and Microsoft announce a commercial contract",
        ]
    ):
        rows.append(
            {
                "article_id": str(i),
                "symbol": "AAPL",
                "headline": title,
                "url": f"https://example.invalid/{i}",
                "available_at": instant + timedelta(hours=i),
                "sentiment": 0.5,
                "negative": 0.1,
                "sentiment_vintage_verified": False,
                "sentiment_model_available_at": None,
            }
        )
    news = cluster_news(pl.DataFrame(rows))
    assert news["near_duplicate"].to_list() == [False, True, True]
    assert entities(rows[0]["headline"], "AAPL") == ["AAPL", "MSFT"]
    candidate = event_candidates("Synthetic Apple denies rumor its CEO may resign", "AAPL")[0]
    assert candidate["verification"] == "candidate" and candidate["severity"] is None
    assert candidate["uncertain_language"]
    panel = pl.DataFrame(
        {
            "symbol": ["AAPL"],
            "session": [date(2020, 1, 2)],
            "cutoff_at": [instant + timedelta(days=1)],
        }
    )
    with pytest.raises(ValueError, match="vintage"):
        news_features(panel, news)
    output = news_features(panel, news, retrospective=True)
    assert output["retrospective_nlp"][0] and output["news_count_7d"][0] == 1
