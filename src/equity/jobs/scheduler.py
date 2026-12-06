import json
import time
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

from filelock import FileLock
from sqlalchemy.orm import Session, sessionmaker

from equity.core.clock import completed_session
from equity.core.config import Settings
from equity.core.universe import BENCHMARK, SYMBOLS
from equity.data.storage import atomic_json
from equity.jobs.monitor import monitor
from equity.jobs.pipelines import (
    build_features,
    ingest_live_news,
    ingest_macro,
    ingest_sec,
    refresh_prices,
)
from equity.jobs.runner import run_job


def schedule_tick(
    settings: Settings,
    factory: sessionmaker[Session],
    tasks: dict[str, tuple[int, Callable[[], dict[str, Any]]]] | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """One synchronous single-host tick. No training or model approval occurs on a schedule."""
    instant = now or datetime.now(UTC)
    settings.state_dir.mkdir(parents=True, exist_ok=True)
    path = settings.state_dir / "schedule-state.json"
    wanted = list(SYMBOLS) + ([BENCHMARK])
    if tasks is None:

        def prices() -> dict[str, Any]:
            price_result = refresh_prices(settings, wanted, date(2010, 1, 1))
            feature_result = build_features(settings, wanted, date(2010, 1, 1))
            return {"prices": price_result, "features": feature_result}

        tasks = {"monitor": (3600, lambda: monitor(settings, factory))}
        # Price refresh only once per completed-session identity after success, hourly retry on failure.
        state = json.loads(path.read_text()) if path.exists() else {}
        if state.get("price_session") != str(completed_session(instant)):
            tasks["prices"] = (3600, prices)
        if settings.finnhub_api_key.get_secret_value():
            # 20 tickers every three hours: <=160 calls/day, below our configured 200-call budget.
            tasks["news"] = (
                10800,
                lambda: ingest_live_news(
                    settings, list(SYMBOLS), instant.date() - timedelta(days=2), instant.date()
                ),
            )
        if "@" in settings.sec_user_agent:
            tasks["sec"] = (86400, lambda: ingest_sec(settings, list(SYMBOLS)))
        if settings.fred_api_key.get_secret_value():
            tasks["macro"] = (
                86400,
                lambda: ingest_macro(
                    settings, ["CPIAUCSL", "UNRATE", "DGS10", "DFF"], instant.date()
                ),
            )
    results: dict[str, Any] = {}
    with FileLock(str(settings.state_dir / "scheduler.lock"), timeout=0):
        state = json.loads(path.read_text()) if path.exists() else {}
        for name, (seconds, work) in tasks.items():
            last = state.get(name, {}).get("attempt_at")
            if last and (instant - datetime.fromisoformat(last)).total_seconds() < seconds:
                continue
            state[name] = {"attempt_at": instant.isoformat(), "status": "running"}
            atomic_json(path, state)
            try:
                result = run_job(name, work, factory, settings.state_dir)
            except Exception as exc:
                results[name] = {"status": "failed", "error_type": type(exc).__name__}
            else:
                results[name] = {"status": "succeeded", "result": result}
                if name == "prices":
                    state["price_session"] = str(completed_session(instant))
            state[name].update(status=results[name]["status"])
            atomic_json(path, state)
    return results


def worker(
    settings: Settings, factory: sessionmaker[Session], once: bool = False, interval: int = 60
) -> None:
    if not 10 <= interval <= 3600:
        raise ValueError("Worker interval must be 10–3600 seconds")
    while True:
        schedule_tick(settings, factory)
        if once:
            return
        # Bounded sleeps preserve responsiveness to shutdown/interrupts.
        for _ in range(interval):
            time.sleep(1)
