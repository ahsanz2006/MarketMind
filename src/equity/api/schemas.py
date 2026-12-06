from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from equity.domain.ledger import Transaction, Valuation


class PortfolioCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100, pattern=r".*\S.*")


class PortfolioOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    created_at: datetime


class TransactionReceipt(BaseModel):
    id: str
    sequence: int
    duplicate: bool


class TransactionOut(Transaction):
    sequence: int


class ErrorDetail(BaseModel):
    code: str
    message: str
    fields: list[dict[str, Any]] | None = None


class ErrorOut(BaseModel):
    error: ErrorDetail


Ticker = Annotated[str, Field(min_length=1, max_length=16, pattern=r"^[A-Z][A-Z0-9.\-]*$")]


class WatchlistWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100, pattern=r".*\S.*")
    symbols: list[Ticker] = Field(max_length=100)

    @field_validator("symbols")
    @classmethod
    def unique_symbols(cls, value: list[str]) -> list[str]:
        return sorted(set(value))


class WatchlistOut(WatchlistWrite):
    model_config = ConfigDict(from_attributes=True)
    id: str
    created_at: datetime


class ValuationSnapshotOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    portfolio_id: str
    valued_at: datetime
    mark_session: date | None
    bars_snapshot: str | None
    ledger_sha256: str
    valuation: Valuation
    benchmark_adjusted_close: Decimal | None


class ValuationHistoryOut(BaseModel):
    data: list[ValuationSnapshotOut]
    invalidated_snapshot_ids: list[str]
    coverage: str = "Recorded valuations only; no invented historical marks. Latest bounded window."


class PerformanceOut(BaseModel):
    available: bool
    observations: int
    currency: Literal["USD"]
    linked_modified_dietz_return: float | None
    time_weighted_return: float | None
    money_weighted_return_annualized: float | None
    benchmark_return: float | None
    invalidated_snapshot_ids: list[str]
    methodology: str
    reason: str | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    money_weighted_unavailable_reason: str | None = None


class PriceBar(BaseModel):
    symbol: str
    session: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    adj_close: Decimal
    volume: float
    dividend: Decimal | None = None
    split: Decimal | None = None
    currency: Literal["USD"] = "USD"
    observed_at: datetime


class FinancialFact(BaseModel):
    symbol: str
    metric: str
    tag: str
    priority: int
    unit: str
    period_start: date | None
    period_end: date
    value: Decimal
    accession: str
    form: str
    available_at: datetime
    observed_at: datetime
    availability_proxy: bool


class EarningsForecast(BaseModel):
    symbol: str
    fiscal_index: int
    first_release_at: datetime
    forecast_fiscal_index: int
    prediction: Decimal
    lower_bound: Decimal
    upper_bound: Decimal
    cutoff_at: datetime
    metric: str
    model_id: str
    approved: Literal[False]
    action: Literal["WAIT"]
    horizon: str


class PortfolioValue(BaseModel):
    portfolio_id: str
    as_of: date | None
    stale_or_missing_marks: list[str]
    valuation: Valuation


class Page(BaseModel):
    data: list[dict[str, Any]]
    next_cursor: str | None = None
    coverage: str | None = None


class FinancialPage(Page):
    data: list[FinancialFact]  # type: ignore[assignment]


class EarningsPage(Page):
    data: list[EarningsForecast]  # type: ignore[assignment]


class TechnicalOut(BaseModel):
    symbol: str
    session: date
    cutoff_at: datetime
    feature_snapshot: str
    stale: bool
    indicators: dict[str, float | None]


class SignalRow(BaseModel):
    symbol: str
    session: date
    cutoff_at: datetime
    model_id: str
    action: Literal["BUY", "HOLD", "SELL", "WAIT"]
    approved: bool
    probability_positive_excess: float = Field(ge=0, le=1)
    probability_positive_absolute: float = Field(ge=0, le=1)
    probability_downside: float = Field(ge=0, le=1)
    expected_excess_return: float
    expected_absolute_return: float
    excess_lower_bound: float
    excess_upper_bound: float
    absolute_lower_bound: float
    absolute_upper_bound: float
    reason: str


class SignalsOut(BaseModel):
    as_of: date
    horizon_sessions: int = Field(ge=1, le=252)
    feature_snapshot: str
    research_only: Literal[True] = True
    generated_at: datetime
    policy_approved: Literal[False] = False
    validation_status: Literal["unapproved_research"] = "unapproved_research"
    data: list[SignalRow]


class ScannerOut(SignalsOut):
    coverage: str = "Ranks the current research watchlist only; not a market-wide universe. All candidates unapproved."


class CompanyOut(BaseModel):
    symbol: str
    latest_session: date
    stale: bool
    price_history: list[PriceBar]
    methodology: str


class ReadyOut(BaseModel):
    database: bool
    prices: bool
    signals: bool
    latest_price_session: date | None = None


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    symbol: str | None
    severity: str
    evidence: dict[str, Any]
    created_at: datetime
    acknowledged_at: datetime | None
