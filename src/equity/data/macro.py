"""ALFRED real-time observation intervals; date-only vintage availability is explicitly proxied."""

from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import polars as pl

SERIES = (
    "FEDFUNDS",
    "CPIAUCSL",
    "GDP",
    "GDPC1",
    "UNRATE",
    "DGS10",
    "DGS2",
    "T10Y2Y",
    "INDPRO",
    "PCEPI",
    "DFF",
    "VIXCLS",
)


def vintage_rows(payload: dict[str, Any], series: str, observed_at: datetime) -> pl.DataFrame:
    records = []
    for row in payload.get("observations", []):
        vintage = date.fromisoformat(row["realtime_start"])
        period = date.fromisoformat(row["date"])
        value = None if row["value"] in (".", "") else float(row["value"])
        if period > vintage:
            raise ValueError("Macro period precedes neither release nor vintage availability")
        records.append(
            {
                "series": series,
                "period": period,
                "vintage": vintage,
                "realtime_end": row["realtime_end"],
                "value": value,
                "available_at": datetime.combine(vintage + timedelta(days=1), time.min, UTC),
                "observed_at": observed_at,
                "availability_proxy": True,
            }
        )
    return pl.DataFrame(
        records,
        schema={
            "series": pl.String,
            "period": pl.Date,
            "vintage": pl.Date,
            "realtime_end": pl.String,
            "value": pl.Float64,
            "available_at": pl.Datetime("us", "UTC"),
            "observed_at": pl.Datetime("us", "UTC"),
            "availability_proxy": pl.Boolean,
        },
    )


def macro_timeline(vintages: pl.DataFrame) -> pl.DataFrame:
    """Carry only released values; revisions update only their vintage onward, no retroactive fill."""
    rows = []
    for key, frame in vintages.group_by("series"):
        name = key[0]
        known: dict[date, Any] = {}
        for available, release in frame.sort("available_at", "period").group_by(
            "available_at", maintain_order=True
        ):
            for observation in release.iter_rows(named=True):
                known[observation["period"]] = observation["value"]
            latest = max(known)
            value = known[latest]
            # Exact calendar-year counterpart; adjacent days are not annual denominators.
            prior_day = (
                latest.replace(year=latest.year - 1, day=min(latest.day, 28))
                if latest.month == 2 and latest.day == 29
                else latest.replace(year=latest.year - 1)
            )
            previous = [prior_day] if prior_day in known else []
            yoy = (
                value / known[previous[0]] - 1
                if len(previous) == 1 and value is not None and known[previous[0]] not in (None, 0)
                else None
            )
            rows.append(
                {
                    "series": name,
                    "available_at": available[0],
                    "period": latest,
                    "value": value,
                    "yoy": yoy,
                    "availability_proxy": True,
                }
            )
    return pl.DataFrame(
        rows,
        schema={
            "series": pl.String,
            "available_at": pl.Datetime("us", "UTC"),
            "period": pl.Date,
            "value": pl.Float64,
            "yoy": pl.Float64,
            "availability_proxy": pl.Boolean,
        },
    )


def join_macro(panel: pl.DataFrame, timeline: pl.DataFrame) -> pl.DataFrame:
    output = panel.sort("cutoff_at")
    for key, frame in timeline.group_by("series"):
        name = key[0]
        right = frame.select(
            pl.col("available_at").alias(f"macro_{name}_available_at"),
            pl.col("period").alias(f"macro_{name}_period"),
            pl.col("value").alias(f"macro_{name}"),
            pl.col("yoy").alias(f"macro_{name}_yoy"),
        ).sort(f"macro_{name}_available_at")
        output = output.join_asof(
            right,
            left_on="cutoff_at",
            right_on=f"macro_{name}_available_at",
            allow_exact_matches=False,
            strategy="backward",
        )
        max_age = (
            180
            if name in ("GDP", "GDPC1")
            else 90
            if name in ("FEDFUNDS", "CPIAUCSL", "UNRATE", "INDPRO", "PCEPI")
            else 10
        )
        output = output.with_columns(
            [
                pl.when(
                    (pl.col("cutoff_at").dt.date() - pl.col(f"macro_{name}_period")).dt.total_days()
                    <= max_age
                )
                .then(pl.col(column))
                .otherwise(None)
                .alias(column)
                for column in (f"macro_{name}", f"macro_{name}_yoy")
            ]
        )
    return output
