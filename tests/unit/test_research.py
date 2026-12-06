from dataclasses import replace
from datetime import date

import numpy as np
import polars as pl
import pytest

from equity.core.errors import EquityError
from equity.domain.policy import Action, Evidence, decide
from equity.ml.backtest import cohorts, daily_simulation
from equity.ml.events import event_study
from equity.ml.features import build_panel
from equity.ml.news import FinBert, candidates, canonical_url
from equity.ml.registry import Registry
from equity.ml.training import fit_market, infer
from equity.ml.validation import block_bootstrap_mean, conformal_radius, walk_forward


def test_policy_fails_closed():
    complete = Evidence(
        fresh=True,
        model_approved=True,
        coverage_ok=True,
        probability_positive_absolute=0.7,
        expected_absolute=0.04,
        expected_excess=0.02,
        probability_downside=0.1,
        valuation_ok=True,
    )
    assert decide(complete).action == Action.BUY
    for change in (
        {"fresh": False},
        {"model_approved": False},
        {"coverage_ok": False},
        {"expected_absolute": None},
        {"valuation_ok": None},
        {"expected_absolute": float("nan")},
    ):
        assert decide(replace(complete, **change)).action == Action.WAIT
    assert (
        decide(
            replace(
                complete,
                owns_stock=True,
                confirmed_thesis_break=True,
                sources=("https://example.com",),
            )
        ).action
        == Action.SELL
    )


def test_news_rules_are_candidates_not_facts(tmp_path):
    result = candidates("Synthetic issuer denies rumor CEO may resign", "SYN")
    assert result[0]["uncertain_language"] and result[0]["verification"] == "candidate"
    assert result[0]["entity_verified"] is False
    assert (
        canonical_url("https://EXAMPLE.com/a/?utm_source=x&b=2#fragment")
        == "https://example.com/a?b=2"
    )
    with pytest.raises(ValueError):
        canonical_url("file:///etc/passwd")
    with pytest.raises(ValueError):
        FinBert("main", tmp_path / "cache")


def test_market_pipeline_and_artifact_integrity(synthetic_bars, tmp_path):
    panel = build_panel(synthetic_bars)
    registry = Registry(tmp_path)
    model_id, report, scored = fit_market(panel, date(2019, 1, 1), date(2021, 1, 1), registry)
    artifact, manifest = registry.load(model_id)
    assert not artifact["approved"] and not manifest["approved"]
    assert report["development_folds"]
    assert 0 <= report["metrics"]["target"]["brier"] <= 1
    assert "downside_target" in report["metrics"]
    latest = panel.filter(pl.col("session") == panel["session"].max())
    out = infer(artifact, latest)
    assert out.height == 2 and out["action"].to_list() == ["WAIT", "WAIT"]
    curve = cohorts(scored)
    assert curve.height > 1
    assert (curve["signal_date"].slice(1) > curve["exit_date"].slice(0, len(curve) - 1)).all()
    daily, metrics = daily_simulation(scored, synthetic_bars, top_k=1)
    assert daily.height > 50 and metrics["metrics"]["max_drawdown"] <= 0
    (tmp_path / model_id / "model.joblib").write_bytes(b"corrupt")
    with pytest.raises(EquityError, match="checksum"):
        registry.load(model_id)


def test_event_beta_uses_only_pre_event():
    rng = np.random.default_rng(9)
    market = rng.normal(0, 0.01, 200)
    stock = 0.001 + 1.5 * market
    original = event_study(stock, market, 150)
    stock[150:] += 0.02
    changed = event_study(stock, market, 150)
    assert changed["beta"] == pytest.approx(original["beta"])
    assert changed["car"]["5"] == pytest.approx(0.1)


def test_interval_and_blocked_uncertainty():
    y = np.arange(100, dtype=float)
    assert conformal_radius(y, y + 1) == 1
    lo, hi = block_bootstrap_mean(np.zeros(100), draws=20)
    assert lo == hi == 0
    with pytest.raises(ValueError):
        conformal_radius(np.ones(5), np.zeros(5))


def test_holdout_cannot_enter_development(synthetic_bars):
    panel = build_panel(synthetic_bars)
    with pytest.raises(ValueError):
        list(walk_forward(panel, [date(2020, 1, 1), date(2022, 1, 1)], date(2021, 1, 1)))


def test_event_study_registry_preserves_provenance(synthetic_bars, tmp_path):
    from datetime import UTC, datetime

    from equity.core.config import Settings
    from equity.data.storage import SnapshotStore
    from equity.jobs.research import study_event

    settings = Settings(data_dir=tmp_path / "Data", state_dir=tmp_path / "state")
    store = SnapshotStore(settings.data_dir / "curated")
    with store.writer("bars", {"source": "synthetic fixture"}) as stage:
        for symbol in ("SYN", "SPY"):
            synthetic_bars.filter(pl.col("symbol") == symbol).write_parquet(
                stage / f"{symbol}.parquet"
            )
    instant = datetime(2020, 1, 15, 15, tzinfo=UTC)
    result = study_event(settings, "SYN", instant, "https://example.invalid/synthetic-event")
    assert result["verification"] == "operator_supplied_not_independently_verified"
    assert result["source_snapshot"] == store.current("bars").name
    assert all(np.isfinite(result[f"car_{n}"]) for n in (1, 3, 5))
    study_event(settings, "SYN", instant, "https://example.invalid/synthetic-event")
    assert pl.read_parquet(store.current("event_studies") / "studies.parquet").height == 1
