"""Development-only filing associations. No event impact predictor or causal claim."""

import os

os.environ.setdefault("POLARS_MAX_THREADS", "2")
os.environ.setdefault("OMP_NUM_THREADS", "2")

from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
import polars as pl

from equity.core.clock import calendar
from equity.core.config import Settings
from equity.core.resources import heavy_work
from equity.data.storage import SnapshotStore, atomic_json
from equity.ml.events import event_study


@heavy_work
def main() -> None:
    settings = Settings()
    store = SnapshotStore(settings.data_dir / "curated")
    source, prices = store.current("events", verify=True), store.current("bars", verify=True)
    events = (
        pl.scan_parquet(str(source / "*.parquet"))
        .filter(
            (pl.col("event_type") == "earnings_results_filing")
            & (pl.col("first_publicly_known_at") < datetime(2024, 1, 1, tzinfo=UTC))
        )
        .collect(engine="streaming")
    )
    bars = (
        pl.scan_parquet(str(prices / "*.parquet"))
        .filter(pl.col("session") < date(2024, 1, 1))
        .select("symbol", "session", "adj_close", "volume")
        .collect(engine="streaming")
    )
    market = bars.filter(pl.col("symbol") == "SPY").sort("session")
    opens = np.array([calendar().session_open(str(d)).timestamp() for d in market["session"]])
    output, excluded = [], {"overlapping": 0, "insufficient": 0}
    for key, group in events.group_by("symbol"):
        frame = (
            market.select("session", pl.col("adj_close").alias("market"))
            .join(
                bars.filter(pl.col("symbol") == key[0]).select("session", "adj_close", "volume"),
                on="session",
                how="left",
            )
            .with_columns(
                (pl.col("adj_close") / pl.col("adj_close").shift(1) - 1).alias("return"),
                (pl.col("market") / pl.col("market").shift(1) - 1).alias("market_return"),
            )
        )
        last_end = -1
        for event in group.sort(["first_publicly_known_at", "event_id"]).iter_rows(named=True):
            index = int(
                np.searchsorted(opens, event["first_publicly_known_at"].timestamp(), side="right")
            )
            if index < last_end:
                excluded["overlapping"] += 1
                continue
            try:
                result = event_study(
                    frame["return"].to_numpy(), frame["market_return"].to_numpy(), index
                )
            except ValueError:
                excluded["insufficient"] += 1
                continue
            volumes = frame["volume"].to_numpy()
            before, after = volumes[index - 130 : index - 10], volumes[index : index + 5]
            ratio = (
                float(after.mean() / before.mean())
                if np.isfinite(before).all() and np.isfinite(after).all() and before.mean() > 0
                else None
            )
            output.append(
                {
                    "symbol": key[0],
                    "event_id": event["event_id"],
                    "available_at": event["first_publicly_known_at"],
                    "first_full_session": frame["session"][index],
                    "last_outcome_session": frame["session"][index + 29],
                    **{f"car_{h}": v for h, v in result["car"].items()},
                    "abnormal_volume_ratio_5": ratio,
                    "post_volatility_5": float(
                        np.std(frame["return"].to_numpy()[index : index + 5], ddof=1) * np.sqrt(252)
                    ),
                }
            )
            last_end = index + 30
    frame = pl.DataFrame(output)
    summaries = {}
    rng = np.random.default_rng(42)
    for h in (1, 3, 5, 10, 30):
        column = f"car_{h}"
        clusters = frame.group_by("symbol").agg(
            pl.col(column).sum().alias("sum"), pl.len().alias("count")
        )
        sampled = rng.integers(0, clusters.height, size=(2000, clusters.height))
        draws = clusters["sum"].to_numpy()[sampled].sum(axis=1) / clusters["count"].to_numpy()[
            sampled
        ].sum(axis=1)
        summaries[str(h)] = {
            "mean_car": frame[column].mean(),
            "median_car": frame[column].median(),
            "issuer_cluster_95_interval": np.quantile(draws, [0.025, 0.975]).tolist(),
            "events": frame.height,
            "issuers": clusters.height,
        }
    with store.writer(
        "event_associations",
        {
            "events_snapshot": source.name,
            "bars_snapshot": prices.name,
            "development_before": "2024-01-01",
        },
    ) as stage:
        frame.write_parquet(stage / "associations.parquet")
    atomic_json(
        Path("docs/reports/event-corpus-evaluation.json"),
        {
            "generated_at": datetime.now(UTC),
            "events_snapshot": source.name,
            "bars_snapshot": prices.name,
            "candidate_earnings_filings": events.height,
            "included": frame.height,
            "exclusions": excluded,
            "windows": summaries,
            "abnormal_volume_ratio_5_median": frame["abnormal_volume_ratio_5"].median(),
            "sector_relative": None,
            "limitations": [
                "SEC item 2.02 is verified filing metadata, not earliest IR release or verified narrative",
                "Fixed survivor-selected watchlist",
                "Adjusted historical vendor prices and filing-publication proxies",
                "120-session pre-fit and 10-session gap; within-issuer 30-session post-window exclusion",
                "Issuer cluster bootstrap has few clusters and does not eliminate cross-issuer date dependence",
                "No point-in-time sector benchmark; no causal attribution or event impact predictor",
                "Only pre-2024 outcomes examined; no new final-holdout tuning",
            ],
        },
    )
    print({"events": frame.height, "issuers": frame["symbol"].n_unique()})


if __name__ == "__main__":
    main()
