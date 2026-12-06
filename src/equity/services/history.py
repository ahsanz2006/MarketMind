"""Recorded valuations only: never reconstruct historical holdings from today's holdings."""

import hashlib
import json
from datetime import UTC, datetime
from decimal import Decimal, localcontext
from typing import Any
from uuid import uuid4

import polars as pl
from sqlalchemy import select
from sqlalchemy.orm import Session

from equity.core.clock import completed_session
from equity.core.errors import EquityError
from equity.domain.ledger import Kind, Transaction, Valuation, replay
from equity.domain.performance import xirr
from equity.ml.features import scan_bars
from equity.services.db import ValuationSnapshot
from equity.services.portfolio import owned_portfolio, transactions
from equity.services.research import ResearchService


def ledger_digest(txs: list[Transaction], at: datetime) -> str:
    payload = [tx.model_dump(mode="json") for tx in txs if tx.occurred_at <= at]
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def capture_valuation(
    session: Session, portfolio_id: str, owner: str, research: ResearchService
) -> ValuationSnapshot:
    owned_portfolio(session, portfolio_id, owner, lock=True)
    txs = transactions(session, portfolio_id)
    at = datetime.now(UTC)
    symbols = [h.symbol for h in replay(txs, {}).holdings]
    # Resolve one immutable source for both holdings and benchmark, avoiding mixed snapshot reads.
    try:
        source = research.store.current("bars", verify=True)
    except EquityError as exc:
        if exc.code != "dataset_unavailable" or symbols:
            raise
        source = None
    mark_session = completed_session() if source is not None else None
    prices = (
        scan_bars(source, [*symbols, "SPY"])
        .filter(pl.col("session") == mark_session)
        .select("symbol", "close", "adj_close")
        .collect(engine="streaming")
        .to_dicts()
        if source is not None
        else []
    )
    marks = {r["symbol"]: Decimal(str(r["close"])) for r in prices}
    value = replay(txs, marks)
    if value.nav is None:
        raise EquityError(
            "valuation_unavailable", "Complete current marks required to record NAV", 503
        )
    benchmark = next((Decimal(str(r["adj_close"])) for r in prices if r["symbol"] == "SPY"), None)
    row = ValuationSnapshot(
        id=str(uuid4()),
        portfolio_id=portfolio_id,
        valued_at=at,
        mark_session=mark_session,
        bars_snapshot=source.name if source is not None else None,
        ledger_sha256=ledger_digest(txs, at),
        valuation=value.model_dump(mode="json"),
        benchmark_adjusted_close=benchmark,
    )
    session.add(row)
    session.flush()
    return row


def history(
    session: Session, portfolio_id: str, owner: str, limit: int = 500
) -> tuple[list[ValuationSnapshot], list[Transaction], list[str]]:
    owned_portfolio(session, portfolio_id, owner, lock=True)
    rows = list(
        session.scalars(
            select(ValuationSnapshot)
            .where(ValuationSnapshot.portfolio_id == portfolio_id)
            .order_by(ValuationSnapshot.valued_at.desc(), ValuationSnapshot.id.desc())
            .limit(limit)
        ).all()
    )
    rows.reverse()
    txs = transactions(session, portfolio_id)
    invalid = [row.id for row in rows if ledger_digest(txs, row.valued_at) != row.ledger_sha256]
    return rows, txs, invalid


def performance(
    rows: list[ValuationSnapshot], txs: list[Transaction], invalid: list[str]
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "available": False,
        "observations": len(rows),
        "currency": "USD",
        "linked_modified_dietz_return": None,
        "time_weighted_return": None,
        "money_weighted_return_annualized": None,
        "benchmark_return": None,
        "invalidated_snapshot_ids": invalid,
        "methodology": "Recorded NAV; linked intraperiod Modified Dietz approximation. Exact TWR requires valuations at cash flows. Benchmark is SPY adjusted-close holding-period proxy, without costs.",
    }
    if invalid or len(rows) < 2:
        result["reason"] = (
            "Backdated ledger changes invalidate recorded history"
            if invalid
            else "At least two recorded valuations required"
        )
        return result
    first, last = rows[0], rows[-1]
    values = [Valuation.model_validate(row.valuation) for row in rows]
    if last.valued_at <= first.valued_at or any(v.nav is None or v.nav <= 0 for v in values):
        result["reason"] = "Positive NAV and distinct valuation times required"
        return result
    external = [
        tx
        for tx in txs
        if tx.kind in (Kind.DEPOSIT, Kind.WITHDRAW)
        and first.valued_at < tx.occurred_at <= last.valued_at
    ]
    with localcontext() as ctx:
        ctx.prec = 40
        linked = Decimal(1)
        for left, right, start, end in zip(rows, rows[1:], values, values[1:], strict=False):
            assert start.nav is not None and end.nav is not None
            flows = [
                (tx, (tx.amount or Decimal(0)) * (1 if tx.kind == Kind.DEPOSIT else -1))
                for tx in external
                if left.valued_at < tx.occurred_at <= right.valued_at
            ]
            seconds = Decimal(str((right.valued_at - left.valued_at).total_seconds()))
            if seconds <= 0:
                result["reason"] = "Distinct valuation times required"
                return result
            weighted = sum(
                (
                    amount
                    * Decimal(str((right.valued_at - tx.occurred_at).total_seconds()))
                    / seconds
                    for tx, amount in flows
                ),
                Decimal(0),
            )
            denominator = start.nav + weighted
            if denominator <= 0:
                result["reason"] = "Nonpositive Modified Dietz denominator"
                return result
            gain = end.nav - start.nav - sum((amount for _, amount in flows), Decimal(0))
            linked *= 1 + gain / denominator
        result.update(
            available=True,
            start_at=first.valued_at,
            end_at=last.valued_at,
            linked_modified_dietz_return=float(linked - 1),
        )
        if not external:
            result["time_weighted_return"] = float(linked - 1)
        if first.benchmark_adjusted_close and last.benchmark_adjusted_close:
            result["benchmark_return"] = float(
                last.benchmark_adjusted_close / first.benchmark_adjusted_close - 1
            )
    # Aggregate same-day investor flows before root checking; XIRR is a numerical rate, not ledger math.
    investor: dict[Any, float] = {first.valued_at.date(): -float(values[0].nav or 0)}
    for tx in external:
        day = tx.occurred_at.date()
        investor[day] = investor.get(day, 0.0) + float(tx.amount or 0) * (
            -1 if tx.kind == Kind.DEPOSIT else 1
        )
    day = last.valued_at.date()
    investor[day] = investor.get(day, 0.0) + float(values[-1].nav or 0)
    try:
        result["money_weighted_return_annualized"] = xirr(list(investor.items()))
    except ValueError as exc:
        result["money_weighted_unavailable_reason"] = str(exc)
    return result
