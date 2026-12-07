# ruff: noqa: E402
import json
import os
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated

# Set before numerical libraries initialize. Users can choose tighter settings.
for variable in (
    "POLARS_MAX_THREADS",
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
):
    os.environ.setdefault(variable, "2")

import polars as pl
import typer

from equity.core.config import get_settings
from equity.core.logging import configure_logging
from equity.core.resources import heavy_work
from equity.core.universe import BENCHMARK, SYMBOLS
from equity.data.news import import_news, profile_news
from equity.data.prices import archive_members, import_prices, profile_prices
from equity.data.storage import SnapshotStore, atomic_json
from equity.jobs.pipelines import (
    build_features,
    ingest_live_news,
    ingest_macro,
    ingest_sec,
    predict,
    refresh_prices,
)
from equity.jobs.runner import run_job
from equity.ml.backtest import cohorts, daily_simulation
from equity.ml.features import scan_bars
from equity.ml.registry import Registry
from equity.ml.training import fit_market
from equity.services.db import make_engine, sessions_for

app = typer.Typer(
    no_args_is_help=True,
    pretty_exceptions_show_locals=False,
    help="Local equity research; no brokerage or live execution",
)


def output(value: object) -> None:
    typer.echo(json.dumps(value, default=str, indent=2))


def selected(value: str) -> list[str]:
    symbols = sorted(set(s.strip().upper() for s in value.split(",") if s.strip()))
    import re

    if not symbols or any(not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,15}", s) for s in symbols):
        raise typer.BadParameter("Provide comma-separated canonical ticker symbols")
    return symbols


@app.command("shadow-research")
def shadow_research() -> None:
    from equity.jobs.shadow import shadow_tick

    settings = get_settings()
    engine = make_engine(settings.database_url.get_secret_value())
    try:
        factory = sessions_for(engine)
        output(
            run_job(
                "prospective_shadow",
                lambda: shadow_tick(settings, factory),
                factory,
                settings.state_dir,
            )
        )
    finally:
        engine.dispose()


@app.command("backup-database")
def backup_database(
    container: str,
    key_file: Path = Path("var/backup-keys/local.key"),
    destination: Path = Path("var/backups"),
) -> None:
    from equity.services.backup import backup

    output({"encrypted_archive": str(backup(get_settings(), container, key_file, destination))})


@app.command("restore-database")
def restore_database(
    container: str, archive: Path, database: str, key_file: Path = Path("var/backup-keys/local.key")
) -> None:
    from equity.services.backup import restore

    restore(get_settings(), container, archive, key_file, database)
    output({"database": database, "verified": True, "existing_database_overwritten": False})


@app.command("retry-job")
def retry_failed_job(name: str) -> None:
    from sqlalchemy import select

    from equity.services.db import JobRun

    engine = make_engine(get_settings().database_url.get_secret_value())
    try:
        with sessions_for(engine).begin() as session:
            row = session.scalar(
                select(JobRun)
                .where(JobRun.name == name)
                .order_by(JobRun.started_at.desc())
                .limit(1)
                .with_for_update()
            )
            if row is None or row.status != "dead_letter":
                raise typer.BadParameter("Latest job must be dead_letter")
            row.detail = {**row.detail, "operator_retry_requested_at": str(datetime.now(UTC))}
            row.status = "retry_requested"
        output({"job": name, "retry_requested": True})
    finally:
        engine.dispose()


@app.command("create-user")
def create_user(username: str, admin: bool = False, password_stdin: bool = False) -> None:
    """Trusted operator bootstrap; password is read privately, never from command arguments."""
    import getpass
    import sys

    from pydantic import SecretStr

    from equity.services.auth import AccountOut, Credentials, create_account

    password = (
        sys.stdin.readline().rstrip("\n")
        if password_stdin
        else getpass.getpass("Password (12+ characters): ")
    )
    settings = get_settings()
    engine = make_engine(settings.database_url.get_secret_value())
    try:
        with sessions_for(engine)() as session:
            account = create_account(
                session, Credentials(username=username, password=SecretStr(password)), admin
            )
            output(AccountOut.model_validate(account).model_dump(mode="json"))
    finally:
        engine.dispose()


