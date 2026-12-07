import json
import signal
import threading
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

from filelock import FileLock
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from equity.core.clock import completed_session
from equity.core.config import Settings
from equity.core.errors import EquityError
from equity.core.universe import BENCHMARK, SYMBOLS
from equity.data.storage import atomic_json
from equity.jobs.monitor import monitor
from equity.jobs.pipelines import (
    build_features,
    ingest_live_news,
    refresh_prices,
)
from equity.jobs.runner import run_job
from equity.services.db import EXPECTED_SCHEMA_REVISION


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

        from equity.jobs.forecasts import candidate_forecasts
        from equity.jobs.intelligence import collect_statements
        from equity.jobs.macro import collect_macro
        from equity.jobs.maintenance import (
            reconcile_statements,
            refresh_intelligence_features,
            valuation_tick,
        )
        from equity.jobs.profiles import collect_profiles

        def statements() -> dict[str, Any]:
            result = collect_statements(settings, list(SYMBOLS))
            return {"collection": result, "reconciliation": reconcile_statements(settings)}

        tasks = {
            "monitor": (3600, lambda: monitor(settings, factory)),
            "valuations": (3600, lambda: valuation_tick(settings, factory)),
        }
        candidate_selection = settings.state_dir / "candidate-selection.json"
        if candidate_selection.exists():
            tasks["candidate_predictions"] = (
                3600,
                lambda: candidate_forecasts(settings, json.loads(candidate_selection.read_text())),
            )
        # Price refresh only once per completed-session identity after success, hourly retry on failure.
        state = json.loads(path.read_text()) if path.exists() else {}
        if settings.provider_jobs_enabled and state.get("price_session") != str(
            completed_session(instant)
        ):
            tasks["prices"] = (3600, prices)
        if settings.provider_jobs_enabled and settings.finnhub_api_key.get_secret_value():
            # 20 tickers every three hours: <=160 calls/day, below our configured 200-call budget.
            def news() -> dict[str, Any]:
                from importlib.util import find_spec

                if settings.finbert_revision and find_spec("transformers") is not None:
                    from equity.jobs.news_intelligence import news_intelligence

                    return news_intelligence(
                        settings, list(SYMBOLS), instant.date() - timedelta(days=2), instant.date()
                    )
                result = ingest_live_news(
                    settings, list(SYMBOLS), instant.date() - timedelta(days=2), instant.date()
                )
                return {
                    **result,
                    "nlp_status": "unavailable; install trusted optional NLP runtime and pin revision",
                }

            tasks["news"] = (10800, news)
        if settings.provider_jobs_enabled and "@" in settings.sec_user_agent:
            tasks["statements"] = (86400, statements)
        if settings.provider_jobs_enabled and settings.finnhub_api_key.get_secret_value():
            tasks["profiles"] = (604800, lambda: collect_profiles(settings, list(SYMBOLS)))
        if settings.provider_jobs_enabled and settings.fred_api_key.get_secret_value():
            tasks["macro"] = (
                86400,
                lambda: collect_macro(settings),
            )
        if settings.provider_jobs_enabled:
            tasks["intelligence_features"] = (
                86400,
                lambda: refresh_intelligence_features(settings),
            )
        if settings.candidate_retraining_enabled:
            from equity.jobs.maintenance import retrain_candidate_development

            tasks["candidate_retraining"] = (
                2592000,
                lambda: retrain_candidate_development(settings),
            )
        if (settings.state_dir / "candidate-selection-v3.json").exists():
            from equity.jobs.shadow import shadow_tick

            tasks["prospective_shadow"] = (3600, lambda: shadow_tick(settings, factory))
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
    try:
        with factory() as session:
            revision = session.scalar(text("SELECT version_num FROM alembic_version"))
    except SQLAlchemyError:
        raise EquityError(
            "migrations_required", "Apply database migrations before starting the worker", 503
        ) from None
    if revision != EXPECTED_SCHEMA_REVISION:
        raise EquityError(
            "migrations_required", "Apply database migrations before starting the worker", 503
        )
    stopped = threading.Event()

    def stop(signum: int, frame: Any) -> None:
        stopped.set()

    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
    while not stopped.is_set():
        result = schedule_tick(settings, factory)
        atomic_json(
            settings.state_dir / "worker-heartbeat.json",
            {
                "at": datetime.now(UTC),
                "status": "idle",
                "last_tick": {name: value["status"] for name, value in result.items()},
            },
        )
        if once:
            return
        # Bounded sleeps preserve responsiveness to shutdown/interrupts.
        stopped.wait(interval)
