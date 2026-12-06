import hashlib
import json
import logging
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
log = logging.getLogger(__name__)


class Budget:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(path) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS quotas (provider TEXT PRIMARY KEY, day TEXT, calls INTEGER, next_at REAL)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS http_cache (key TEXT PRIMARY KEY, expires REAL, payload TEXT)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS circuits (key TEXT PRIMARY KEY, failures INTEGER, retry_at REAL)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS provider_metrics (provider TEXT, outcome TEXT, calls INTEGER NOT NULL, PRIMARY KEY(provider,outcome))"
            )

    def cached(self, key: str) -> Any | None:
        with sqlite3.connect(self.path) as db:
            row = db.execute(
                "SELECT payload FROM http_cache WHERE key=? AND expires>?", (key, time.time())
            ).fetchone()
        return json.loads(row[0]) if row else None

    def cache(self, key: str, payload: Any, seconds: int) -> None:
        with sqlite3.connect(self.path) as db:
            db.execute(
                "INSERT OR REPLACE INTO http_cache VALUES (?,?,?)",
                (key, time.time() + seconds, json.dumps(payload, allow_nan=False)),
            )

    def circuit(
        self, key: str, failed: bool | None = None, seconds: int = 300, permanent: bool = False
    ) -> None:
        with sqlite3.connect(self.path) as db:
            row = db.execute(
                "SELECT failures,retry_at FROM circuits WHERE key=?", (key,)
            ).fetchone()
            if failed is None:
                if row and row[1] > time.time():
                    raise EquityError(
                        "provider_circuit_open",
                        "Provider endpoint cooling down after failures",
                        503,
                    )
            elif failed:
                failures = (row[0] if row else 0) + 1
                retry_at = time.time() + seconds if permanent or failures >= 3 else 0
                db.execute(
                    "INSERT OR REPLACE INTO circuits VALUES (?,?,?)", (key, failures, retry_at)
                )
            else:
                db.execute("DELETE FROM circuits WHERE key=?", (key,))

    def metric(self, provider: str, outcome: str) -> None:
        with sqlite3.connect(self.path) as db:
            db.execute(
                "INSERT INTO provider_metrics VALUES (?,?,1) ON CONFLICT(provider,outcome) DO UPDATE SET calls=calls+1",
                (provider, outcome),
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
    def __init__(
        self,
        budget: Budget,
        transport: httpx.BaseTransport | None = None,
        *,
        timeout: float = 30,
        cache_seconds: int = 0,
        circuit_seconds: int = 300,
    ) -> None:
        self.budget = budget
        self.transport = transport
        self.timeout = timeout
        self.cache_seconds = cache_seconds
        self.circuit_seconds = circuit_seconds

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
        # Credentials/contact participate only in an irreversible identity digest, never stored URLs.
        key = hashlib.sha256(
            json.dumps([provider, url, params, headers], sort_keys=True).encode()
        ).hexdigest()
        if self.cache_seconds:
            cached = self.budget.cached(key)
            if cached is not None:
                self.budget.metric(provider, "cache_hit")
                return cached
        self.budget.circuit(key)
        with httpx.Client(
            timeout=self.timeout, follow_redirects=False, transport=self.transport
        ) as client:
            for attempt in range(4):
                delay = self.budget.consume(provider, daily_limit, spacing)
                if delay:
                    time.sleep(delay)
                try:
                    with client.stream("GET", url, params=params, headers=headers) as response:
                        status = response.status_code
                        self.budget.metric(provider, f"http_{status}")
                        if status == 429 or status >= 500:
                            if attempt == 3:
                                self.budget.circuit(key, True, self.circuit_seconds)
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
                            self.budget.circuit(
                                key, True, self.circuit_seconds, permanent=status in (401, 403)
                            )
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
                            payload = json.loads(body)
                            self.budget.circuit(key, False)
                            if self.cache_seconds:
                                self.budget.cache(key, payload, self.cache_seconds)
                            log.info("provider_response_accepted")
                            return payload
                        except (ValueError, UnicodeError):
                            raise EquityError(
                                "provider_schema", "Provider returned invalid JSON", 503
                            ) from None
                except httpx.TransportError:
                    self.budget.metric(provider, "transport_failure")
                    if attempt == 3:
                        self.budget.circuit(key, True, self.circuit_seconds)
                        raise EquityError(
                            "provider_network", "Provider network retries exhausted", 503
                        ) from None
                    time.sleep(2**attempt + random.random())
        raise EquityError("provider_unavailable", "Provider did not return data", 503)
