from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, localcontext
from enum import StrEnum
from typing import Annotated, Self
from uuid import UUID, uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

D = Decimal
Positive = Annotated[Decimal, Field(gt=0, max_digits=24, decimal_places=8, allow_inf_nan=False)]
NonNegative = Annotated[Decimal, Field(ge=0, max_digits=24, decimal_places=8, allow_inf_nan=False)]


class Kind(StrEnum):
    DEPOSIT = "DEPOSIT"
    WITHDRAW = "WITHDRAW"
    BUY = "BUY"
    SELL = "SELL"
    DIVIDEND = "DIVIDEND"
    FEE = "FEE"
    SPLIT = "SPLIT"


class Transaction(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: UUID = Field(default_factory=uuid4)
    kind: Kind
    occurred_at: AwareDatetime
    symbol: str | None = Field(default=None, max_length=16, pattern=r"^[A-Z][A-Z0-9.\-]*$")
    quantity: Positive | None = None
    price: Positive | None = None
    amount: Positive | None = None
    fee: NonNegative = D(0)
    currency: str = Field(default="USD", pattern="^USD$")
    note: str = Field(default="", max_length=500)

    @field_validator("occurred_at")
    @classmethod
    def utc_time(cls, value: datetime) -> datetime:
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def shape(self) -> Self:
        if self.occurred_at > datetime.now(UTC):
            raise ValueError("Future transactions are not allowed")
        if self.kind in (Kind.BUY, Kind.SELL):
            if (
                not self.symbol
                or self.quantity is None
                or self.price is None
                or self.amount is not None
            ):
                raise ValueError("Trades require symbol, quantity, price and no amount")
        elif self.kind == Kind.SPLIT:
            if (
                not self.symbol
                or self.quantity is None
                or self.price is not None
                or self.amount is not None
                or self.fee
            ):
                raise ValueError("Split requires symbol and ratio quantity only")
        else:
            if self.amount is None or self.price is not None or self.quantity is not None:
                raise ValueError("Cash event requires amount and no quantity or price")
            if self.kind != Kind.DIVIDEND and self.symbol is not None:
                raise ValueError("Only dividend cash events may identify a symbol")
            if self.kind != Kind.DIVIDEND and self.fee:
                raise ValueError("Record cash fees as a separate FEE event")
            if self.kind == Kind.DIVIDEND and self.fee > self.amount:
                raise ValueError("Dividend fee cannot exceed gross dividend")
        return self


@dataclass
class Position:
    quantity: Decimal = D(0)
    cost: Decimal = D(0)


class Holding(BaseModel):
    symbol: str
    quantity: Decimal
    cost_basis: Decimal
    mark: Decimal | None
    market_value: Decimal | None
    unrealized_pnl: Decimal | None


class Valuation(BaseModel):
    currency: str = "USD"
    cash: Decimal
    net_contributions: Decimal
    realized_pnl: Decimal
    dividend_income: Decimal
    expenses: Decimal
    securities_value: Decimal | None
    nav: Decimal | None
    unrealized_pnl: Decimal | None
    total_pnl: Decimal | None
    missing_marks: list[str]
    holdings: list[Holding]


def replay(transactions: list[Transaction], marks: dict[str, Decimal]) -> Valuation:
    """Input order is authoritative: callers sort by occurred_at and durable sequence.

    Keep high precision through average-cost allocation; round only at the display boundary.
    Missing marks retain holdings and explicitly unknown NAV. This is not tax accounting.
    """
    with localcontext() as ctx:
        ctx.prec = 40
        cash = contributions = realized = income = expenses = D(0)
        positions: defaultdict[str, Position] = defaultdict(Position)
        for tx in transactions:
            amount, q, price = tx.amount or D(0), tx.quantity or D(0), tx.price or D(0)
            if tx.kind == Kind.DEPOSIT:
                cash += amount
                contributions += amount
            elif tx.kind == Kind.WITHDRAW:
                cash -= amount
                contributions -= amount
            elif tx.kind == Kind.DIVIDEND:
                cash += amount - tx.fee
                income += amount - tx.fee
            elif tx.kind == Kind.FEE:
                cash -= amount
                expenses += amount
            else:
                if tx.symbol is None:
                    raise ValueError("Instrument required")
                pos = positions[tx.symbol]
                if tx.kind == Kind.BUY:
                    cost = q * price + tx.fee
                    cash -= cost
                    pos.quantity += q
                    pos.cost += cost
                elif tx.kind == Kind.SELL:
                    if q > pos.quantity:
                        raise ValueError("Sell exceeds owned quantity")
                    basis = pos.cost if q == pos.quantity else pos.cost * q / pos.quantity
                    proceeds = q * price - tx.fee
                    cash += proceeds
                    realized += proceeds - basis
                    pos.quantity -= q
                    pos.cost -= basis
                else:
                    if pos.quantity <= 0:
                        raise ValueError("Split requires an existing position")
                    pos.quantity *= q
            if cash < 0:
                raise ValueError("Insufficient cash; borrowing is disabled")
        holdings = []
        missing = []
        value = unrealized = D(0)
        for symbol, pos in sorted(positions.items()):
            if pos.quantity == 0:
                continue
            mark = marks.get(symbol)
            if mark is not None and (not mark.is_finite() or mark <= 0):
                raise ValueError("Marks must be finite and positive")
            mv = pos.quantity * mark if mark is not None else None
            gain = mv - pos.cost if mv is not None else None
            if mv is None:
                missing.append(symbol)
            else:
                value += mv
                unrealized += gain or D(0)
            holdings.append(
                Holding(
                    symbol=symbol,
                    quantity=pos.quantity,
                    cost_basis=pos.cost,
                    mark=mark,
                    market_value=mv,
                    unrealized_pnl=gain,
                )
            )
        nav = None if missing else cash + value
        total = None if nav is None else nav - contributions
        if total is not None and abs(total - (realized + unrealized + income - expenses)) > D(
            "0.00000001"
        ):
            raise ArithmeticError("Ledger reconciliation failed")
        return Valuation(
            cash=cash,
            net_contributions=contributions,
            realized_pnl=realized,
            dividend_income=income,
            expenses=expenses,
            securities_value=None if missing else value,
            nav=nav,
            unrealized_pnl=None if missing else unrealized,
            total_pnl=total,
            missing_marks=missing,
            holdings=holdings,
        )
