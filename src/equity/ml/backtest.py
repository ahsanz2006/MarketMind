from typing import Any

import numpy as np
import polars as pl

from equity.domain.risk import daily_nav_metrics


def cohorts(predictions: pl.DataFrame, top_k: int = 5, cost_bps: float = 20) -> pl.DataFrame:
    if top_k < 1 or not 0 <= cost_bps <= 500:
        raise ValueError("Invalid strategy parameters")
    records = []
    last_exit = None
    equity = benchmark = 1.0
    for day in sorted(predictions["session"].unique().to_list()):
        if last_exit is not None and day <= last_exit:
            continue
        frame = predictions.filter(pl.col("session") == day).drop_nulls(
            ["future_return", "benchmark_return", "expected_excess_return", "label_end"]
        )
        if frame.is_empty():
            continue
        if frame["label_end"].n_unique() != 1:
            raise ValueError("Cohort exit dates must align")
        selected = frame.sort(["expected_excess_return", "symbol"], descending=[True, False]).head(
            top_k
        )
        last_exit = selected["label_end"][0]
        net = float(selected["future_return"].to_numpy().mean()) - cost_bps / 10_000
        market = float(selected["benchmark_return"].to_numpy().mean()) - cost_bps / 10_000
        equity *= 1 + net
        benchmark *= 1 + market
        records.append(
            {
                "signal_date": day,
                "exit_date": last_exit,
                "return": net,
                "benchmark_return": market,
                "count": selected.height,
                "equity": equity,
                "benchmark": benchmark,
            }
        )
    if not records:
        raise ValueError("No eligible out-of-sample cohorts")
    return pl.DataFrame(records).with_columns(
        (pl.col("equity") / pl.col("equity").cum_max().clip(lower_bound=1) - 1).alias(
            "cohort_drawdown"
        )
    )


def daily_simulation(
    predictions: pl.DataFrame,
    bars: pl.DataFrame,
    top_k: int = 5,
    cost_bps: float = 20,
    rebalance_sessions: int = 21,
    strategy: str = "model",
    benchmark: str = "SPY",
) -> tuple[pl.DataFrame, dict[str, Any]]:
    """Daily adjusted-price research simulation, fractional units, no execution or corporate-action claims.

    Decisions use strictly previous-session evidence; no same-close fills or silent missing-price carry.
    Adjusted prices already incorporate vendor corporate actions, so no separate dividend credits.
    """
    if strategy not in ("model", "equal_weight", "momentum", "cash"):
        raise ValueError("Unknown strategy")
    if top_k < 1 or rebalance_sessions < 1 or not 0 <= cost_bps <= 500:
        raise ValueError("Invalid simulation parameters")
    signal_days = sorted(predictions["session"].unique().to_list())
    if not signal_days:
        raise ValueError("Out-of-sample predictions required")
    market = bars.filter(pl.col("symbol") == benchmark).sort("session")
    days = [d for d in market["session"].to_list() if d > signal_days[0]]
    last_exit = predictions["label_end"].max()
    days = [d for d in days if d <= last_exit]
    if len(days) < 2:
        raise ValueError("Insufficient daily marks")
    lookup = {
        (r["symbol"], r["session"]): (r["open"] * r["adj_close"] / r["close"], r["adj_close"])
        for r in bars.iter_rows(named=True)
    }
    by_day = {d: predictions.filter(pl.col("session") == d) for d in signal_days}
    cash = 1.0
    positions: dict[str, float] = {}
    navs, turnover, cost_total = [], 0.0, 0.0
    side_cost = cost_bps / 20_000
    bm_open = lookup[(benchmark, days[0])][0]
    bm_units = 1 / (bm_open * (1 + side_cost))
    all_days = market["session"].to_list()
    for index, day in enumerate(days):
        prior = all_days[all_days.index(day) - 1]
        if index % rebalance_sessions == 0 and prior in by_day:
            for symbol, units in positions.items():
                if (symbol, day) not in lookup:
                    raise ValueError("Missing executable open; cannot liquidate")
                proceeds = units * lookup[(symbol, day)][0]
                cash += proceeds * (1 - side_cost)
                turnover += proceeds
                cost_total += proceeds * side_cost
            positions = {}
            candidates = by_day[prior]
            if strategy == "model":
                selected = (
                    candidates.sort(["expected_excess_return", "symbol"], descending=[True, False])
                    .head(top_k)["symbol"]
                    .to_list()
                )
            elif strategy == "equal_weight":
                selected = sorted(candidates["symbol"].to_list())
            elif strategy == "momentum":
                if "ret_21" not in candidates.columns:
                    raise ValueError("Lagged momentum feature required")
                selected = (
                    candidates.sort(["ret_21", "symbol"], descending=[True, False])
                    .head(top_k)["symbol"]
                    .to_list()
                )
            else:
                selected = []
            if selected:
                allocation = cash / len(selected)
                for symbol in selected:
                    if (symbol, day) not in lookup:
                        raise ValueError("Missing entry open")
                    price = lookup[(symbol, day)][0]
                    units = allocation / ((1 + side_cost) * price)
                    positions[symbol] = units
                    cost_total += units * price * side_cost
                    turnover += units * price
                cash = 0.0
        value = cash
        for symbol, units in positions.items():
            if (symbol, day) not in lookup:
                raise ValueError("Missing daily mark; no forward fill allowed")
            value += units * lookup[(symbol, day)][1]
        navs.append(
            {
                "session": day,
                "nav": value,
                "benchmark_nav": bm_units * lookup[(benchmark, day)][1],
                "cash": cash,
            }
        )
    frame = pl.DataFrame(navs)
    # Include initial unit NAV to capture first-day costs/drawdown in daily metrics.
    metrics = daily_nav_metrics(np.r_[1.0, frame["nav"].to_numpy()])
    benchmark_metrics = daily_nav_metrics(np.r_[1.0, frame["benchmark_nav"].to_numpy()])
    return frame, {
        "strategy": strategy,
        "metrics": metrics,
        "benchmark": benchmark_metrics,
        "turnover_notional_per_initial_nav": turnover,
        "cost_per_initial_nav": cost_total,
        "round_trip_cost_bps": cost_bps,
        "rebalance_sessions": rebalance_sessions,
        "limitations": [
            "Adjusted-price research proxy, fractional units",
            "No delisting/market-impact/settlement model",
            "Final holdings marked, not liquidated; no final exit charge",
            "Fixed-universe survivor selection",
        ],
    }
