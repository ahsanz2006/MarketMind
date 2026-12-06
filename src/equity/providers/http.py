import json
import random
import sqlite3
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

from equity.core.errors import EquityError

ALLOWED_HOSTS = {"data.sec.gov", "www.sec.gov", "finnhub.io", "api.stlouisfed.org"}


class Budget:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(path) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS quotas (provider TEXT PRIMARY KEY, day TEXT, calls INTEGER, next_at REAL)"
            )

    def consume(self, provider: str, daily_limit: int, spacing: float) -> float:
        now = time.time()
        day = datetime.now(UTC).date().isoformat()
        with sqlite3.connect(self.path, timeout=10, isolation_level=None) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT day,calls,next_at FROM quotas WHERE provider=?", (provider,)
            ).fetchone()
            count = row[1] if row and row[0] == day else 0
            if count >= daily_limit:
                db.rollback()
                raise EquityError(
                    "provider_quota", "Configured provider call budget exhausted", 503
                )
            scheduled = max(now, row[2] if row else now)
            if scheduled - now > 60:
                db.rollback()
                raise EquityError("provider_busy", "Provider queue exceeds bounded wait", 503)
            db.execute(
                "INSERT INTO quotas VALUES (?,?,?,?) ON CONFLICT(provider) DO UPDATE SET "
                "day=excluded.day,calls=excluded.calls,next_at=excluded.next_at",
                (provider, day, count + 1, scheduled + spacing),
            )
            db.commit()
        return scheduled - now


class ProviderClient:
    def __init__(self, budget: Budget, transport: httpx.BaseTransport | None = None) -> None:
        self.budget = budget
        self.transport = transport

    def get_json(
        self,
        provider: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        daily_limit: int = 200,
        spacing: float = 1.0,
    ) -> Any:
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.hostname not in ALLOWED_HOSTS or parsed.username:
            raise ValueError("Provider URL not allowlisted")
        with httpx.Client(timeout=30, follow_redirects=False, transport=self.transport) as client:
            for attempt in range(4):
                delay = self.budget.consume(provider, daily_limit, spacing)
                if delay:
                    time.sleep(delay)
                try:
                    with client.stream("GET", url, params=params, headers=headers) as response:
                        status = response.status_code
                        if status == 429 or status >= 500:
                            if attempt == 3:
                                raise EquityError(
                                    "provider_unavailable", "Provider retry budget exhausted", 503
                                )
                            retry = response.headers.get("Retry-After", "")
                            try:
                                wait = float(retry)
                            except ValueError:
                                try:
                                    wait = (
                                        parsedate_to_datetime(retry) - datetime.now(UTC)
                                    ).total_seconds()
                                except (ValueError, TypeError):
                                    wait = (2**attempt) + random.random()
                            if wait > 60:
                                raise EquityError(
                                    "provider_retry_later", "Provider requires a later retry", 503
                                )
                            time.sleep(max(0, wait))
                            continue
                        if status < 200 or status >= 300:
                            raise EquityError(
                                "provider_rejected", f"Provider returned HTTP {status}", 503
                            )
                        body = bytearray()
                        for chunk in response.iter_bytes():
                            body.extend(chunk)
                            if len(body) > 32 * 1024 * 1024:
                                raise EquityError(
                                    "provider_payload", "Provider payload exceeds 32 MiB", 503
                                )
                        try:
                            return json.loads(body)
                        except (ValueError, UnicodeError):
                            raise EquityError(
                                "provider_schema", "Provider returned invalid JSON", 503
                            ) from None
                except httpx.TransportError:
                    if attempt == 3:
                        raise EquityError(
                            "provider_network", "Provider network retries exhausted", 503
                        ) from None
                    time.sleep(2**attempt + random.random())
        raise EquityError("provider_unavailable", "Provider did not return data", 503)
