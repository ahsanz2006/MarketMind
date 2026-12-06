import json
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import uuid4

import polars as pl

from equity.core.clock import completed_session
from equity.core.config import Settings
from equity.data.fundamentals import acceptance_times, normalize_facts, normalize_macro
from equity.data.storage import SnapshotStore, atomic_json
from equity.ml.features import build_panel, scan_bars
from equity.ml.registry import Registry
from equity.ml.training import infer
from equity.providers.adapters import Adapters


def raw_json(settings: Settings, provider: str, payload: Any, metadata: dict[str, Any]) -> str:
    path = settings.data_dir / "raw" / "api" / provider / f"{uuid4().hex}.json"
    atomic_json(path, {"observed_at": datetime.now(UTC), "metadata": metadata, "payload": payload})
    return str(path)


def refresh_prices(settings: Settings, symbols: list[str], start: date) -> dict[str, Any]:
    adapter = Adapters(settings)
    cutoff = completed_session()
    metadata: dict[str, Any] = {
        "provider": "yahoo",
        "start": start,
        "end": cutoff,
        "symbols": symbols,
        "raw_files": [],
        "survivor_selected": True,
    }
    store = SnapshotStore(settings.data_dir / "curated")
    with store.writer("bars", metadata) as stage:
        for symbol in symbols:
            frame = adapter.prices(symbol, start, cutoff + timedelta(days=1)).filter(
                pl.col("session") <= cutoff
            )
            # Save provider data before acceptance; no credentials in raw metadata.
            raw = settings.data_dir / "raw" / "api" / "yahoo" / f"{uuid4().hex}.parquet"
            raw.parent.mkdir(parents=True, exist_ok=True)
            frame.write_parquet(raw)
            metadata["raw_files"].append(str(raw))
            if frame.is_empty() or frame["session"].max() != cutoff:
                raise ValueError(f"Latest completed price session missing for {symbol}")
            frame.write_parquet(stage / f"{symbol}.parquet", compression="zstd")
    return {"dataset": "bars", "as_of": str(cutoff), "symbols": len(symbols)}


def build_features(
    settings: Settings, symbols: list[str], start: date, horizon: int = 21
) -> dict[str, Any]:
    store = SnapshotStore(settings.data_dir / "curated")
    source = store.current("bars", verify=True)
    lazy = scan_bars(source, symbols).filter(pl.col("session") >= start)
    count = lazy.select(pl.len()).collect().item()
    if count > settings.max_train_rows:
        raise ValueError("Filter the modeling universe to meet row budget")
    panel = build_panel(lazy.collect(engine="streaming"), horizon=horizon)
    metadata = {
        "bars_snapshot": source.name,
        "horizon_sessions": horizon,
        "symbols": symbols,
        "rows": panel.height,
        "feature_version": "1",
    }
    with store.writer("features", metadata) as stage:
        panel.write_parquet(stage / "panel.parquet", compression="zstd")
    return metadata


def predict(settings: Settings, model_id: str) -> dict[str, Any]:
    store = SnapshotStore(settings.data_dir / "curated")
    registry = Registry(settings.data_dir / "models")
    artifact, manifest = registry.load(model_id)
    path = store.current("features", verify=True)
    source = json.loads((path / "manifest.json").read_text())
    if source["metadata"]["horizon_sessions"] != artifact["horizon"]:
        raise ValueError("Feature/model horizon mismatch")
    current_bars = store.current("bars", verify=True)
    if source["metadata"]["bars_snapshot"] != current_bars.name:
        raise ValueError("Features were built from a superseded price snapshot")
    rows = pl.read_parquet(path / "panel.parquet")
    last = rows["session"].max()
    if last != completed_session():
        raise ValueError("Stale feature panel; refresh completed sessions before live inference")
    signals = infer(artifact, rows.filter(pl.col("session") == last)).with_columns(
        pl.lit("Model/policy not approved; valuation evidence required").alias("reason")
    )
    with store.writer(
        "signals",
        {
            "model_id": model_id,
            "feature_snapshot": path.name,
            "horizon_sessions": artifact["horizon"],
            "approved": False,
        },
    ) as stage:
        signals.write_parquet(stage / "signals.parquet")
    return {
        "rows": signals.height,
        "as_of": str(last),
        "action": "WAIT",
        "approved": manifest["approved"],
    }