@app.command()
@heavy_work
def profile() -> None:
    """Profile every raw record, preserving originals; disk spill enabled."""
    settings = get_settings()
    for name, result in (
        ("prices", profile_prices(settings.data_dir / "raw/stock_prices/full_history.zip")),
        ("news", profile_news(settings.data_dir / "raw/news/All_external.csv", settings)),
    ):
        atomic_json(Path(f"docs/reports/{name}-profile.json"), result)
        output({k: v for k, v in result.items() if k != "tickers"})


@app.command("import-prices")
@heavy_work
def import_prices_command(symbols: str, allow_missing: bool = False) -> None:
    """Normalize explicitly selected archive members, quarantine invalid rows."""
    settings = get_settings()
    path = settings.data_dir / "raw/stock_prices/full_history.zip"
    wanted = selected(symbols)
    present = {Path(p).stem.upper() for p in archive_members(path)}
    missing = sorted(set(wanted) - present)
    if missing and not allow_missing:
        raise typer.BadParameter(f"Missing archive symbols: {missing}")
    output(
        {
            "missing": missing,
            **import_prices(
                path, sorted(set(wanted) & present), SnapshotStore(settings.data_dir / "curated")
            ),
        }
    )


@app.command("import-news")
@heavy_work
def import_news_command(symbols: str, start: str = "2015-01-01", end: str = "2021-01-01") -> None:
    settings = get_settings()
    if date.fromisoformat(start) >= date.fromisoformat(end):
        raise typer.BadParameter("Start must precede exclusive end")
    output(
        import_news(
            settings.data_dir / "raw/news/All_external.csv",
            selected(symbols),
            start,
            end,
            SnapshotStore(settings.data_dir / "curated"),
            settings,
        )
    )


@app.command()
@heavy_work
def features(symbols: str, start: str = "2010-01-01", horizon: int = 21) -> None:
    output(build_features(get_settings(), selected(symbols), date.fromisoformat(start), horizon))


@app.command()
@heavy_work
def train(
    calibration_start: str = "2019-01-01", test_start: str = "2021-01-01", engine: str = "hist"
) -> None:
    settings = get_settings()
    store = SnapshotStore(settings.data_dir / "curated")
    path = store.current("features", verify=True)
    metadata = json.loads((path / "manifest.json").read_text())
    lazy = pl.scan_parquet(str(path / "*.parquet"))
    if lazy.select(pl.len()).collect().item() > settings.max_train_rows:
        raise typer.BadParameter("Feature panel exceeds memory budget")
    model_id, report, _ = fit_market(
        lazy.collect(engine="streaming"),
        date.fromisoformat(calibration_start),
        date.fromisoformat(test_start),
        Registry(settings.data_dir / "models"),
        engine=engine,
        max_rows=settings.max_train_rows,
        horizon=metadata["metadata"]["horizon_sessions"],
        source_manifest=path.name,
    )
    output(
        {
            "model_id": model_id,
            "rows": report["rows"],
            "metrics": report["metrics"],
            "approved": False,
        }
    )


