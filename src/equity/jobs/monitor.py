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
    from equity.core.errors import EquityError

    try:
        current_signals = research.signals()
    except EquityError:
        current_signals = None
    with factory.begin() as session:
        query = select(Portfolio)
        if settings.auth_mode == "local":
            query = query.where(Portfolio.owner_id == settings.owner_id)
        portfolios = session.scalars(query).all()
        for portfolio in portfolios:
            ledger = transactions(session, portfolio.id)
            symbols = [h.symbol for h in replay(ledger, {}).holdings]
            _, marks, stale = research.marks(symbols)
            value = replay(ledger, marks)
            if current_signals is not None:
                from equity.services.signal_transitions import signal_transitions

                created += signal_transitions(
                    session,
                    portfolio.id,
                    portfolio.owner_id,
                    symbols,
                    current_signals["data"],
                    current_signals["feature_snapshot"],
                )
            from equity.services.holding_intelligence import holding_evidence

            intelligence = holding_evidence(settings, symbols, now)
            for item in intelligence["evidence"]:
                identity = item.get(
                    "evidence_id", item.get("metric", item.get("session", "unknown"))
                )
                record_alert(
                    session,
                    portfolio.owner_id,
                    f"{portfolio.id}:{item['code']}:{item['symbol']}:{identity}:{now.date()}",
                    item["symbol"],
                    "review",
                    {**item, "portfolio_id": portfolio.id},
                )
                created += 1
            if stale:
                record_alert(
                    session,
                    portfolio.owner_id,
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
                    portfolio.owner_id,
                    f"{portfolio.id}:{alert['code']}:{alert['symbol']}:{now.date()}",
                    alert["symbol"],
                    "warning",
                    {**alert, "portfolio_id": portfolio.id},
                )
                created += 1
    return {"portfolios": len(portfolios), "alerts_recorded_or_deduplicated": created}