def ingest_sec(settings: Settings, symbols: list[str]) -> dict[str, Any]:
    adapter = Adapters(settings)
    mapping = adapter.ticker_map()
    metadata: dict[str, Any] = {"symbols": symbols, "raw_files": [], "rows": 0}
    store = SnapshotStore(settings.data_dir / "curated")
    from equity.core.errors import EquityError

    try:
        prior = store.current("fundamentals", verify=True)
    except EquityError as exc:
        if exc.code != "dataset_unavailable":
            raise
        prior = None
    with store.writer("fundamentals", metadata) as stage:
        for symbol in symbols:
            if symbol not in mapping:
                raise ValueError(f"Ticker has no verified SEC CIK mapping: {symbol}")
            payload = adapter.sec(mapping[symbol])
            submission = adapter.sec(mapping[symbol], submissions=True)
            observed = datetime.now(UTC)
            metadata["raw_files"].extend(
                [
                    raw_json(settings, "sec", payload, {"symbol": symbol, "kind": "companyfacts"}),
                    raw_json(
                        settings, "sec", submission, {"symbol": symbol, "kind": "submissions"}
                    ),
                ]
            )
            facts = normalize_facts(payload, symbol, observed, acceptance_times(submission))
            if prior is not None and (prior / f"{symbol}.parquet").exists():
                facts = pl.concat([pl.read_parquet(prior / f"{symbol}.parquet"), facts]).unique(
                    [c for c in facts.columns if c != "observed_at"],
                    keep="first",
                    maintain_order=True,
                )
            metadata["rows"] += facts.height
            facts.write_parquet(stage / f"{symbol}.parquet")
        if prior is not None:
            import shutil

            for file in prior.glob("*.parquet"):
                if file.stem not in symbols:
                    shutil.copy2(file, stage / file.name)
    return metadata


def ingest_macro(settings: Settings, series: list[str], vintage: date) -> dict[str, Any]:
    adapter = Adapters(settings)
    store = SnapshotStore(settings.data_dir / "curated")
    metadata: dict[str, Any] = {"series": series, "vintage": str(vintage), "raw_files": []}
    # Preserve all prior vintage observations instead of replacing revised history.
    prior = None
    try:
        prior = store.current("macro")
    except Exception as exc:
        from equity.core.errors import EquityError

        if not isinstance(exc, EquityError):
            raise
    with store.writer("macro", metadata) as stage:
        for name in series:
            payload = adapter.macro(name, vintage)
            metadata["raw_files"].append(
                raw_json(settings, "fred", payload, {"series": name, "vintage": str(vintage)})
            )
            frame = normalize_macro(payload, name, datetime.now(UTC))
            if prior is not None and (prior / f"{name}.parquet").exists():
                frame = pl.concat([pl.read_parquet(prior / f"{name}.parquet"), frame]).unique(
                    ["series", "period", "vintage"], keep="first"
                )
            frame.write_parquet(stage / f"{name}.parquet")
        if prior is not None:
            import shutil

            for file in prior.glob("*.parquet"):
                if file.stem not in series:
                    shutil.copy2(file, stage / file.name)
    return {"series": series, "vintage": str(vintage)}


def ingest_live_news(
    settings: Settings, symbols: list[str], start: date, end: date
) -> dict[str, Any]:
    adapter = Adapters(settings)
    store = SnapshotStore(settings.data_dir / "curated")
    metadata: dict[str, Any] = {
        "provider": "finnhub",
        "symbols": symbols,
        "raw_files": [],
        "empty_feeds": [],
    }
    pieces = []
    for symbol in symbols:
        records = adapter.news(symbol, start, end)
        metadata["raw_files"].append(raw_json(settings, "finnhub", records, {"symbol": symbol}))
        if records:
            pieces.append(pl.DataFrame(records))
        else:
            metadata["empty_feeds"].append(symbol)
    if not pieces:
        return {"status": "empty_feed", "symbols": symbols, "coverage_known": False}
    frame = pl.concat(pieces, how="diagonal_relaxed")
    try:
        prior = store.current("news")
    except Exception as exc:
        from equity.core.errors import EquityError

        if not isinstance(exc, EquityError):
            raise
    else:
        prior_frame = pl.scan_parquet(str(prior / "**/*.parquet"), hive_partitioning=False)
        count = prior_frame.select(pl.len()).collect().item()
        if count > settings.max_train_rows:
            raise ValueError(
                "News merge exceeds row budget; narrow watchlist or use archival partitioning"
            )
        frame = pl.concat([prior_frame.collect(engine="streaming"), frame], how="diagonal_relaxed")
    # Preserve earliest first-observed time and original publication on retries.
    frame = frame.sort("observed_at").unique(["article_id"], keep="first").sort("published_at")
    with store.writer("news", metadata) as stage:
        frame.write_parquet(stage / "articles.parquet", compression="zstd")
    return {"rows": frame.height, "empty_feeds": metadata["empty_feeds"]}