@app.command()
@heavy_work
def backtest(model_id: str, top_k: int = 5, cost_bps: float = 20) -> None:
    settings = get_settings()
    registry = Registry(settings.data_dir / "models")
    artifact, model_manifest = registry.load(model_id)
    path = registry.root / model_id
    pred = pl.read_parquet(path / "holdout.parquet")
    store = SnapshotStore(settings.data_dir / "curated")
    features_path = store.resolve("features", model_manifest["snapshot"], verify=True)
    feature_manifest = json.loads((features_path / "manifest.json").read_text())
    bars_path = store.resolve("bars", feature_manifest["metadata"]["bars_snapshot"], verify=True)
    bars = (
        scan_bars(bars_path)
        .filter(pl.col("session") >= pred["session"].min())
        .collect(engine="streaming")
    )
    result = cohorts(pred, top_k, cost_bps)
    result.write_parquet(path / "cohorts.parquet")
    report: dict = {
        "model_id": model_id,
        "cohorts": result.height,
        "final_cohort_equity": result["equity"][-1],
        "final_cohort_benchmark": result["benchmark"][-1],
        "cohort_drawdown": result["cohort_drawdown"].min(),
        "strategies": {},
    }
    # Momentum baseline uses only the same historical decision rows and retained ret_21 feature.
    momentum = pl.read_parquet(features_path / "panel.parquet").select(
        "symbol", "session", "ret_21"
    )
    pred = pred.join(momentum, on=["symbol", "session"], how="left")
    for strategy in ("model", "equal_weight", "momentum", "cash"):
        curve, metrics = daily_simulation(
            pred, bars, top_k, cost_bps, artifact["horizon"], strategy
        )
        curve.write_parquet(path / f"daily-{strategy}.parquet")
        report["strategies"][strategy] = metrics
    atomic_json(path / "backtest.json", report)
    output(report)


@app.command("predict")
@heavy_work
def predict_command(model_id: str) -> None:
    output(predict(get_settings(), model_id))


@app.command("refresh")
def refresh_command(
    start: str = "2010-01-01", symbols: str = ",".join((*SYMBOLS, BENCHMARK))
) -> None:
    settings = get_settings()
    factory = sessions_for(make_engine(settings.database_url.get_secret_value()))

    def work() -> dict:
        wanted = selected(symbols)
        prices = refresh_prices(settings, wanted, date.fromisoformat(start))
        panel = build_features(settings, wanted, date.fromisoformat(start))
        return {"prices": prices, "features": panel}

    output(run_job("refresh", work, factory, settings.state_dir))


@app.command("ingest-sec")
@heavy_work
def sec_command(symbols: str) -> None:
    output(ingest_sec(get_settings(), selected(symbols)))


@app.command("ingest-macro")
@heavy_work
def macro_command(series: str, vintage: Annotated[str, typer.Option()]) -> None:
    output(ingest_macro(get_settings(), selected(series), date.fromisoformat(vintage)))


@app.command("ingest-news")
@heavy_work
def live_news_command(
    symbols: str, start: Annotated[str, typer.Option()], end: Annotated[str, typer.Option()]
) -> None:
    output(
        ingest_live_news(
            get_settings(), selected(symbols), date.fromisoformat(start), date.fromisoformat(end)
        )
    )


@app.command("export-openapi")
def export_openapi(path: Annotated[Path, typer.Option()] = Path("contracts/openapi.json")) -> None:
    from equity.api.app import create_app

    atomic_json(path, create_app().openapi())
    output({"path": path})


@app.command("score-news")
@heavy_work
def score_news_command(allow_download: bool = False, max_articles: int | None = None) -> None:
    from equity.jobs.news_scoring import score_news

    if max_articles is not None and max_articles < 1:
        raise typer.BadParameter("max-articles must be positive")
    output(score_news(get_settings(), allow_download, max_articles))


