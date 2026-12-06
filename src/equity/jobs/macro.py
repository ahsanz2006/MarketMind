"""Paginated, bounded FRED vintage collection and source-backed metadata."""

import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import polars as pl

from equity.core.config import Settings
from equity.core.errors import EquityError
from equity.data.macro import SERIES, macro_timeline, vintage_rows
from equity.data.storage import SnapshotStore, atomic_json
from equity.jobs.pipelines import raw_json
from equity.providers.adapters import Adapters


def collect_macro(
    settings: Settings, series: list[str] | None = None, start: date = date(1990, 1, 1)
) -> dict[str, Any]:
    wanted = series or list(SERIES)
    adapter = Adapters(settings)
    store = SnapshotStore(settings.data_dir / "curated")
    now = datetime.now(UTC)
    report: dict[str, Any] = {
        "collected_at": now,
        "start": start,
        "end": now.date(),
        "series": {},
        "availability": "ALFRED vintage date + 1 UTC day proxy; exact intraday discovery unknown",
    }
    metadata: dict[str, Any] = {
        "source": "FRED/ALFRED",
        "start": start,
        "series": wanted,
        "raw_files": [],
        "series_metadata": {},
    }
    raw_index: dict[tuple[str, str, str, int], Path] = {}
    raw_base = settings.data_dir / "raw/api/fred"
    for file in raw_base.glob("*.json"):
        data = json.loads(file.read_text())
        meta = data.get("metadata", {})
        if (
            str(data.get("observed_at", ""))[:10] != str(now.date())
            or meta.get("kind") != "observation_vintages"
            or "vintage_start" not in meta
        ):
            continue
        if meta.get("observation_start", "1990-01-01") != str(start):
            continue
        key = (meta["series"], meta["vintage_start"], meta["vintage_end"], meta["offset"])
        if key not in raw_index or file.stat().st_mtime > raw_index[key].stat().st_mtime:
            raw_index[key] = file
    with (
        store.writer("macro", metadata) as stage,
        store.writer("macro_releases", metadata) as releases,
    ):
        for name in wanted:
            info = adapter.fred("series", {"series_id": name})["seriess"][0]
            vintages = adapter.fred(
                "series/vintagedates",
                {
                    "series_id": name,
                    "realtime_start": str(start),
                    "realtime_end": str(now.date()),
                    "limit": 10000,
                },
            )
            rel = adapter.fred("series/release", {"series_id": name})
            dates = []
            for release in rel.get("releases", []):
                response = adapter.fred(
                    "release/dates",
                    {
                        "release_id": release["id"],
                        "realtime_start": str(start),
                        "realtime_end": str(now.date()),
                        "limit": 10000,
                    },
                )
                dates.extend(response.get("release_dates", []))
                metadata["raw_files"].append(
                    raw_json(settings, "fred", response, {"series": name, "kind": "release_dates"})
                )
            metadata["raw_files"].extend(
                [
                    raw_json(settings, "fred", info, {"series": name, "kind": "series"}),
                    raw_json(settings, "fred", vintages, {"series": name, "kind": "vintagedates"}),
                ]
            )
            # output_type=1 retains real-time validity intervals for every revised observation.
            pieces = []
            total = 0
            quarantined = 0
            reused_pages = 0
            available_vintages = vintages.get("vintage_dates", [])
            if not available_vintages:
                raise EquityError(
                    "macro_vintages_unavailable", "No historical vintage dates returned", 503
                )
            first_vintage = date.fromisoformat(available_vintages[0])
            # Daily series can exceed FRED's 2000-vintage JSON cap. Five calendar years contain
            # at most 1827 vintage dates. Preserve clipped boundary as-of snapshots explicitly.
            for year in range(start.year, now.year + 1, 5):
                window_start = max(start, date(year, 1, 1))
                window_end = min(now.date(), date(year + 4, 12, 31))
                if window_end < first_vintage:
                    continue
                window_start = max(window_start, first_vintage)
                offset = 0
                while True:
                    atomic_json(
                        Path("var/macro-current-request.json"),
                        {
                            "series": name,
                            "vintage_start": str(window_start),
                            "vintage_end": str(window_end),
                            "offset": offset,
                        },
                    )
                    key = (name, str(window_start), str(window_end), offset)
                    cached_raw = raw_index.get(key)
                    if cached_raw is not None:
                        data = json.loads(cached_raw.read_text())["payload"]
                        reused_pages += 1
                        metadata["raw_files"].append(str(cached_raw))
                    else:
                        data = adapter.fred(
                            "series/observations",
                            {
                                "series_id": name,
                                "observation_start": str(start),
                                "realtime_start": str(window_start),
                                "realtime_end": str(window_end),
                                "output_type": 1,
                                "limit": 10000,
                                "offset": offset,
                            },
                        )
                    if cached_raw is None:
                        metadata["raw_files"].append(
                            raw_json(
                                settings,
                                "fred",
                                data,
                                {
                                    "series": name,
                                    "kind": "observation_vintages",
                                    "offset": offset,
                                    "vintage_start": str(window_start),
                                    "vintage_end": str(window_end),
                                    "observation_start": str(start),
                                },
                            )
                        )
                    count = int(data.get("count", 0))
                    if count > settings.max_train_rows:
                        raise ValueError("Macro revision history exceeds bounded series budget")
                    received = len(data.get("observations", []))
                    accepted = [
                        row
                        for row in data.get("observations", [])
                        if row["date"] <= row["realtime_start"]
                    ]
                    rejected = [
                        row
                        for row in data.get("observations", [])
                        if row["date"] > row["realtime_start"]
                    ]
                    quarantined += len(rejected)
                    if rejected:
                        quarantine = stage / "quarantine" / name
                        quarantine.mkdir(parents=True, exist_ok=True)
                        atomic_json(
                            quarantine / f"{window_start}-{offset}.json",
                            {
                                "reason": "observation_after_claimed_vintage",
                                "source_rows": rejected,
                            },
                        )
                    frame = vintage_rows(
                        {**data, "observations": accepted}, name, now
                    ).with_columns((pl.col("vintage") == window_start).alias("boundary_snapshot"))
                    total += frame.height
                    if total > settings.max_train_rows:
                        raise ValueError("Macro combined history exceeds bounded series budget")
                    pieces.append(frame)
                    offset += received
                    if offset >= count:
                        break
                    if received == 0:
                        raise EquityError(
                            "provider_schema", "FRED pagination stopped before declared count", 503
                        )
            combined = pl.concat(pieces).unique(["series", "period", "vintage"], keep="first")
            combined.write_parquet(stage / f"{name}.parquet", compression="zstd")
            timeline = macro_timeline(combined)
            timeline.write_parquet(releases / f"{name}.parquet", compression="zstd")
            values = combined.group_by("period").agg(pl.col("value").n_unique().alias("len"))
            metadata["series_metadata"][name] = {
                "title": info["title"],
                "units": info["units"],
                "frequency": info["frequency"],
                "seasonal_adjustment": info["seasonal_adjustment"],
                "last_updated": info["last_updated"],
            }
            metadata.setdefault("blocked_series", [])
            if quarantined:
                metadata["blocked_series"].append(name)
            report["series"][name] = {
                **metadata["series_metadata"][name],
                "vintage_rows": combined.height,
                "distinct_periods": combined["period"].n_unique(),
                "revision_periods": values.filter(pl.col("len") > 1).height,
                "missing_values": combined["value"].null_count(),
                "first_period": combined["period"].min(),
                "last_period": combined["period"].max(),
                "first_vintage": combined["vintage"].min(),
                "last_vintage": combined["vintage"].max(),
                "vintage_dates_reported": vintages.get("count"),
                "release_dates": len(dates),
                "available_release_snapshots": timeline.height,
                "quarantined_temporal_rows": quarantined,
                "reused_immutable_raw_pages": reused_pages,
                "point_in_time_status": "BLOCKED_FOR_HISTORICAL_FEATURES"
                if quarantined
                else "VINTAGE_DATE_PROXY",
            }
            atomic_json(
                Path("var/macro-collection-progress.json"),
                {"completed_series": list(report["series"])},
            )
    report["snapshots"] = {name: store.current(name).name for name in ("macro", "macro_releases")}
    atomic_json(Path("docs/reports/macro-coverage.json"), report)
    return report
