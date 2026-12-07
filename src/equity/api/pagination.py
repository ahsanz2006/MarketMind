"""Additive bounded contracts; legacy responses and ledger replay stay unchanged."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Query
from pydantic import AwareDatetime
from sqlalchemy import select
from sqlalchemy.orm import Session

from equity.api.intelligence_schemas import DatabasePage
from equity.api.schemas import PortfolioOut, ValuationSnapshotOut, WatchlistOut
from equity.core.errors import EquityError
from equity.services.db import Portfolio, ValuationSnapshot, Watchlist
from equity.services.portfolio import owned_portfolio


def install_pagination(
    api: FastAPI, authorize: Callable[..., str], database: Callable[..., Any]
) -> None:
    Auth = Annotated[str, Depends(authorize)]
    DB = Annotated[Session, Depends(database)]

    @api.get("/v1/portfolios/page", response_model=DatabasePage[PortfolioOut])
    def portfolio_page(
        owner: Auth,
        session: DB,
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0, le=500000),
        as_of: AwareDatetime | None = None,
        name: str | None = Query(default=None, max_length=100),
        direction: str = Query(default="desc", pattern="^(asc|desc)$"),
    ) -> dict[str, Any]:
        cutoff = (as_of or datetime.now(UTC)).astimezone(UTC)
        if cutoff > datetime.now(UTC):
            raise EquityError("invalid_cutoff", "Non-future cutoff required")
        query = select(Portfolio).where(Portfolio.owner_id == owner, Portfolio.created_at <= cutoff)
        if name:
            query = query.where(Portfolio.name.contains(name, autoescape=True))
        rows = list(
            session.scalars(
                query.order_by(
                    Portfolio.created_at.desc() if direction == "desc" else Portfolio.created_at,
                    Portfolio.id,
                )
                .offset(offset)
                .limit(limit + 1)
            )
        )
        return {
            "data": [PortfolioOut.model_validate(r) for r in rows[:limit]],
            "as_of": cutoff,
            "next_offset": offset + limit if len(rows) > limit else None,
        }

    @api.get("/v1/watchlists/page", response_model=DatabasePage[WatchlistOut])
    def watchlist_page(
        owner: Auth,
        session: DB,
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0, le=500000),
        as_of: AwareDatetime | None = None,
        name: str | None = Query(default=None, max_length=100),
        direction: str = Query(default="desc", pattern="^(asc|desc)$"),
    ) -> dict[str, Any]:
        cutoff = (as_of or datetime.now(UTC)).astimezone(UTC)
        if cutoff > datetime.now(UTC):
            raise EquityError("invalid_cutoff", "Non-future cutoff required")
        query = select(Watchlist).where(Watchlist.owner_id == owner, Watchlist.created_at <= cutoff)
        if name:
            query = query.where(Watchlist.name.contains(name, autoescape=True))
        rows = list(
            session.scalars(
                query.order_by(
                    Watchlist.created_at.desc() if direction == "desc" else Watchlist.created_at,
                    Watchlist.id,
                )
                .offset(offset)
                .limit(limit + 1)
            )
        )
        return {
            "data": [WatchlistOut.model_validate(r) for r in rows[:limit]],
            "as_of": cutoff,
            "next_offset": offset + limit if len(rows) > limit else None,
        }

    @api.get(
        "/v1/portfolios/{portfolio_id}/valuations/page",
        response_model=DatabasePage[ValuationSnapshotOut],
    )
    def recorded_valuation_page(
        portfolio_id: str,
        owner: Auth,
        session: DB,
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0, le=500000),
        as_of: AwareDatetime | None = None,
        start: AwareDatetime | None = None,
        end: AwareDatetime | None = None,
    ) -> dict[str, Any]:
        owned_portfolio(session, portfolio_id, owner)
        cutoff = (as_of or datetime.now(UTC)).astimezone(UTC)
        if cutoff > datetime.now(UTC):
            raise EquityError("invalid_cutoff", "Non-future cutoff required")
        if start and end and start > end:
            raise EquityError("invalid_range", "Start must precede end")
        query = select(ValuationSnapshot).where(
            ValuationSnapshot.portfolio_id == portfolio_id, ValuationSnapshot.valued_at <= cutoff
        )
        if start:
            query = query.where(ValuationSnapshot.valued_at >= start)
        if end:
            query = query.where(ValuationSnapshot.valued_at <= end)
        rows = list(
            session.scalars(
                query.order_by(ValuationSnapshot.valued_at.desc(), ValuationSnapshot.id)
                .offset(offset)
                .limit(limit + 1)
            )
        )
        return {
            "data": [ValuationSnapshotOut.model_validate(r) for r in rows[:limit]],
            "as_of": cutoff,
            "next_offset": offset + limit if len(rows) > limit else None,
        }