@app.command("enhance-features")
@heavy_work
def enhance_features(financials: bool = True, macro: bool = False, news: bool = False) -> None:
    from equity.ml.multimodal import add_financials, add_macro, add_news

    settings = get_settings()
    store = SnapshotStore(settings.data_dir / "curated")
    source = store.current("features", verify=True)
    panel = pl.read_parquet(source / "panel.parquet")
    metadata = json.loads((source / "manifest.json").read_text())["metadata"]
    for dataset, enabled, apply in (
        ("fundamentals", financials, add_financials),
        ("macro", macro, add_macro),
        ("scored_news", news, add_news),
    ):
        if enabled:
            path = store.current(dataset, verify=True)
            lazy = pl.scan_parquet(str(path / "**/*.parquet"), hive_partitioning=False)
            if lazy.select(pl.len()).collect().item() > settings.max_train_rows:
                raise typer.BadParameter("Enhanced source exceeds bounded panel budget")
            panel = apply(panel, lazy.collect(engine="streaming"))
            metadata[dataset + "_snapshot"] = path.name
    with store.writer("enhanced_features", metadata) as stage:
        panel.write_parquet(stage / "panel.parquet")
    output({"rows": panel.height, "columns": panel.columns})


@app.command("ablation")
@heavy_work
def ablation_command(
    groups_file: Path,
    calibration_start: Annotated[str, typer.Option()],
    test_start: Annotated[str, typer.Option()],
) -> None:
    from equity.ml.training import ablate

    settings = get_settings()
    store = SnapshotStore(settings.data_dir / "curated")
    path = store.current("enhanced_features", verify=True)
    lazy = pl.scan_parquet(str(path / "panel.parquet"))
    if lazy.select(pl.len()).collect().item() > settings.max_train_rows:
        raise typer.BadParameter("Ablation panel exceeds row budget")
    groups = json.loads(groups_file.read_text())
    result = ablate(
        lazy.collect(),
        groups,
        date.fromisoformat(calibration_start),
        date.fromisoformat(test_start),
        Registry(settings.data_dir / "models"),
        source_manifest=path.name,
    )
    atomic_json(Path("docs/reports/ablation.json"), result)
    output(result)


@app.command("train-earnings")
@heavy_work
def earnings_command(
    quarters: Path, metric: str, feature_columns: str, calibration_start: str, test_start: str
) -> None:
    from equity.ml.earnings import fit_earnings, quarterly_targets

    settings = get_settings()
    lazy = pl.scan_parquet(quarters)
    if lazy.select(pl.len()).collect().item() > settings.max_train_rows:
        raise typer.BadParameter("Quarterly modeling table exceeds row budget")
    panel = quarterly_targets(lazy.collect(), metric)
    model_id, report = fit_earnings(
        panel,
        metric,
        feature_columns.split(","),
        date.fromisoformat(calibration_start),
        date.fromisoformat(test_start),
        Registry(settings.data_dir / "models"),
    )
    output({"model_id": model_id, **report})


@app.command("monitor")
def monitor_command() -> None:
    from equity.jobs.monitor import monitor

    settings = get_settings()
    factory = sessions_for(make_engine(settings.database_url.get_secret_value()))
    output(run_job("monitor", lambda: monitor(settings, factory), factory, settings.state_dir))


@app.command("worker")
def worker_command(once: bool = False, interval: int = 60) -> None:
    from equity.jobs.scheduler import worker

    settings = get_settings()
    factory = sessions_for(make_engine(settings.database_url.get_secret_value()))
    worker(settings, factory, once, interval)


@app.command("forecast-earnings")
@heavy_work
def forecast_earnings_command(model_id: str, quarters: Path, as_of: str | None = None) -> None:
    from equity.jobs.research import forecast_earnings

    cutoff = datetime.fromisoformat(as_of) if as_of else datetime.now(UTC)
    output(forecast_earnings(get_settings(), model_id, quarters, cutoff))


@app.command("event-study")
@heavy_work
def event_study_command(
    symbol: str,
    event_at: Annotated[str, typer.Option()],
    source_url: Annotated[str, typer.Option()],
) -> None:
    from equity.jobs.research import study_event

    ticker = selected(symbol)
    if len(ticker) != 1:
        raise typer.BadParameter("Exactly one event issuer required")
    output(study_event(get_settings(), ticker[0], datetime.fromisoformat(event_at), source_url))


@app.callback()
def init() -> None:
    configure_logging()


if __name__ == "__main__":
    app()
