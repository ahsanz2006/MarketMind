from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from equity.services.db import Alert


def record_alert(
    session: Session,
    owner: str,
    key: str,
    symbol: str | None,
    severity: str,
    evidence: dict[str, Any],
) -> Alert:
    # Dedupe keys should contain event cluster or portfolio/risk code + cooldown date bucket.
    values = {
        "id": str(uuid4()),
        "owner_id": owner,
        "dedupe_key": key,
        "symbol": symbol,
        "severity": severity,
        "evidence": evidence,
        "created_at": datetime.now(UTC),
    }
    session.execute(
        insert(Alert).values(**values).on_conflict_do_nothing(constraint="uq_alert_dedupe")
    )
    row = session.scalar(select(Alert).where(Alert.owner_id == owner, Alert.dedupe_key == key))
    assert row is not None
    return row
