from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from equity.core.config import Settings
from equity.domain.ledger import replay
from equity.domain.risk import RiskLimits, portfolio_risk
from equity.services.alerts import record_alert
from equity.services.db import Portfolio
from equity.services.portfolio import transactions
from equity.services.research import ResearchService


def monitor(settings: Settings, factory: sessionmaker[Session]) -> dict[str, Any]:
    research = ResearchService(settings)
    now = datetime.now(UTC)
    created = 0
    with factory.begin() as session:
        portfolios = session.scalars(
            select(Portfolio).where(Portfolio.owner_id == settings.owner_id)
        ).all()
        for portfolio in portfolios:
            ledger = transactions(session, portfolio.id)
            symbols = [h.symbol for h in replay(ledger, {}).holdings]
            _, marks, stale = research.marks(symbols)
            value = replay(ledger, marks)
            if stale:
                record_alert(
                    session,
                    settings.owner_id,
                    f"{portfolio.id}:stale:{now.date()}",
                    None,
                    "warning",
                    {
                        "code": "stale_marks",
                        "symbols": stale,
                        "portfolio_id": portfolio.id,
                        "message": "Portfolio valuation unavailable until marks are current",
                    },
                )
                created += 1
                continue
            from equity.services.research import aligned_asset_returns

            aligned = aligned_asset_returns(settings, symbols)
            summary = portfolio_risk(value, aligned, RiskLimits(**portfolio.risk_limits))
            for alert in summary["alerts"]:
                record_alert(
                    session,
                    settings.owner_id,
                    f"{portfolio.id}:{alert['code']}:{alert['symbol']}:{now.date()}",
                    alert["symbol"],
                    "warning",
                    {**alert, "portfolio_id": portfolio.id},
                )
                created += 1
    return {"portfolios": len(portfolios), "alerts_recorded_or_deduplicated": created}
