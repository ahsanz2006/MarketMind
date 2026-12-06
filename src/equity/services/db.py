from collections.abc import Iterator
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    create_engine,
)
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

EXPECTED_SCHEMA_REVISION = "0004_watchlists_valuations"


class Base(DeclarativeBase):
    pass


class Portfolio(Base):
    __tablename__ = "portfolios"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_id: Mapped[str] = mapped_column(String(100), index=True)
    name: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    risk_limits: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class LedgerRow(Base):
    __tablename__ = "ledger"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    portfolio_id: Mapped[str] = mapped_column(ForeignKey("portfolios.id"))
    sequence: Mapped[int] = mapped_column(BigInteger)
    kind: Mapped[str] = mapped_column(String(12))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    symbol: Mapped[str | None] = mapped_column(String(16))
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(24, 8))
    price: Mapped[Decimal | None] = mapped_column(Numeric(24, 8))
    amount: Mapped[Decimal | None] = mapped_column(Numeric(24, 8))
    fee: Mapped[Decimal] = mapped_column(Numeric(24, 8))
    currency: Mapped[str] = mapped_column(String(3))
    note: Mapped[str] = mapped_column(String(500))
    __table_args__ = (
        UniqueConstraint("portfolio_id", "sequence", name="uq_ledger_sequence"),
        CheckConstraint(
            "kind IN ('BUY','SELL','DEPOSIT','WITHDRAW','DIVIDEND','FEE','SPLIT')",
            name="ck_ledger_kind",
        ),
        CheckConstraint("currency = 'USD' AND fee >= 0", name="ck_ledger_currency_fee"),
        CheckConstraint("quantity IS NULL OR quantity > 0", name="ck_ledger_quantity"),
        CheckConstraint("price IS NULL OR price > 0", name="ck_ledger_price"),
        CheckConstraint("amount IS NULL OR amount > 0", name="ck_ledger_amount"),
        Index("ix_ledger_order", "portfolio_id", "occurred_at", "sequence"),
    )


class Alert(Base):
    __tablename__ = "alerts"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_id: Mapped[str] = mapped_column(String(100), index=True)
    dedupe_key: Mapped[str] = mapped_column(String(200))
    symbol: Mapped[str | None] = mapped_column(String(16))
    severity: Mapped[str] = mapped_column(String(16))
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (UniqueConstraint("owner_id", "dedupe_key", name="uq_alert_dedupe"),)


class JobRun(Base):
    __tablename__ = "job_runs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(100), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16))
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    detail: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class Watchlist(Base):
    __tablename__ = "watchlists"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_id: Mapped[str] = mapped_column(String(100), index=True)
    name: Mapped[str] = mapped_column(String(100))
    symbols: Mapped[list[str]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ValuationSnapshot(Base):
    __tablename__ = "valuation_snapshots"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    portfolio_id: Mapped[str] = mapped_column(ForeignKey("portfolios.id"))
    valued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    mark_session: Mapped[date | None] = mapped_column(Date)
    bars_snapshot: Mapped[str | None] = mapped_column(String(32))
    ledger_sha256: Mapped[str] = mapped_column(String(64))
    valuation: Mapped[dict[str, Any]] = mapped_column(JSON)
    benchmark_adjusted_close: Mapped[Decimal | None] = mapped_column(Numeric(24, 8))
    __table_args__ = (Index("ix_valuations_order", "portfolio_id", "valued_at", "id"),)


def make_engine(url: str) -> Engine:
    return create_engine(url, pool_pre_ping=True, hide_parameters=True)


def sessions_for(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)


def iter_sessions(factory: sessionmaker[Session]) -> Iterator[Session]:
    with factory() as session:
        yield session
