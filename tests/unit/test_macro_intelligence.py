"""SYNTHETIC revisions and missing macro values, not economic observations."""

from datetime import UTC, datetime

import polars as pl
import pytest

from equity.data.macro import join_macro, macro_timeline, vintage_rows


def test_macro_revision_updates_forward_and_retains_zero_missing():
    payload = {
        "observations": [
            {
                "date": "2020-01-01",
                "realtime_start": "2020-02-01",
                "realtime_end": "2020-03-01",
                "value": "0",
            },
            {
                "date": "2020-01-01",
                "realtime_start": "2020-03-02",
                "realtime_end": "9999-12-31",
                "value": "5",
            },
            {
                "date": "2020-02-01",
                "realtime_start": "2020-03-02",
                "realtime_end": "9999-12-31",
                "value": ".",
            },
        ]
    }
    observations = vintage_rows(payload, "RATE", datetime.now(UTC))
    assert observations["value"].to_list() == [0.0, 5.0, None]
    timeline = macro_timeline(observations)
    panel = pl.DataFrame(
        {
            "cutoff_at": [
                datetime(2020, 2, 2, tzinfo=UTC),
                datetime(2020, 2, 3, tzinfo=UTC),
                datetime(2020, 3, 4, tzinfo=UTC),
            ]
        }
    )
    output = join_macro(panel, timeline)
    assert output["macro_RATE"].to_list() == [None, None, None]  # RATE is daily; January is stale.
    output = join_macro(panel, timeline.with_columns(pl.lit("CPIAUCSL").alias("series")))
    assert output["macro_CPIAUCSL"].to_list() == [None, 0.0, None]


def test_macro_future_period_cannot_be_historical_information():
    payload = {
        "observations": [
            {
                "date": "2020-03-01",
                "realtime_start": "2020-02-01",
                "realtime_end": "9999-12-31",
                "value": "1",
            }
        ]
    }
    with pytest.raises(ValueError):
        vintage_rows(payload, "SYN", datetime.now(UTC))
