import csv
import zipfile
from datetime import UTC, datetime

import polars as pl
import pytest

from equity.core.config import Settings
from equity.core.errors import EquityError
from equity.data.news import NEWS_COLUMNS, import_news, profile_news
from equity.data.prices import import_prices, invalid_bars, normalize_prices, profile_prices
from equity.data.storage import SnapshotStore, sha256


def test_snapshot_failure_keeps_accepted_pointer(tmp_path):
    store = SnapshotStore(tmp_path)
    with store.writer("bars", {}) as stage:
        pl.DataFrame({"x": [1]}).write_parquet(stage / "part.parquet")
    old = store.current("bars", verify=True)
    with pytest.raises(RuntimeError), store.writer("bars", {}) as stage:
        pl.DataFrame({"x": [2]}).write_parquet(stage / "part.parquet")
        raise RuntimeError("synthetic failure")
    assert store.current("bars") == old
    (old / "part.parquet").write_bytes(b"corruption")
    with pytest.raises(EquityError, match="checksum"):
        store.current("bars", verify=True)


def test_prices_normalization_and_quarantine(tmp_path):
    path = tmp_path / "prices.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            "full_history/SYN.csv",
            "date,volume,open,high,low,close,adj close\n"
            "2020-01-02,100,10,12,9,11,11\n2020-01-03,100,0,12,9,11,11\n"
            "2020-01-06,100,10,12,9,11,11\n2020-01-06,100,10,12,9,10,10\n",
        )
        archive.writestr("__MACOSX/._SYN.csv", "metadata")
    before = sha256(path)
    profile = profile_prices(path)
    assert profile["members"] == 1 and profile["invalid_rows"] == 1
    assert profile["duplicate_session_rows"] == 1 and profile["conflicting_sessions"] == 1
    store = SnapshotStore(tmp_path / "curated")
    result = import_prices(path, ["SYN"], store)
    assert result["accepted"] == 1 and result["rejected"] == 3
    assert pl.read_parquet(store.current("bars") / "SYN.parquet").height == 1
    assert sha256(path) == before


def test_column_order_and_nonfinite_price():
    frame = pl.DataFrame(
        {
            "date": ["2020-01-02"],
            "open": ["10"],
            "high": ["12"],
            "low": ["9"],
            "close": ["11"],
            "adj close": ["NaN"],
            "volume": ["1"],
        }
    )
    normalized = normalize_prices(frame, "SYN", datetime.now(UTC))
    assert normalized.filter(invalid_bars()).height == 1


def test_news_full_stream_profile_and_import(tmp_path):
    path = tmp_path / "news.csv"
    row = [
        "2020-01-02 10:00:00 UTC",
        "Synthetic earnings, headline",
        "SYN",
        "https://example.com/a",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
    ]
    with path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(NEWS_COLUMNS)
        writer.writerows([row, row, ["invalid", "Synthetic", "", "", "", "", "", "", "", "", ""]])
    settings = Settings(state_dir=tmp_path / "state")
    report = profile_news(path, settings)
    assert report["rows"] == 3 and report["invalid_timestamps"] == 1
    assert report["exact_row_hash_duplicates"] == 1 and report["missing"]["Stock_symbol"] == 1
    store = SnapshotStore(tmp_path / "curated")
    import_news(path, ["SYN"], "2020-01-01", "2021-01-01", store, settings)
    result = pl.scan_parquet(str(store.current("news") / "**/*.parquet")).collect()
    assert result.height == 1
    assert result["published_at"][0] == datetime(2020, 1, 2, 10, 0, tzinfo=UTC)
    assert result["available_at"][0] > result["published_at"][0]
    assert result["availability_proxy"][0]


def test_non_exchange_session_quarantined(tmp_path):
    path = tmp_path / "prices.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            "full_history/SYN.csv",
            "date,volume,open,high,low,close,adj close\n"
            "2020-01-02,100,10,12,9,11,11\n2020-01-04,100,10,12,9,11,11\n",
        )
    store = SnapshotStore(tmp_path / "curated")
    result = import_prices(path, ["SYN"], store)
    assert result["accepted"] == 1 and result["rejected"] == 1
    bad = pl.read_parquet(store.current("bars") / "quarantine/SYN.parquet")
    assert bad["non_session"][0]


def test_named_snapshot_is_stable_after_refresh(tmp_path):
    store = SnapshotStore(tmp_path)
    with store.writer("bars", {}) as stage:
        pl.DataFrame({"x": [1]}).write_parquet(stage / "part.parquet")
    original = store.current("bars")
    with store.writer("bars", {}) as stage:
        pl.DataFrame({"x": [2]}).write_parquet(stage / "part.parquet")
    assert store.current("bars") != original
    assert store.resolve("bars", original.name, verify=True) == original
