"""Private state-change notifications; these rules are not predictive risk models."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from equity.services.alerts import record_alert
from equity.services.db import Portfolio, PortfolioSignalState


def signal_transitions(
    session: Session,
    portfolio_id: str,
    owner: str,
    symbols: list[str],
    signals: list[dict[str, Any]],
    source_version: str,
) -> int:
    portfolio = session.scalar(
        select(Portfolio)
        .where(Portfolio.id == portfolio_id, Portfolio.owner_id == owner)
        .with_for_update()
    )
    if portfolio is None:
        return 0
    rows = {row["symbol"]: row for row in signals}
    count = 0
    for symbol in symbols:
        row = rows.get(symbol)
        if row is None:
            continue
        action = row.get("action", "WAIT") if row.get("approved") is True else "WAIT"
        if action not in ["BUY", "HOLD", "SELL", "WAIT"]:
            action = "WAIT"
        previous = session.get(PortfolioSignalState, (portfolio_id, symbol))
        if previous is None:
            session.add(
                PortfolioSignalState(
                    portfolio_id=portfolio_id,
                    symbol=symbol,
                    action=action,
                    source_version=source_version,
                    observed_at=datetime.now(UTC),
                )
            )
        else:
            if previous.action != action:
                import hashlib

                identity = hashlib.sha256(
                    f"{portfolio_id}|{symbol}|{previous.source_version}|{source_version}|{previous.action}|{action}".encode()
                ).hexdigest()
                record_alert(
                    session,
                    owner,
                    "signal-transition:" + identity,
                    symbol,
                    "info",
                    {
                        "code": "signal_transition",
                        "notification_class": "rule_based_state_change",
                        "portfolio_id": portfolio_id,
                        "previous_action": previous.action,
                        "current_action": action,
                        "previous_source": previous.source_version,
                        "current_source": source_version,
                        "model_approved": row.get("approved") is True,
                        "limitation": "Notification of an observed policy state change, not a new forecast, instruction or automatic execution",
                    },
                )
                count += 1
            previous.action, previous.source_version, previous.observed_at = (
                action,
                source_version,
                datetime.now(UTC),
            )
    return count
