import secrets
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AwareDatetime
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from equity.api.schemas import (
    AlertOut,
    CompanyOut,
    EarningsPage,
    ErrorOut,
    FinancialPage,
    Page,
    PerformanceOut,
    PortfolioCreate,
    PortfolioOut,
    PortfolioValue,
    ReadyOut,
    ScannerOut,
    SignalsOut,
    TechnicalOut,
    TransactionOut,
    TransactionReceipt,
    ValuationHistoryOut,
    ValuationSnapshotOut,
    WatchlistOut,
    WatchlistWrite,
)
from equity.core.clock import completed_session
from equity.core.config import Settings, get_settings
from equity.core.errors import EquityError
from equity.domain.ledger import Transaction, replay
from equity.domain.risk import RiskLimits, portfolio_risk
from equity.services.db import (
    EXPECTED_SCHEMA_REVISION,
    Alert,
    Portfolio,
    Watchlist,
    make_engine,
    sessions_for,
)
from equity.services.history import capture_valuation, history, performance
from equity.services.portfolio import (
    append_transaction,
    create_portfolio,
    from_row,
    owned_portfolio,
    transactions,
)
from equity.services.research import ResearchService, aligned_asset_returns

Symbol = Annotated[str, Query(min_length=1, max_length=16, pattern=r"^[A-Z][A-Z0-9.\-]*$")]


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or get_settings()
    engine = make_engine(config.database_url.get_secret_value())
    factory = sessions_for(engine)
    research = ResearchService(config)

    @asynccontextmanager
    async def lifespan(_: FastAPI):  # type: ignore[no-untyped-def]
        yield
        engine.dispose()

    api = FastAPI(
        title="Equity Intelligence",
        version="0.1.0",
        lifespan=lifespan,
        description="Local single-owner equity research and manual USD portfolio ledger. No trade execution.",
        responses={status: {"model": ErrorOut} for status in (401, 404, 409, 413, 422, 503)},
    )
    api.state.engine, api.state.factory = engine, factory

    bearer = HTTPBearer(auto_error=False)

    def authorize(
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> str:
        token = config.api_token.get_secret_value()
        supplied = credentials.credentials if credentials is not None else ""
        if len(token) < 32 or not secrets.compare_digest(supplied.encode(), token.encode()):
            raise EquityError("unauthorized", "Valid local owner token required", 401)
        return config.owner_id

    def db():  # type: ignore[no-untyped-def]
        with factory() as session:
            yield session

    Auth = Annotated[str, Depends(authorize)]
    DB = Annotated[Session, Depends(db)]

    @api.exception_handler(EquityError)
    async def domain_error(_: Request, exc: EquityError) -> JSONResponse:
        return JSONResponse(
            {"error": {"code": exc.code, "message": exc.message}},
            status_code=exc.status,
            headers={"WWW-Authenticate": "Bearer"} if exc.status == 401 else None,
        )

    @api.exception_handler(SQLAlchemyError)
    async def database_error(_: Request, exc: SQLAlchemyError) -> JSONResponse:
        # Never echo SQL, credentials, personal ledger values or driver exception strings.
        return JSONResponse(
            {
                "error": {
                    "code": "database_unavailable",
                    "message": "Database operation unavailable",
                }
            },
            status_code=503,
        )

    @api.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        fields = [{"location": list(e["loc"]), "type": e["type"]} for e in exc.errors()]
        return JSONResponse(
            {
                "error": {
                    "code": "invalid_request",
                    "message": "Request validation failed",
                    "fields": fields,
                }
            },
            status_code=422,
        )

    @api.middleware("http")
    async def request_limit(request: Request, call_next: Any) -> Any:
        # Enforce actual received bytes too, so chunked requests cannot bypass Content-Length.
        limit = 64 * 1024
        if request.method in ("POST", "PUT", "PATCH"):
            body = bytearray()
            async for chunk in request.stream():
                if len(body) + len(chunk) > limit:
                    return JSONResponse(
                        {"error": {"code": "request_too_large", "message": "64 KiB request limit"}},
                        status_code=413,
                    )
                body.extend(chunk)
            request._body = bytes(body)
        return await call_next(request)

    @api.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @api.get("/ready", response_model=ReadyOut, responses={503: {"model": ReadyOut}})
    def ready(_: Auth, session: DB) -> JSONResponse:
        state = research.readiness()
        try:
            revision = session.execute(text("SELECT version_num FROM alembic_version")).scalar()
            state["database"] = revision == EXPECTED_SCHEMA_REVISION
        except SQLAlchemyError:
            state["database"] = False
        value = ReadyOut(**state)
        return JSONResponse(
            value.model_dump(mode="json"),
            status_code=200 if all(state[k] for k in ("database", "prices", "signals")) else 503,
        )

    @api.get("/v1/companies")
    def symbols(_: Auth) -> dict[str, list[str]]:
        return {"symbols": research.symbols()}

    @api.get("/v1/companies/{symbol}", response_model=CompanyOut)
    def company(
        symbol: str,
        _: Auth,
        start: date | None = None,
        end: date | None = None,
        limit: int = Query(default=500, ge=1, le=2500),
    ) -> CompanyOut:
        validate_symbol(symbol)
        latest = research.latest_session(symbol)
        last = end or latest
        first = start or last - timedelta(days=365)
        return CompanyOut.model_validate(
            dict(
                symbol=symbol,
                latest_session=latest,
                stale=latest != completed_session(),
                price_history=research.price_history(symbol, first, last, limit),
                methodology="Dated historical observations; adjusted histories may be revised. Not investment advice.",
            )
        )

    @api.get("/v1/companies/{symbol}/financials", response_model=FinancialPage)
    def financials(symbol: str, _: Auth, as_of: AwareDatetime | None = None) -> FinancialPage:
        validate_symbol(symbol)
        return FinancialPage.model_validate({"data": research.fundamentals(symbol, as_of)})

    @api.get("/v1/companies/{symbol}/technicals", response_model=TechnicalOut)
    def technicals(symbol: str, _: Auth) -> TechnicalOut:
        validate_symbol(symbol)
        return TechnicalOut.model_validate(research.technicals(symbol))

    @api.get("/v1/companies/{symbol}/earnings-forecasts", response_model=EarningsPage)
    def earnings_forecasts(symbol: str, _: Auth) -> EarningsPage:
        validate_symbol(symbol)
        return EarningsPage.model_validate(
            {
                "data": research.earnings_forecasts(symbol),
                "coverage": "Unapproved next-quarter research estimates",
            }
        )

    @api.get("/v1/events/studies", response_model=Page)
    def event_studies(
        _: Auth, symbol: str | None = None, limit: int = Query(default=50, ge=1, le=200)
    ) -> Page:
        if symbol:
            validate_symbol(symbol)
        return Page(
            data=research.event_studies(symbol, limit),
            coverage="Operator-supplied event timelines; abnormal return association is not causation",
        )

    @api.get("/v1/news", response_model=Page)
    def news(
        _: Auth,
        symbol: str | None = None,
        limit: int = Query(default=50, ge=1, le=200),
        cursor: str | None = Query(default=None, max_length=1000),
        start: date | None = None,
        end: date | None = None,
    ) -> dict[str, Any]:
        if symbol:
            validate_symbol(symbol)
        return research.news(symbol, limit, cursor, start, end)

    @api.get("/v1/signals", response_model=SignalsOut)
    def signals(_: Auth) -> dict[str, Any]:
        return research.signals()

    @api.get("/v1/scanner", response_model=ScannerOut)
    def scanner(
        _: Auth,
        limit: int = Query(default=20, ge=1, le=100),
        max_downside: float = Query(default=1, ge=0, le=1),
    ) -> ScannerOut:
        result = research.signals()
        result["data"] = sorted(
            [row for row in result["data"] if row["probability_downside"] <= max_downside],
            key=lambda row: (-row["expected_excess_return"], row["symbol"]),
        )[:limit]
        return ScannerOut.model_validate(result)

    @api.get("/v1/models", response_model=Page)
    def models(_: Auth) -> Page:
        return Page(data=research.models())

    @api.get("/v1/backtests/{model_id}")
    def backtest(model_id: str, _: Auth) -> dict[str, Any]:
        return research.backtest(model_id)

    @api.post("/v1/portfolios", status_code=201, response_model=PortfolioOut)
    def new_portfolio(payload: PortfolioCreate, owner: Auth, session: DB) -> PortfolioOut:
        with session.begin():
            row = create_portfolio(session, owner, payload.name)
            result = PortfolioOut.model_validate(row)
        return result

    @api.get("/v1/portfolios", response_model=list[PortfolioOut])
    def portfolios(owner: Auth, session: DB) -> list[PortfolioOut]:
        rows = session.scalars(
            select(Portfolio)
            .where(Portfolio.owner_id == owner)
            .order_by(Portfolio.created_at)
            .limit(100)
        ).all()
        return [PortfolioOut.model_validate(p) for p in rows]

    @api.post(
        "/v1/portfolios/{portfolio_id}/transactions",
        response_model=TransactionReceipt,
        status_code=201,
    )
    def post_tx(
        portfolio_id: str, payload: Transaction, owner: Auth, session: DB
    ) -> TransactionReceipt:
        with session.begin():
            row, duplicate = append_transaction(session, portfolio_id, owner, payload)
            result = TransactionReceipt(id=row.id, sequence=row.sequence, duplicate=duplicate)
        return result

    @api.get("/v1/portfolios/{portfolio_id}/transactions", response_model=list[TransactionOut])
    def get_tx(portfolio_id: str, owner: Auth, session: DB) -> list[TransactionOut]:
        owned_portfolio(session, portfolio_id, owner)
        from equity.services.db import LedgerRow

        rows = session.scalars(
            select(LedgerRow)
            .where(LedgerRow.portfolio_id == portfolio_id)
            .order_by(LedgerRow.occurred_at, LedgerRow.sequence)
        ).all()
        return [
            TransactionOut.model_validate({**from_row(row).model_dump(), "sequence": row.sequence})
            for row in rows
        ]

    @api.post(
        "/v1/portfolios/{portfolio_id}/valuations",
        status_code=201,
        response_model=ValuationSnapshotOut,
    )
    def save_value(portfolio_id: str, owner: Auth, session: DB) -> ValuationSnapshotOut:
        with session.begin():
            row = capture_valuation(session, portfolio_id, owner, research)
            return ValuationSnapshotOut.model_validate(row)

    @api.get("/v1/portfolios/{portfolio_id}/valuations", response_model=ValuationHistoryOut)
    def get_history(
        portfolio_id: str, owner: Auth, session: DB, limit: int = Query(default=500, ge=1, le=2500)
    ) -> ValuationHistoryOut:
        rows, _, invalid = history(session, portfolio_id, owner, limit)
        return ValuationHistoryOut(
            data=[ValuationSnapshotOut.model_validate(row) for row in rows],
            invalidated_snapshot_ids=invalid,
        )

    @api.get("/v1/portfolios/{portfolio_id}/performance", response_model=PerformanceOut)
    def get_performance(
        portfolio_id: str, owner: Auth, session: DB, limit: int = Query(default=500, ge=2, le=2500)
    ) -> PerformanceOut:
        return PerformanceOut.model_validate(
            performance(*history(session, portfolio_id, owner, limit))
        )

    def owned_watchlist(session: Session, watchlist_id: str, owner: str) -> Watchlist:
        row = session.scalar(
            select(Watchlist)
            .where(Watchlist.id == watchlist_id, Watchlist.owner_id == owner)
            .with_for_update()
        )
        if row is None:
            raise EquityError("watchlist_not_found", "Watchlist not found", 404)
        return row

    @api.post("/v1/watchlists", status_code=201, response_model=WatchlistOut)
    def new_watchlist(payload: WatchlistWrite, owner: Auth, session: DB) -> WatchlistOut:
        from uuid import uuid4

        with session.begin():
            row = Watchlist(
                id=str(uuid4()),
                owner_id=owner,
                created_at=datetime.now(UTC),
                **payload.model_dump(),
            )
            session.add(row)
            session.flush()
            return WatchlistOut.model_validate(row)

    @api.get("/v1/watchlists", response_model=list[WatchlistOut])
    def watchlists(
        owner: Auth, session: DB, limit: int = Query(default=100, ge=1, le=200)
    ) -> list[WatchlistOut]:
        rows = session.scalars(
            select(Watchlist)
            .where(Watchlist.owner_id == owner)
            .order_by(Watchlist.created_at, Watchlist.id)
            .limit(limit)
        ).all()
        return [WatchlistOut.model_validate(row) for row in rows]

    @api.put("/v1/watchlists/{watchlist_id}", response_model=WatchlistOut)
    def update_watchlist(
        watchlist_id: str, payload: WatchlistWrite, owner: Auth, session: DB
    ) -> WatchlistOut:
        with session.begin():
            row = owned_watchlist(session, watchlist_id, owner)
            row.name, row.symbols = payload.name, payload.symbols
            return WatchlistOut.model_validate(row)

    @api.delete("/v1/watchlists/{watchlist_id}", status_code=204)
    def delete_watchlist(watchlist_id: str, owner: Auth, session: DB) -> None:
        with session.begin():
            session.delete(owned_watchlist(session, watchlist_id, owner))

    def valuation(portfolio_id: str, owner: str, session: Session) -> PortfolioValue:
        owned_portfolio(session, portfolio_id, owner)
        txs = transactions(session, portfolio_id)
        # Replay once without marks to identify open holdings, then request only those marks.
        open_symbols = [h.symbol for h in replay(txs, {}).holdings]
        as_of, marks, stale = research.marks(open_symbols)
        return PortfolioValue(
            portfolio_id=portfolio_id,
            as_of=as_of,
            stale_or_missing_marks=stale,
            valuation=replay(txs, marks),
        )

    @api.get("/v1/portfolios/{portfolio_id}", response_model=PortfolioValue)
    def get_value(portfolio_id: str, owner: Auth, session: DB) -> PortfolioValue:
        return valuation(portfolio_id, owner, session)

    @api.get("/v1/portfolios/{portfolio_id}/risk")
    def risk(portfolio_id: str, owner: Auth, session: DB) -> dict[str, Any]:
        portfolio = owned_portfolio(session, portfolio_id, owner)
        value = valuation(portfolio_id, owner, session).valuation
        returns = (
            aligned_asset_returns(config, [h.symbol for h in value.holdings])
            if value.nav is not None
            else None
        )
        return portfolio_risk(value, returns, RiskLimits(**portfolio.risk_limits))

    @api.put("/v1/portfolios/{portfolio_id}/risk-limits", response_model=RiskLimits)
    def risk_limits(portfolio_id: str, payload: RiskLimits, owner: Auth, session: DB) -> RiskLimits:
        with session.begin():
            portfolio = owned_portfolio(session, portfolio_id, owner, lock=True)
            portfolio.risk_limits = payload.model_dump()
        return payload

    @api.get("/v1/alerts", response_model=list[AlertOut])
    def alerts(
        owner: Auth, session: DB, limit: int = Query(default=50, ge=1, le=200)
    ) -> list[AlertOut]:
        rows = session.scalars(
            select(Alert)
            .where(Alert.owner_id == owner)
            .order_by(Alert.created_at.desc(), Alert.id)
            .limit(limit)
        ).all()
        return [AlertOut.model_validate(row) for row in rows]

    @api.post("/v1/alerts/{alert_id}/acknowledge", response_model=AlertOut)
    def acknowledge(alert_id: str, owner: Auth, session: DB) -> AlertOut:
        with session.begin():
            row = session.scalar(
                select(Alert).where(Alert.id == alert_id, Alert.owner_id == owner).with_for_update()
            )
            if row is None:
                raise EquityError("alert_not_found", "Alert not found", 404)
            row.acknowledged_at = row.acknowledged_at or datetime.now(UTC)
            result = AlertOut.model_validate(row)
        return result

    return api


def validate_symbol(symbol: str) -> None:
    import re

    if not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,15}", symbol):
        raise EquityError("invalid_symbol", "Invalid ticker symbol")


app = create_app()
