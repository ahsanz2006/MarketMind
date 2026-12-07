import logging
import secrets
import time
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any
from uuid import uuid4

from fastapi import Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AwareDatetime
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from equity.api.intelligence_schemas import (
    CorporateEventOut,
    DatabasePage,
    FinancialForecastOut,
    FinancialIndicatorsOut,
    ForecastAvailabilityOut,
    MacroOut,
    ModelPerformanceOut,
    NarrativeEventOut,
    NewsIntelligenceOut,
    ProfileOut,
    ReturnForecastOut,
    ShadowOut,
    ShadowWrite,
    SnapshotPage,
    SnapshotQuery,
    StatementOut,
    ValuationMetricOut,
)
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
from equity.core.logging import configure_logging
from equity.domain.ledger import Transaction, replay
from equity.domain.risk import RiskLimits, portfolio_risk
from equity.services.auth import (
    AccountOut,
    Credentials,
    RefreshRequest,
    Tokens,
    authenticate,
    create_account,
    login,
    rate_limit,
    refresh,
    revoke_all,
)
from equity.services.db import (
    EXPECTED_SCHEMA_REVISION,
    Alert,
    Portfolio,
    Watchlist,
    make_engine,
    sessions_for,
)
from equity.services.history import capture_valuation, history, performance
from equity.services.holding_intelligence import ScenarioRequest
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
        configure_logging()
        yield
        engine.dispose()

    api = FastAPI(
        title="Equity Intelligence",
        version="0.1.0",
        lifespan=lifespan,
        description="Account-isolated equity research and manual USD portfolio ledger. No trade execution.",
        responses={
            status: {"model": ErrorOut} for status in (401, 403, 404, 409, 413, 422, 429, 503)
        },
    )
    api.state.engine, api.state.factory = engine, factory

    if config.cors_origins:
        api.add_middleware(
            CORSMiddleware,
            allow_origins=config.cors_origins,
            allow_credentials=False,
            allow_methods=["GET", "POST", "PUT", "DELETE"],
            allow_headers=["Authorization", "Content-Type"],
            expose_headers=["X-Request-ID"],
        )

    bearer = HTTPBearer(auto_error=False)

    def authorize(
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> str:
        supplied = credentials.credentials if credentials is not None else ""
        if config.auth_mode == "accounts":
            with factory() as session:
                account, _ = authenticate(session, supplied)
                owner = account.id
                rate_limit(session, "api:" + owner, config.api_requests_per_minute)
                return owner
        token = config.api_token.get_secret_value()
        if len(token) < 32 or not secrets.compare_digest(supplied.encode(), token.encode()):
            raise EquityError("unauthorized", "Valid local owner token required", 401)
        return config.owner_id

    def db():  # type: ignore[no-untyped-def]
        with factory() as session:
            yield session

    from equity.api.pagination import install_pagination

    install_pagination(api, authorize, db)

    Auth = Annotated[str, Depends(authorize)]
    DB = Annotated[Session, Depends(db)]

    def account_mode() -> None:
        if config.auth_mode != "accounts":
            raise EquityError("accounts_disabled", "Account authentication is disabled", 503)

    def auth_limit(request: Request, identity: str = "") -> None:
        account_mode()
        peer = request.client.host if request.client else "unknown"
        with factory() as session:
            rate_limit(session, "auth:ip:" + peer, config.auth_requests_per_minute)
            if identity:
                rate_limit(session, "auth:account:" + identity, config.auth_requests_per_minute)

    def admin(owner: Auth) -> str:
        if config.auth_mode == "accounts":
            from equity.services.db import Account

            with factory() as session:
                account = session.get(Account, owner)
                if account is None or account.role != "admin":
                    raise EquityError("forbidden", "Administrator role required", 403)
        return owner

    Admin = Annotated[str, Depends(admin)]

    @api.post("/v1/auth/register", response_model=AccountOut, status_code=201)
    def register(payload: Credentials, request: Request) -> AccountOut:
        auth_limit(request, payload.username)
        if not config.allow_registration:
            raise EquityError("registration_disabled", "Public registration is disabled", 403)
        with factory() as session:
            return AccountOut.model_validate(create_account(session, payload))

    @api.post("/v1/auth/login", response_model=Tokens)
    def login_account(payload: Credentials, request: Request) -> Tokens:
        auth_limit(request, payload.username)
        with factory() as session:
            return login(session, payload, config)

    @api.post("/v1/auth/refresh", response_model=Tokens)
    def refresh_account(payload: RefreshRequest, request: Request) -> Tokens:
        auth_limit(request)
        with factory() as session:
            return refresh(session, payload.refresh_token.get_secret_value(), config)

    @api.get("/v1/auth/me", response_model=AccountOut)
    def me(owner: Auth) -> AccountOut:
        account_mode()
        from equity.services.db import Account

        with factory() as session:
            return AccountOut.model_validate(session.get(Account, owner))

    @api.post("/v1/auth/logout", status_code=204)
    def logout(
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)], _: Auth
    ) -> None:
        account_mode()
        with factory() as session:
            account, row = authenticate(session, credentials.credentials if credentials else "")
            row.revoked_at = datetime.now(UTC)
            session.commit()

    @api.post("/v1/auth/logout-all", status_code=204)
    def logout_all(owner: Auth) -> None:
        account_mode()
        with factory() as session:
            revoke_all(session, owner)

    @api.get("/v1/admin/jobs", response_model=Page)
    def job_status(_: Admin, session: DB, limit: int = Query(default=50, ge=1, le=200)) -> Page:
        from equity.services.db import JobRun

        rows = session.scalars(
            select(JobRun).order_by(JobRun.started_at.desc(), JobRun.id).limit(limit)
        ).all()
        return Page(
            data=[
                dict(
                    id=r.id,
                    name=r.name,
                    status=r.status,
                    attempt=r.attempt,
                    started_at=r.started_at,
                    finished_at=r.finished_at,
                    duration_seconds=(r.finished_at - r.started_at).total_seconds()
                    if r.finished_at
                    else None,
                )
                for r in rows
            ]
        )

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
        started = time.perf_counter()
        correlation = uuid4().hex
        response = await call_next(request)
        response.headers["X-Request-ID"] = correlation
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        route = request.scope.get("route")
        logging.getLogger("equity.requests").info(
            "request_completed",
            extra={
                "request_id": correlation,
                "route": getattr(route, "path", "unmatched"),
                "status": response.status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            },
        )
        return response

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

    def intelligence_page(dataset: str, query: SnapshotQuery) -> dict[str, Any]:
        from equity.services.intelligence import snapshot_page

        return snapshot_page(config, dataset, **query.model_dump())

    @api.get("/v1/statements", response_model=SnapshotPage[StatementOut])
    def statements(_: Auth, query: Annotated[SnapshotQuery, Query()]) -> dict[str, Any]:
        return intelligence_page("statements", query)

    @api.get("/v1/financial-indicators", response_model=SnapshotPage[FinancialIndicatorsOut])
    def financial_indicators(_: Auth, query: Annotated[SnapshotQuery, Query()]) -> dict[str, Any]:
        return intelligence_page("financial_indicators", query)

    @api.get("/v1/macro", response_model=SnapshotPage[MacroOut])
    def macro_intelligence(_: Auth, query: Annotated[SnapshotQuery, Query()]) -> dict[str, Any]:
        return intelligence_page("macro_releases", query)

    @api.get("/v1/news/intelligence", response_model=SnapshotPage[NewsIntelligenceOut])
    def news_intelligence(_: Auth, query: Annotated[SnapshotQuery, Query()]) -> dict[str, Any]:
        return intelligence_page("news_intelligence", query)

    @api.get("/v1/events", response_model=SnapshotPage[CorporateEventOut])
    def corporate_events(_: Auth, query: Annotated[SnapshotQuery, Query()]) -> dict[str, Any]:
        return intelligence_page("events", query)

    @api.get("/v1/forecasts/financial", response_model=SnapshotPage[FinancialForecastOut])
    def financial_forecasts(_: Auth, query: Annotated[SnapshotQuery, Query()]) -> dict[str, Any]:
        return intelligence_page("earnings_forecasts", query)

    @api.get("/v1/forecasts/returns", response_model=SnapshotPage[ReturnForecastOut])
    def return_forecasts(_: Auth, query: Annotated[SnapshotQuery, Query()]) -> dict[str, Any]:
        return intelligence_page("return_forecasts", query)

    @api.get("/v1/statements/reconciled", response_model=SnapshotPage[StatementOut])
    def statements_reconciled(_: Auth, query: Annotated[SnapshotQuery, Query()]) -> dict[str, Any]:
        return intelligence_page("statements_v3", query)

    @api.get("/v1/valuations", response_model=SnapshotPage[ValuationMetricOut])
    def valuation_metrics(_: Auth, query: Annotated[SnapshotQuery, Query()]) -> dict[str, Any]:
        return intelligence_page("valuations", query)

    @api.get("/v1/forecasts/research", response_model=SnapshotPage[ForecastAvailabilityOut])
    def research_forecasts(_: Auth, query: Annotated[SnapshotQuery, Query()]) -> dict[str, Any]:
        return intelligence_page("research_forecasts", query)

    @api.get("/v1/research/shadow/predictions", response_model=DatabasePage[ShadowOut])
    def shadow_predictions(
        _: Auth,
        session: DB,
        symbol: str | None = None,
        horizon: int | None = Query(default=None, ge=1, le=252),
        status: str | None = None,
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0, le=500000),
        as_of: AwareDatetime | None = None,
    ) -> dict[str, Any]:
        from equity.services.db import ShadowPrediction

        cutoff = as_of or datetime.now(UTC)
        if cutoff > datetime.now(UTC):
            raise EquityError("invalid_cutoff", "Non-future cutoff required")
        query = select(ShadowPrediction).where(ShadowPrediction.generated_at <= cutoff)
        if symbol:
            validate_symbol(symbol)
            query = query.where(ShadowPrediction.symbol == symbol)
        if horizon:
            query = query.where(ShadowPrediction.horizon == horizon)
        if status:
            if status not in ("available", "unavailable", "failed"):
                raise EquityError("invalid_status", "Unsupported forecast status")
            query = query.where(ShadowPrediction.status == status)
        rows = list(
            session.scalars(
                query.order_by(ShadowPrediction.generated_at.desc(), ShadowPrediction.id)
                .offset(offset)
                .limit(limit + 1)
            )
        )
        return {
            "data": [
                dict(
                    id=p.id,
                    batch_id=p.batch_id,
                    symbol=p.symbol,
                    horizon=p.horizon,
                    generated_at=p.generated_at.astimezone(UTC),
                    entry_session=p.entry_session,
                    exit_session=p.exit_session,
                    status=p.status,
                    record=p.record,
                )
                for p in rows[:limit]
            ],
            "as_of": cutoff,
            "next_offset": offset + limit if len(rows) > limit else None,
        }

    @api.get("/v1/research/shadow/metrics")
    def shadow_metrics(
        _: Auth, session: DB, limit: int = Query(default=5000, ge=1, le=10000)
    ) -> dict[str, Any]:
        from equity.services.shadow import rolling_metrics

        return rolling_metrics(session, limit)

    @api.post("/v1/admin/research/shadow/record")
    def shadow_record(payload: ShadowWrite, _: Admin, session: DB) -> dict[str, Any]:
        import json

        from equity.services.shadow import record_batch

        path = config.state_dir / "candidate-selection-v3.json"
        if not path.exists():
            raise EquityError(
                "shadow_configuration_unavailable", "Trusted candidate selection not installed", 503
            )
        with session.begin():
            result = record_batch(session, config, json.loads(path.read_text()), payload.batch_id)
        result["export_status"] = "worker_or_cli_replication_required"
        return result

    @api.post("/v1/admin/research/shadow/settle")
    def shadow_settle(_: Admin, session: DB) -> dict[str, int]:
        from equity.services.shadow import settle

        with session.begin():
            return settle(session, config)

    @api.get("/v1/events/narratives", response_model=SnapshotPage[NarrativeEventOut])
    def narrative_candidates(_: Auth, query: Annotated[SnapshotQuery, Query()]) -> dict[str, Any]:
        return intelligence_page("narrative_events", query)

    @api.get("/v1/research/models/performance", response_model=DatabasePage[ModelPerformanceOut])
    def model_performance(
        _: Auth,
        family: str = Query(default="v3", pattern="^(v3|legacy|v2_final)$"),
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0, le=50000),
        horizon: int | None = Query(default=None, ge=1, le=252),
        as_of: AwareDatetime | None = None,
    ) -> dict[str, Any]:
        import json

        root = (
            config.data_dir
            / {"v3": "research_models/v3", "legacy": "models", "v2_final": "research_models/final"}[
                family
            ]
        )
        cutoff = as_of or datetime.now(UTC)
        if cutoff > datetime.now(UTC):
            raise EquityError("invalid_cutoff", "Non-future cutoff required")
        rows = []
        paths = sorted(root.glob("*/manifest.json"))
        if len(paths) > 50000:
            raise EquityError(
                "model_registry_limit", "Registry exceeds bounded manifest budget", 503
            )
        for path in paths:
            if path.stat().st_mtime > cutoff.timestamp():
                continue
            value = json.loads(path.read_text())
            if horizon is not None and value.get("horizon_sessions") != horizon:
                continue
            rows.append(
                dict(
                    model_id=value["model_id"],
                    family=family,
                    task=value.get("task", "stock_return"),
                    horizon_sessions=value.get("horizon_sessions"),
                    approved=False,
                    validation_status="development_only"
                    if family == "v3"
                    else "unapproved_research",
                    features=value.get("features", []),
                    metrics=value.get("metrics", {}),
                    source_versions=value.get("lineage", {"snapshot": value.get("snapshot")}),
                )
            )
        return {
            "data": rows[offset : offset + limit],
            "as_of": cutoff,
            "next_offset": offset + limit if len(rows) > offset + limit else None,
        }

    @api.get("/v1/data/freshness", response_model=Page)
    def data_freshness(_: Auth) -> Page:
        import json

        from equity.data.storage import SnapshotStore

        store = SnapshotStore(config.data_dir / "curated")
        rows = []
        for dataset in [
            "bars",
            "statements_v3",
            "financial_indicators_v3",
            "macro",
            "valuations",
            "narrative_events",
            "research_forecasts",
        ]:
            try:
                source = store.current(dataset, verify=True)
                manifest = json.loads((source / "manifest.json").read_text())
                rows.append(
                    dict(
                        dataset=dataset,
                        status="available",
                        snapshot_id=source.name,
                        created_at=manifest["created_at"],
                        interpretation="Snapshot creation age; domain availability clocks and source periods remain authoritative",
                    )
                )
            except EquityError as exc:
                rows.append(dict(dataset=dataset, status="unavailable", reason=exc.code))
        return Page(
            data=rows,
            coverage="Current immutable snapshot lineage; availability does not approve forecasts or establish historical observed vintages",
        )

    @api.get("/v1/profiles", response_model=SnapshotPage[ProfileOut])
    def company_profiles(_: Auth, query: Annotated[SnapshotQuery, Query()]) -> dict[str, Any]:
        return intelligence_page("company_profiles", query)

    @api.get("/v1/research/experiments", response_model=Page)
    def experiments(_: Auth) -> Page:
        import json
        from pathlib import Path

        # A static operator-published report; no request-supplied path or model deserialization.
        path = Path("docs/reports/research-v2-results.json")
        if not path.exists():
            raise EquityError("research_unavailable", "Research report not installed", 503)
        report = json.loads(path.read_text())
        return Page(
            data=[report], coverage="Experimental, unapproved; fixed survivor-selected universe"
        )

    @api.get("/v1/admin/provider-status", response_model=Page)
    def provider_status(_: Admin) -> Page:
        import sqlite3

        path = config.state_dir / "provider-budgets.sqlite"
        if not path.exists():
            return Page(data=[], coverage="No provider observations recorded")
        with sqlite3.connect(f"file:{path.resolve()}?mode=ro", uri=True) as connection:
            rows = connection.execute(
                "SELECT provider,outcome,calls FROM provider_metrics ORDER BY provider,outcome"
            ).fetchall()
        return Page(
            data=[dict(provider=p, outcome=o, count=c) for p, o, c in rows],
            coverage="Observed counters; credentials and endpoint URLs excluded",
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

    @api.get(
        "/v1/portfolios/{portfolio_id}/transactions/page",
        response_model=DatabasePage[TransactionOut],
    )
    def transaction_page(
        portfolio_id: str,
        owner: Auth,
        session: DB,
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0, le=500000),
        sequence_watermark: int | None = Query(default=None, ge=0, le=9223372036854775807),
        start: AwareDatetime | None = None,
        end: AwareDatetime | None = None,
        direction: str = Query(default="asc", pattern="^(asc|desc)$"),
    ) -> dict[str, Any]:
        from sqlalchemy import func

        from equity.services.db import LedgerRow

        owned_portfolio(session, portfolio_id, owner)
        maximum = (
            session.scalar(
                select(func.max(LedgerRow.sequence)).where(LedgerRow.portfolio_id == portfolio_id)
            )
            or 0
        )
        watermark = min(sequence_watermark, maximum) if sequence_watermark is not None else maximum
        query = select(LedgerRow).where(
            LedgerRow.portfolio_id == portfolio_id, LedgerRow.sequence <= watermark
        )
        if start and end and start > end:
            raise EquityError("invalid_range", "Start must precede end")
        if start:
            query = query.where(LedgerRow.occurred_at >= start)
        if end:
            query = query.where(LedgerRow.occurred_at <= end)
        order = [LedgerRow.occurred_at, LedgerRow.sequence, LedgerRow.id]
        rows = list(
            session.scalars(
                query.order_by(
                    *[column.desc() if direction == "desc" else column for column in order]
                )
                .offset(offset)
                .limit(limit + 1)
            )
        )
        return {
            "data": [
                TransactionOut.model_validate(
                    {**from_row(row).model_dump(), "sequence": row.sequence}
                )
                for row in rows[:limit]
            ],
            "as_of": datetime.now(UTC),
            "next_offset": offset + limit if len(rows) > limit else None,
            "sequence_watermark": watermark,
        }

    @api.get("/v1/alerts/page", response_model=DatabasePage[AlertOut])
    def alert_page(
        owner: Auth,
        session: DB,
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0, le=500000),
        as_of: AwareDatetime | None = None,
        symbol: str | None = None,
        severity: str | None = Query(default=None, max_length=16),
    ) -> dict[str, Any]:
        cutoff = as_of or datetime.now(UTC)
        if cutoff > datetime.now(UTC):
            raise EquityError("invalid_cutoff", "Non-future cutoff required")
        query = select(Alert).where(Alert.owner_id == owner, Alert.created_at <= cutoff)
        if symbol:
            validate_symbol(symbol)
            query = query.where(Alert.symbol == symbol)
        if severity:
            query = query.where(Alert.severity == severity)
        rows = list(
            session.scalars(
                query.order_by(Alert.created_at.desc(), Alert.id).offset(offset).limit(limit + 1)
            )
        )
        return {
            "data": [AlertOut.model_validate(row) for row in rows[:limit]],
            "as_of": cutoff,
            "next_offset": offset + limit if len(rows) > limit else None,
        }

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

    @api.get("/v1/portfolios/{portfolio_id}/intelligence")
    def portfolio_intelligence(portfolio_id: str, owner: Auth, session: DB) -> dict[str, Any]:
        from equity.services.holding_intelligence import holding_evidence

        owned_portfolio(session, portfolio_id, owner)
        value = replay(transactions(session, portfolio_id), {})
        return holding_evidence(config, [h.symbol for h in value.holdings])

    @api.get("/v1/portfolios/{portfolio_id}/industry-exposure")
    def portfolio_industries(portfolio_id: str, owner: Auth, session: DB) -> dict[str, Any]:
        from equity.services.holding_intelligence import industry_exposure

        value = valuation(portfolio_id, owner, session)
        if value.stale_or_missing_marks:
            raise EquityError("valuation_stale", "Current complete marks required", 503)
        return industry_exposure(config, value.valuation)

    @api.post("/v1/portfolios/{portfolio_id}/scenarios")
    def portfolio_scenario(
        portfolio_id: str, payload: ScenarioRequest, owner: Auth, session: DB
    ) -> dict[str, Any]:
        from equity.services.holding_intelligence import scenario

        value = valuation(portfolio_id, owner, session)
        if value.stale_or_missing_marks:
            raise EquityError("valuation_stale", "Current complete marks required", 503)
        return scenario(value.valuation, payload)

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
