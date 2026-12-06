import base64
import json
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import numpy as np
import polars as pl

from equity.core.clock import completed_session
from equity.core.config import Settings
from equity.core.errors import EquityError
from equity.data.storage import SnapshotStore
from equity.ml.features import FEATURES, scan_bars


class ResearchService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.store = SnapshotStore(settings.data_dir / "curated")

    def price_history(
        self, symbol: str, start: date, end: date, limit: int
    ) -> list[dict[str, Any]]:
        if end < start or (end - start).days > 3660:
            raise EquityError("invalid_range", "Price range must be ordered and at most ten years")
        frame = (
            scan_bars(self.store.current("bars"), [symbol])
            .filter(pl.col("session").is_between(start, end))
            .sort("session", descending=True)
            .limit(limit)
            .collect(engine="streaming")
        )
        return frame.to_dicts()

    def latest_session(self, symbol: str) -> date:
        latest = (
            scan_bars(self.store.current("bars"), [symbol])
            .select(pl.col("session").max())
            .collect()
            .item()
        )
        if latest is None:
            raise EquityError("company_not_found", "No supported history for this symbol", 404)
        return latest

    def symbols(self) -> list[str]:
        path = self.store.current("bars")
        return sorted(p.stem for p in path.glob("*.parquet"))

    def technicals(self, symbol: str) -> dict[str, Any]:
        source = self.store.current("features", verify=True)
        metadata = json.loads((source / "manifest.json").read_text())["metadata"]
        if metadata["bars_snapshot"] != self.store.current("bars").name:
            raise EquityError(
                "features_superseded", "Rebuild technical features from current prices", 503
            )
        rows = (
            pl.scan_parquet(str(source / "*.parquet"))
            .filter(pl.col("symbol") == symbol)
            .sort("session", descending=True)
            .select("symbol", "session", "cutoff_at", *FEATURES)
            .head(1)
            .collect()
        )
        if rows.is_empty():
            raise EquityError("company_not_found", "No supported technical history", 404)
        row = rows.row(0, named=True)
        return {
            "symbol": symbol,
            "session": row["session"],
            "cutoff_at": row["cutoff_at"],
            "feature_snapshot": source.name,
            "stale": row["session"] != completed_session(),
            "indicators": {name: row[name] for name in FEATURES},
        }

    def marks(self, symbols: list[str]) -> tuple[date | None, dict[str, Decimal], list[str]]:
        if not symbols:
            return None, {}, []
        try:
            path = self.store.current("bars")
        except EquityError:
            return None, {}, symbols
        expected = completed_session()
        rows = (
            scan_bars(path, symbols)
            .filter(pl.col("session") == expected)
            .select("symbol", "close")
            .collect(engine="streaming")
        )
        marks = {r["symbol"]: Decimal(str(r["close"])) for r in rows.iter_rows(named=True)}
        return expected, marks, sorted(set(symbols) - marks.keys())

    def signals(self) -> dict[str, Any]:
        path = self.store.current("signals", verify=True)
        rows = pl.scan_parquet(str(path / "*.parquet")).collect(engine="streaming")
        if (
            rows.is_empty()
            or rows["session"].n_unique() != 1
            or rows["session"][0] != completed_session()
        ):
            raise EquityError(
                "signals_stale", "Research signals unavailable for latest completed session", 503
            )
        signal_manifest = json.loads((path / "manifest.json").read_text())
        metadata = signal_manifest["metadata"]
        features = self.store.current("features", verify=True)
        feature_meta = json.loads((features / "manifest.json").read_text())["metadata"]
        if (
            metadata["feature_snapshot"] != features.name
            or feature_meta["bars_snapshot"] != self.store.current("bars").name
        ):
            raise EquityError(
                "signals_superseded",
                "Signals reference superseded inputs; rebuild predictions",
                503,
            )
        rows = rows.rename(
            {
                "p_target": "probability_positive_excess",
                "p_absolute_target": "probability_positive_absolute",
                "p_downside_target": "probability_downside",
                "expected_future_return": "expected_absolute_return",
                "lower_future_return": "absolute_lower_bound",
                "upper_future_return": "absolute_upper_bound",
                "lower_excess_return": "excess_lower_bound",
                "upper_excess_return": "excess_upper_bound",
            }
        )
        return {
            "as_of": rows["session"][0],
            "horizon_sessions": metadata["horizon_sessions"],
            "feature_snapshot": metadata["feature_snapshot"],
            "research_only": True,
            "generated_at": signal_manifest["created_at"],
            "data": rows.to_dicts(),
        }

    def news(
        self,
        symbol: str | None,
        limit: int,
        cursor: str | None,
        start: date | None = None,
        end: date | None = None,
    ) -> dict[str, Any]:
        path = self.store.current("news")
        frame = pl.scan_parquet(str(path / "**/*.parquet"), hive_partitioning=False)
        if symbol:
            frame = frame.filter(pl.col("symbol") == symbol)
        if start:
            frame = frame.filter(pl.col("published_at").dt.date() >= start)
        if end:
            frame = frame.filter(pl.col("published_at").dt.date() <= end)
        if start and end and end < start:
            raise EquityError("invalid_range", "News dates must be ordered")
        if cursor:
            try:
                value = json.loads(base64.urlsafe_b64decode(cursor))
                instant = datetime.fromisoformat(value["at"])
                article_id, ticker = value["id"], value["symbol"]
                if (
                    not isinstance(article_id, str)
                    or not isinstance(ticker, str)
                    or instant.tzinfo is None
                    or len(article_id) != 64
                ):
                    raise ValueError("Invalid cursor")
            except (ValueError, KeyError, TypeError, UnicodeError):
                raise EquityError("invalid_cursor", "Malformed news cursor") from None
            frame = frame.filter(
                (pl.col("published_at") < instant)
                | ((pl.col("published_at") == instant) & (pl.col("article_id") < article_id))
                | (
                    (pl.col("published_at") == instant)
                    & (pl.col("article_id") == article_id)
                    & (pl.col("symbol") < ticker)
                )
            )
        rows = (
            frame.sort(["published_at", "article_id", "symbol"], descending=True)
            .limit(limit + 1)
            .collect(engine="streaming")
            .to_dicts()
        )
        # Enrich only the bounded page. Partial sentiment coverage stays null and is explicit.
        try:
            scored_path = self.store.current("scored_news")
        except EquityError:
            scored_path = None
        if scored_path is not None and rows:
            ids = [r["article_id"] for r in rows]
            scored = (
                pl.scan_parquet(str(scored_path / "*.parquet"))
                .filter(pl.col("article_id").is_in(ids))
                .select(
                    "article_id",
                    "positive",
                    "negative",
                    "neutral",
                    "sentiment",
                    "sentiment_revision",
                    "event_candidates",
                )
                .collect(engine="streaming")
            )
            by_id = {r["article_id"]: r for r in scored.to_dicts()}
            for row in rows:
                row.update(
                    by_id.get(row["article_id"], {"sentiment": None, "sentiment_revision": None})
                )
        for row in rows:
            if isinstance(row.get("event_candidates"), str):
                row["event_candidates"] = json.loads(row["event_candidates"])
        next_cursor = None
        if len(rows) > limit:
            last = rows[limit - 1]
            next_cursor = base64.urlsafe_b64encode(
                json.dumps(
                    {
                        "at": last["published_at"].isoformat(),
                        "id": last["article_id"],
                        "symbol": last["symbol"],
                    }
                ).encode()
            ).decode()
        return {
            "data": rows[:limit],
            "next_cursor": next_cursor,
            "coverage": "Article associations only; absence is not proof of no news",
        }

    def earnings_forecasts(self, symbol: str) -> list[dict[str, Any]]:
        path = self.store.current("earnings_forecasts", verify=True)
        rows = pl.scan_parquet(str(path / "*.parquet")).filter(pl.col("symbol") == symbol).collect()
        latest = rows["cutoff_at"].max() if not rows.is_empty() else None
        if not isinstance(latest, datetime) or latest.date() < completed_session():
            raise EquityError(
                "earnings_forecasts_unavailable",
                "Current reconciled quarterly forecasts unavailable",
                503,
            )
        return rows.to_dicts()

    def event_studies(self, symbol: str | None, limit: int) -> list[dict[str, Any]]:
        path = self.store.current("event_studies", verify=True)
        frame = pl.scan_parquet(str(path / "*.parquet"))
        if symbol:
            frame = frame.filter(pl.col("symbol") == symbol)
        return (
            frame.sort("event_at", descending=True)
            .limit(limit)
            .collect(engine="streaming")
            .to_dicts()
        )

    def models(self) -> list[dict[str, Any]]:
        root = self.settings.data_dir / "models"
        return [json.loads(p.read_text()) for p in sorted(root.glob("*/manifest.json"))[-100:]]

    def backtest(self, model_id: str) -> dict[str, Any]:
        if len(model_id) != 32 or any(c not in "0123456789abcdef" for c in model_id):
            raise EquityError("invalid_model_id", "Invalid model identifier", 404)
        path = self.settings.data_dir / "models" / model_id / "backtest.json"
        if not path.exists():
            raise EquityError("backtest_missing", "Backtest not available", 404)
        return json.loads(path.read_text())

    def fundamentals(self, symbol: str, as_of: datetime | None = None) -> list[dict[str, Any]]:
        from equity.data.fundamentals import known_facts

        path = self.store.current("fundamentals")
        frame = (
            pl.scan_parquet(str(path / "*.parquet"))
            .filter(pl.col("symbol") == symbol)
            .collect(engine="streaming")
        )
        return (
            known_facts(frame, as_of or datetime.now(UTC))
            .sort("period_end", descending=True)
            .head(100)
            .to_dicts()
        )

    def readiness(self) -> dict[str, Any]:
        result: dict[str, Any] = {"prices": False, "signals": False}
        try:
            bars = scan_bars(self.store.current("bars"))
            result["latest_price_session"] = bars.select(pl.col("session").max()).collect().item()
            result["prices"] = result["latest_price_session"] == completed_session()
        except EquityError:
            pass
        try:
            self.signals()
            result["signals"] = True
        except EquityError:
            pass
        return result


def aligned_asset_returns(settings: Settings, symbols: list[str]) -> np.ndarray | None:
    """Complete calendar-aligned recent daily returns; missing sessions never bridge into daily moves."""
    from datetime import timedelta

    from equity.core.clock import sessions

    if not symbols:
        return None
    end = completed_session()
    start = end - timedelta(days=550)
    path = SnapshotStore(settings.data_dir / "curated").current("bars")
    bars = (
        scan_bars(path, symbols)
        .filter(pl.col("session").is_between(start, end))
        .select("session", "symbol", "adj_close")
        .collect(engine="streaming")
    )
    if bars.is_empty() or set(symbols) - set(bars["symbol"].to_list()):
        return None
    wide = bars.pivot(on="symbol", index="session", values="adj_close")
    grid = pl.DataFrame({"session": sessions(start, end)})
    prices = grid.join(wide, on="session", how="left").sort("session")
    returns = prices.select(
        [(pl.col(s) / pl.col(s).shift(1) - 1).alias(s) for s in sorted(symbols)]
    ).tail(252)
    complete = returns.drop_nulls()
    if complete.height < 60 or complete.height < 0.9 * returns.height:
        return None
    matrix = complete.to_numpy()
    return matrix if np.isfinite(matrix).all() else None
