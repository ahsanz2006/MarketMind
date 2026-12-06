from collections.abc import Iterator
from datetime import date
from typing import Any

import numpy as np
import polars as pl
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    f1_score,
    log_loss,
    mean_absolute_error,
    precision_score,
    recall_score,
    roc_auc_score,
)


def chronological_split(
    rows: pl.DataFrame,
    calibration_start: date,
    test_start: date,
    label_end: str = "label_end",
    clock: str = "session",
) -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame]:
    if calibration_start >= test_start:
        raise ValueError("Calibration must precede test")
    train = rows.filter(
        (pl.col(clock) < calibration_start) & (pl.col(label_end) < calibration_start)
    )
    calibration = rows.filter(
        (pl.col(clock) >= calibration_start)
        & (pl.col(clock) < test_start)
        & (pl.col(label_end) < test_start)
    )
    test = rows.filter(pl.col(clock) >= test_start)
    if min(train.height, calibration.height, test.height) < 30:
        raise ValueError("At least 30 eligible rows per purged split required")
    return train, calibration, test


def walk_forward(
    rows: pl.DataFrame, boundaries: list[date], holdout_start: date, label_end: str = "label_end"
) -> Iterator[tuple[pl.DataFrame, pl.DataFrame]]:
    if sorted(set(boundaries)) != boundaries or any(x >= holdout_start for x in boundaries):
        raise ValueError("Development boundaries must be increasing and precede locked holdout")
    for start, end in zip(boundaries, boundaries[1:], strict=False):
        train = rows.filter((pl.col("session") < start) & (pl.col(label_end) < start))
        valid = rows.filter(
            (pl.col("session") >= start) & (pl.col("session") < end) & (pl.col(label_end) < end)
        )
        if train.height >= 30 and valid.height >= 30:
            yield train, valid


def classification_metrics(y: np.ndarray, p: np.ndarray) -> dict[str, Any]:
    if len(y) == 0 or not np.isfinite(p).all() or ((p < 0) | (p > 1)).any():
        raise ValueError("Invalid predictions")
    reliability = []
    for lo in np.arange(0, 1, 0.1):
        mask = (p >= lo) & (p < lo + 0.1 if lo < 0.9 else p <= 1)
        reliability.append(
            {
                "lower": round(float(lo), 1),
                "count": int(mask.sum()),
                "predicted": float(p[mask].mean()) if mask.any() else None,
                "observed": float(y[mask].mean()) if mask.any() else None,
            }
        )
    return {
        "accuracy": float(accuracy_score(y, p >= 0.5)),
        "precision": float(precision_score(y, p >= 0.5, zero_division=0)),
        "recall": float(recall_score(y, p >= 0.5, zero_division=0)),
        "f1": float(f1_score(y, p >= 0.5, zero_division=0)),
        "classification_threshold": 0.5,
        "roc_auc": float(roc_auc_score(y, p)) if len(np.unique(y)) == 2 else None,
        "pr_auc": float(average_precision_score(y, p)) if y.sum() else None,
        "brier": float(brier_score_loss(y, p)),
        "log_loss": float(log_loss(y, np.clip(p, 1e-8, 1 - 1e-8), labels=[0, 1])),
        "positive_rate": float(y.mean()),
        "reliability": reliability,
    }


def regression_metrics(y: np.ndarray, p: np.ndarray) -> dict[str, float]:
    return {
        "mae": float(mean_absolute_error(y, p)),
        "rmse": float(np.sqrt(np.mean((y - p) ** 2))),
        "forecast_bias": float(np.mean(p - y)),
        "median_absolute_error": float(np.median(np.abs(y - p))),
    }


def conformal_radius(y: np.ndarray, prediction: np.ndarray, alpha: float = 0.1) -> float:
    if not 0 < alpha < 1 or len(y) < 20:
        raise ValueError("At least 20 calibration residuals required")
    residual = np.abs(y - prediction)
    if not np.isfinite(residual).all():
        raise ValueError("Finite residuals required")
    level = min(1.0, np.ceil((len(y) + 1) * (1 - alpha)) / len(y))
    return float(np.quantile(residual, level, method="higher"))


def block_bootstrap_mean(
    values: np.ndarray, block_size: int = 21, draws: int = 500, seed: int = 42
) -> tuple[float, float]:
    if len(values) < 2 * block_size or not np.isfinite(values).all():
        raise ValueError("Insufficient complete chronological blocks")
    rng = np.random.default_rng(seed)
    estimates = []
    for _ in range(draws):
        starts = rng.integers(
            0, len(values) - block_size + 1, size=int(np.ceil(len(values) / block_size))
        )
        sampled = np.concatenate([values[s : s + block_size] for s in starts])[: len(values)]
        estimates.append(sampled.mean())
    return float(np.quantile(estimates, 0.025)), float(np.quantile(estimates, 0.975))
