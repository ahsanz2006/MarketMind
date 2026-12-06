import hashlib
from datetime import UTC, date, datetime
from typing import Any

import polars as pl

from equity.core.config import Settings
from equity.core.errors import EquityError
from equity.core.universe import BENCHMARK, SYMBOLS
from equity.data.prices import invalid_bars
from equity.ml.news import canonical_url
from equity.providers.http import Budget, ProviderClient


class Adapters:
    def __init__(self, settings: Settings, client: ProviderClient | None = None) -> None:
        self.settings = settings
        self.client = client or ProviderClient(
            Budget(settings.state_dir / "provider-budgets.sqlite"),
            timeout=settings.provider_timeout_seconds,
            cache_seconds=settings.provider_cache_seconds,
            circuit_seconds=settings.provider_circuit_seconds,
        )

    def sec(self, cik: int, submissions: bool = False) -> dict[str, Any]:
        if not 0 < cik < 10**10 or "@" not in self.settings.sec_user_agent:
            raise ValueError(
                "Valid CIK and descriptive EQUITY_SEC_USER_AGENT with contact required"
            )
        route = "submissions" if submissions else "api/xbrl/companyfacts"
        data = self.client.get_json(
            "sec",
            f"https://data.sec.gov/{route}/CIK{cik:010d}.json",
            headers={
                "User-Agent": self.settings.sec_user_agent,
                "Accept-Encoding": "gzip, deflate",
            },
            daily_limit=5000,
            spacing=0.4,
        )
        if not isinstance(data, dict) or ("filings" if submissions else "facts") not in data:
            raise EquityError("provider_schema", "Unexpected SEC schema", 503)
        return data

    def ticker_map(self) -> dict[str, int]:
        if "@" not in self.settings.sec_user_agent:
            raise ValueError("Descriptive SEC User-Agent required")
        data = self.client.get_json(
            "sec",
            "https://www.sec.gov/files/company_tickers.json",
            headers={
                "User-Agent": self.settings.sec_user_agent,
                "Accept-Encoding": "gzip, deflate",
            },
            daily_limit=5000,
            spacing=0.4,
        )
        return {row["ticker"]: int(row["cik_str"]) for row in data.values()}

    def sec_history(self, name: str) -> dict[str, Any]:
        import re

        if (
            not re.fullmatch(r"CIK[0-9]{10}-submissions-[0-9]+\.json", name)
            or "@" not in self.settings.sec_user_agent
        ):
            raise ValueError("Verified SEC historical submission filename required")
        data = self.client.get_json(
            "sec",
            f"https://data.sec.gov/submissions/{name}",
            headers={
                "User-Agent": self.settings.sec_user_agent,
                "Accept-Encoding": "gzip, deflate",
            },
            daily_limit=5000,
            spacing=0.4,
        )
        if not isinstance(data, dict) or "accessionNumber" not in data:
            raise EquityError(
                "provider_schema", "Unexpected historical SEC submissions schema", 503
            )
        return data

    def finnhub(self, endpoint: str, params: dict[str, Any]) -> Any:
        allowed = {
            "stock/profile2",
            "quote",
            "stock/candle",
            "calendar/earnings",
            "stock/metric",
            "stock/earnings",
            "company-news",
        }
        if endpoint not in allowed:
            raise ValueError("Unsupported Finnhub endpoint")
        key = self.settings.finnhub_api_key.get_secret_value()
        if not key:
            raise ValueError("EQUITY_FINNHUB_API_KEY is required")
        return self.client.get_json(
            "finnhub",
            f"https://finnhub.io/api/v1/{endpoint}",
            params=params,
            headers={"X-Finnhub-Token": key},
            daily_limit=200,
            spacing=1.1,
        )

    def fred(self, endpoint: str, params: dict[str, Any]) -> dict[str, Any]:
        if endpoint not in {
            "series",
            "series/observations",
            "series/vintagedates",
            "series/release",
            "release/dates",
        }:
            raise ValueError("Unsupported FRED endpoint")
        key = self.settings.fred_api_key.get_secret_value()
        if not key:
            raise ValueError("EQUITY_FRED_API_KEY is required")
        data = self.client.get_json(
            "fred",
            f"https://api.stlouisfed.org/fred/{endpoint}",
            params={**params, "api_key": key, "file_type": "json"},
            daily_limit=500,
            spacing=0.6,
        )
        if not isinstance(data, dict) or "error_code" in data:
            raise EquityError(
                "provider_schema", "FRED endpoint returned an error or invalid schema", 503
            )
        return data

    def news(self, symbol: str, start: date, end: date) -> list[dict[str, Any]]:
        key = self.settings.finnhub_api_key.get_secret_value()
        if not key:
            raise ValueError("EQUITY_FINNHUB_API_KEY is required")
        data = self.client.get_json(
            "finnhub",
            "https://finnhub.io/api/v1/company-news",
            params={"symbol": symbol, "from": start.isoformat(), "to": end.isoformat()},
            headers={"X-Finnhub-Token": key},
            daily_limit=200,
            spacing=1.1,
        )
        if not isinstance(data, list):
            raise EquityError("provider_schema", "Unexpected news schema", 503)
        now = datetime.now(UTC)
        output = []
        for row in data:
            if not all(k in row for k in ("headline", "datetime", "url")):
                raise EquityError("provider_schema", "News item missing required fields", 503)
            url = canonical_url(row["url"])
            published = datetime.fromtimestamp(row["datetime"], UTC)
            if published > now:
                raise EquityError("provider_schema", "News timestamp is in the future", 503)
            output.append(
                {
                    "symbol": symbol,
                    "published_at": published,
                    "observed_at": now,
                    "available_at": max(published, now),
                    "headline": row["headline"],
                    "url": url,
                    "article_id": hashlib.sha256(f"{symbol}|{url}".encode()).hexdigest(),
                    "event_cluster_id": hashlib.sha256(
                        row["headline"].lower().strip().encode()
                    ).hexdigest(),
                    "source": "finnhub",
                    "availability_proxy": False,
                    "verification": "candidate",
                }
            )
        return output

    def macro(self, series: str, vintage: date) -> dict[str, Any]:
        key = self.settings.fred_api_key.get_secret_value()
        if not key:
            raise ValueError("EQUITY_FRED_API_KEY is required")
        data = self.client.get_json(
            "fred",
            "https://api.stlouisfed.org/fred/series/observations",
            params={
                "api_key": key,
                "series_id": series,
                "file_type": "json",
                "realtime_start": str(vintage),
                "realtime_end": str(vintage),
                "limit": 100000,
            },
            daily_limit=500,
            spacing=0.6,
        )
        if (
            not isinstance(data, dict)
            or "observations" not in data
            or int(data.get("count", 0)) > 100000
        ):
            raise EquityError("provider_schema", "Unexpected or paginated macro response", 503)
        return data

    def prices(self, symbol: str, start: date, end: date) -> pl.DataFrame:
        if symbol not in (*SYMBOLS, BENCHMARK):
            raise ValueError(
                "Live USD price ingestion is limited to the declared US watchlist; verify security/currency mapping before expansion"
            )
        # yfinance is unofficial and separate from fixed-host JSON clients. Explicit daily local quota.
        import time

        import yfinance as yf

        # Isolate anonymous provider cookies/timezone state in the ignored project state directory.
        yf.set_tz_cache_location(str(self.settings.state_dir / "yfinance-cache"))
        delay = Budget(self.settings.state_dir / "provider-budgets.sqlite").consume(
            "yahoo", 50, 1.5
        )
        time.sleep(delay)
        try:
            history = yf.Ticker(symbol).history(
                start=str(start), end=str(end), auto_adjust=False, actions=True, raise_errors=True
            )
        except Exception:
            raise EquityError("provider_network", "Yahoo history request failed", 503) from None
        if history.empty:
            raise EquityError("provider_empty", "Provider returned no prices", 503)
        columns = {
            "Open": "open",
            "High": "high",
            "Low": "low",
            "Close": "close",
            "Adj Close": "adj_close",
            "Volume": "volume",
            "Dividends": "dividend",
            "Stock Splits": "split",
        }
        if not set(columns).issubset(history.columns):
            raise EquityError("provider_schema", "Unexpected Yahoo history schema", 503)
        data = {new: history[old].to_list() for old, new in columns.items()}
        data.update(
            session=[t.date() for t in history.index],
            symbol=[symbol] * len(history),
            currency=["USD"] * len(history),
            observed_at=[datetime.now(UTC)] * len(history),
        )
        frame = pl.DataFrame(data).with_columns(pl.col("volume").cast(pl.Float64)).sort("session")
        if frame.filter(invalid_bars()).height or frame.unique(["session"]).height != frame.height:
            raise EquityError("invalid_prices", "Provider returned invalid or duplicate bars", 503)
        return frame
