import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import polars as pl

from equity.core.clock import calendar, sessions
from equity.core.config import Settings
from equity.core.errors import EquityError
from equity.data.storage import SnapshotStore, sha256
from equity.ml.earnings import infer_earnings
from equity.ml.events import event_study
from equity.ml.features import scan_bars
from equity.ml.news import canonical_url
from equity.ml.registry import Registry


def forecast_earnings(
    settings: Settings, model_id: str, quarters: Path, as_of: datetime
) -> dict[str, Any]:
    artifact, _ = Registry(settings.data_dir / "models").load(model_id)
    lazy = pl.scan_parquet(quarters)
    if lazy.select(pl.len()).collect().item() > settings.max_train_rows:
        raise ValueError("Quarterly table exceeds bounded row budget")
    rows = infer_earnings(artifact, lazy.collect(engine="streaming"), as_of)
    metadata = {
        "model_id": model_id,
        "source_file": str(quarters),
        "source_sha256": sha256(quarters),
        "cutoff_at": as_of,
        "approved": False,
        "rows": rows.height,
    }
    with SnapshotStore(settings.data_dir / "curated").writer(
        "earnings_forecasts", metadata
    ) as stage:
        rows.write_parquet(stage / "forecasts.parquet")
    return {"model_id": model_id, "cutoff_at": as_of, "rows": rows.height, "approved": False}


def study_event(
    settings: Settings, symbol: str, event_at: datetime, source_url: str, benchmark: str = "SPY"
) -> dict[str, Any]:
    """Operator-provided event timeline; no fetched/independently verified factual claim."""
    if event_at.tzinfo is None or event_at > datetime.now(UTC):
        raise ValueError("Non-future timezone-aware event timestamp required")
    evidence = canonical_url(source_url)
    store = SnapshotStore(settings.data_dir / "curated")
    source = store.current("bars", verify=True)
    # Bounded pre/post window; no full-universe or whole-CSV collection.
    bars = (
        scan_bars(source, [symbol, benchmark])
        .filter(
            pl.col("session").is_between(
                (event_at - timedelta(days=500)).date(), (event_at + timedelta(days=70)).date()
            )
        )
        .select("symbol", "session", "adj_close")
        .collect(engine="streaming")
    )
    market = bars.filter(pl.col("symbol") == benchmark).sort("session")
    stock = bars.filter(pl.col("symbol") == symbol).select(
        "session", pl.col("adj_close").alias("stock")
    )
    if market.is_empty():
        raise ValueError("Observed benchmark history required")
    first, last = market["session"].min(), market["session"].max()
    from datetime import date

    assert isinstance(first, date) and isinstance(last, date)
    grid = pl.DataFrame({"session": sessions(first, last)})
    frame = grid.join(
        market.select("session", pl.col("adj_close").alias("market")), on="session", how="left"
    ).join(stock, on="session", how="left")
    if frame.is_empty():
        raise ValueError("Observed aligned event price window required")
    frame = frame.with_columns(
        (pl.col("market") / pl.col("market").shift(1) - 1).alias("market_return"),
        (pl.col("stock") / pl.col("stock").shift(1) - 1).alias("stock_return"),
    )
    eligible = [
        i
        for i, day in enumerate(frame["session"].to_list())
        if calendar().session_open(str(day)).to_pydatetime() > event_at
    ]
    if not eligible:
        raise ValueError("No observed post-event market session")
    result = event_study(
        frame["stock_return"].to_numpy(), frame["market_return"].to_numpy(), eligible[0]
    )
    sid = hashlib.sha256(
        f"{symbol}|{event_at.isoformat()}|{evidence}|{source.name}".encode()
    ).hexdigest()[:32]
    record = {
        "study_id": sid,
        "symbol": symbol,
        "event_at": event_at,
        "source_url": evidence,
        "source_snapshot": source.name,
        "verification": "operator_supplied_not_independently_verified",
        "generated_at": datetime.now(UTC),
        "alpha": result["alpha"],
        "beta": result["beta"],
        **{f"car_{window}": value for window, value in result["car"].items()},
        "interpretation": result["interpretation"],
        "estimation_sessions": result["estimation_sessions"],
        "gap_sessions": result["gap_sessions"],
        "uncertainty": json.dumps(
            {
                "intervals": result["car_iid_residual_95_intervals"],
                "limitation": result["uncertainty_limit"],
                "observations": result["estimation_observations"],
            }
        ),
    }
    output = pl.DataFrame([record])
    try:
        prior = store.current("event_studies", verify=True)
    except EquityError:
        pass
    else:
        old = pl.scan_parquet(str(prior / "*.parquet"))
        if old.select(pl.len()).collect().item() > settings.max_train_rows:
            raise ValueError("Event registry exceeds row budget")
        output = pl.concat([old.collect(), output]).unique("study_id", keep="first")
    with store.writer(
        "event_studies", {"rows": output.height, "source_snapshot": source.name}
    ) as stage:
        output.write_parquet(stage / "studies.parquet")
    return record
