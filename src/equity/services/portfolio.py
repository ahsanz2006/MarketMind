from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from equity.core.errors import EquityError
from equity.domain.ledger import Transaction, replay
from equity.services.db import LedgerRow, Portfolio


def owned_portfolio(
    session: Session, portfolio_id: str, owner: str, lock: bool = False
) -> Portfolio:
    query = select(Portfolio).where(Portfolio.id == portfolio_id, Portfolio.owner_id == owner)
    if lock:
        query = query.with_for_update()
    result = session.scalar(query)
    if result is None:
        raise EquityError("portfolio_not_found", "Portfolio not found", 404)
    return result


def create_portfolio(session: Session, owner: str, name: str) -> Portfolio:
    portfolio = Portfolio(id=str(uuid4()), owner_id=owner, name=name, created_at=datetime.now(UTC))
    session.add(portfolio)
    session.flush()
    return portfolio


def transactions(session: Session, portfolio_id: str) -> list[Transaction]:
    rows = session.scalars(
        select(LedgerRow)
        .where(LedgerRow.portfolio_id == portfolio_id)
        .order_by(LedgerRow.occurred_at, LedgerRow.sequence)
    ).all()
    return [from_row(row) for row in rows]


def from_row(row: LedgerRow) -> Transaction:
    return Transaction.model_validate({k: getattr(row, k) for k in Transaction.model_fields})


def append_transaction(
    session: Session, portfolio_id: str, owner: str, tx: Transaction
) -> tuple[LedgerRow, bool]:
    owned_portfolio(session, portfolio_id, owner, lock=True)
    existing = session.get(LedgerRow, str(tx.id))
    if existing:
        if existing.portfolio_id != portfolio_id or from_row(existing) != tx:
            raise EquityError(
                "idempotency_conflict", "Transaction UUID already used with different content", 409
            )
        return existing, True
    sequence = (
        session.scalar(
            select(func.max(LedgerRow.sequence)).where(LedgerRow.portfolio_id == portfolio_id)
        )
        or 0
    ) + 1
    values = {
        **tx.model_dump(),
        "id": str(tx.id),
        "kind": tx.kind.value,
        "portfolio_id": portfolio_id,
        "sequence": sequence,
    }
    inserted = session.execute(
        insert(LedgerRow)
        .values(**values)
        .on_conflict_do_nothing(index_elements=["id"])
        .returning(LedgerRow.id)
    ).scalar_one_or_none()
    row = session.get(LedgerRow, str(tx.id))
    assert row is not None
    if inserted is None:
        if row.portfolio_id != portfolio_id or from_row(row) != tx:
            raise EquityError(
                "idempotency_conflict", "Transaction UUID already used with different content", 409
            )
        return row, True
    try:
        replay(transactions(session, portfolio_id), {})
    except ValueError as exc:
        raise EquityError("invalid_ledger", str(exc)) from None
    return row, False
