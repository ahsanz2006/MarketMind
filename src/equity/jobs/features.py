"""Versioned technical/financial/macro panels with an explicitly separate retrospective NLP mode."""

import json
from datetime import date
from pathlib import Path
from typing import Any

import polars as pl

from equity.core.config import Settings
from equity.data.financials import FINANCIAL_INDICATORS
from equity.data.macro import join_macro
from equity.data.storage import SnapshotStore, atomic_json, sha256
from equity.ml.features import scan_bars, temporal_join
from equity.ml.intelligence import news_features
from equity.ml.technical import advanced_panel, feature_manifest


def build_intelligence_features(
    settings: Settings, horizon: int, retrospective_news: bool = False
) -> dict[str, Any]:
    store = SnapshotStore(settings.data_dir / "curated")
    bars_source = store.current("bars", verify=True)
    bars_lazy = scan_bars(bars_source).filter(pl.col("session") >= date(2010, 1, 1))
    if bars_lazy.select(pl.len()).collect().item() > settings.max_train_rows:
        raise ValueError("Price panel exceeds bounded row budget")
    bars = bars_lazy.collect(engine="streaming")
    panel = advanced_panel(bars, horizon)
    financial_source = store.current("financial_indicators", verify=True)
    financial = pl.scan_parquet(str(financial_source / "*.parquet")).collect(engine="streaming")
    panel = temporal_join(panel, financial, [*FINANCIAL_INDICATORS, "financial_period_end"])
    panel = panel.with_columns(
        [
            pl.when(
                (pl.col("cutoff_at").dt.date() - pl.col("financial_period_end")).dt.total_days()
                <= 200
            )
            .then(pl.col(name))
            .otherwise(None)
            .alias(name)
            for name in FINANCIAL_INDICATORS
        ]
    )
    macro_source = store.current("macro_releases", verify=True)
    macro_metadata = json.loads((macro_source / "manifest.json").read_text())["metadata"]
    # Legacy v2 data had VIX temporal quarantine; newly collected snapshots carry explicit status.
    blocked = macro_metadata.get("blocked_series", ["VIXCLS"])
    supported = [
        file.stem for file in sorted(macro_source.glob("*.parquet")) if file.stem not in blocked
    ]
    macro = pl.concat([pl.read_parquet(macro_source / f"{name}.parquet") for name in supported])
    panel = join_macro(panel, macro)
    metadata = {
        "bars_snapshot": bars_source.name,
        "financial_indicators_snapshot": financial_source.name,
        "macro_releases_snapshot": macro_source.name,
        "horizon_sessions": horizon,
        "feature_version": "intelligence-v2",
        "financial_age_limit_days": 200,
        "macro_series": supported,
        "retrospective_nlp": retrospective_news,
        "survivor_selected": True,
        "historical_price_vintages_verified": False,
        "policy_approved": False,
    }
    if retrospective_news:
        news_source = store.current("news_intelligence", verify=True)
        news = (
            pl.scan_parquet(str(news_source / "*.parquet"))
            .filter(pl.col("published_at") < date(2021, 1, 1))
            .collect(engine="streaming")
        )
        panel = panel.filter(pl.col("session").is_between(date(2015, 1, 1), date(2020, 12, 31)))
        panel = news_features(panel, news, retrospective=True)
        metadata["news_intelligence_snapshot"] = news_source.name
        metadata["historically_deployable"] = False
    dataset = f"features_v2_{horizon}" + ("_retrospective" if retrospective_news else "")
    with store.writer(dataset, metadata) as stage:
        panel.write_parquet(stage / "panel.parquet", compression="zstd")
    result = {
        **metadata,
        "dataset": dataset,
        "snapshot": store.current(dataset).name,
        "rows": panel.height,
        "columns": panel.columns,
        "first_session": panel["session"].min(),
        "last_session": panel["session"].max(),
    }
    atomic_json(Path(f"docs/reports/{dataset}.json"), result)
    atomic_json(
        Path("docs/reports/feature-definitions-v2.json"),
        {
            **feature_manifest(),
            "financial_indicators": FINANCIAL_INDICATORS,
            "macro_series": supported,
            "source_code_sha256": sha256(Path(__file__)),
            "news": "1/7/21 calendar-day observed-cluster summaries, retrospective mode separately labeled and never promoted",
        },
    )
    return result
