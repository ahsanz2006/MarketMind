from typing import Any

import numpy as np
import polars as pl
from scipy.stats import spearmanr

from equity.ml.validation import block_bootstrap_mean


def evaluate_holdout(
    scored: pl.DataFrame, truth: pl.DataFrame, train_positive_rate: float, top_k: int = 5
) -> dict[str, Any]:
    rows = scored.join(
        truth.select("symbol", "session", "target"), on=["symbol", "session"], how="inner"
    )
    if rows.height != scored.height:
        raise ValueError("Evaluation truth coverage mismatch")
    daily = []
    ranking = []
    for day in sorted(rows["session"].unique().to_list()):
        frame = rows.filter(pl.col("session") == day)
        y, p = frame["target"].to_numpy(), frame["p_target"].to_numpy()
        error = (y - p) ** 2 - (y - train_positive_rate) ** 2
        mae_delta = np.abs(
            frame["excess_return"].to_numpy() - frame["expected_excess_return"].to_numpy()
        ) - np.abs(frame["excess_return"].to_numpy())
        daily.append(
            {
                "session": day,
                "brier_delta_vs_train_prior": float(error.mean()),
                "mae_delta_vs_zero": float(mae_delta.mean()),
            }
        )
        selected = frame.sort(["p_target", "symbol"], descending=[True, False]).head(top_k)
        rank = None
        x, z = frame["expected_excess_return"].to_numpy(), frame["excess_return"].to_numpy()
        if len(frame) > 2 and np.std(x) > 0 and np.std(z) > 0:
            candidate_rank = float(spearmanr(x, z).statistic)
            rank = candidate_rank if np.isfinite(candidate_rank) else None
        ranking.append(
            {
                "precision_at_k": float(selected["target"].to_numpy().mean()),
                "rank_correlation": rank,
            }
        )
    daily_frame = pl.DataFrame(daily)
    uncertainty = {}
    for column in ("brier_delta_vs_train_prior", "mae_delta_vs_zero"):
        values = daily_frame[column].to_numpy()
        lo, hi = block_bootstrap_mean(values, block_size=21, draws=1000)
        uncertainty[column] = {
            "mean": float(values.mean()),
            "date_block_95_interval": [lo, hi],
            "block_sessions": 21,
            "draws": 1000,
            "seed": 42,
            "interpretation": "Negative favors candidate; descriptive holdout estimate",
        }
    ranks = [r["rank_correlation"] for r in ranking if r["rank_correlation"] is not None]
    coverage = (
        rows.group_by("symbol")
        .agg(
            pl.len().alias("holdout_rows"),
            pl.col("session").min().alias("first"),
            pl.col("session").max().alias("last"),
        )
        .sort("symbol")
    )
    return {
        "date_count": len(daily),
        "rows": rows.height,
        "top_k": top_k,
        "mean_precision_at_k": float(np.mean([r["precision_at_k"] for r in ranking])),
        "mean_daily_rank_correlation": float(np.mean(ranks)) if ranks else None,
        "paired_uncertainty": uncertainty,
        "coverage_by_symbol": coverage.to_dicts(),
        "limitations": [
            "Date-block uncertainty is exploratory and regime-dependent",
            "No historical membership or delisted-return coverage; survivorship bias remains",
        ],
    }
