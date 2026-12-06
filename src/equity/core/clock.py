from datetime import UTC, date, datetime, timedelta
from functools import lru_cache

import exchange_calendars as xc
import pandas as pd


@lru_cache
def calendar() -> xc.ExchangeCalendar:
    return xc.get_calendar("XNYS", start="1960-01-01", end="2035-12-31")


def completed_session(now: datetime | None = None) -> date:
    instant = now or datetime.now(UTC)
    if instant.tzinfo is None:
        raise ValueError("Timezone-aware clock required")
    cal = calendar()
    day = pd.Timestamp(instant).tz_convert("America/New_York").date()
    session = cal.date_to_session(str(day), direction="previous")
    if pd.Timestamp(instant) < cal.session_close(session) + pd.Timedelta(minutes=30):
        session = cal.previous_session(session)
    return session.date()


def sessions(start: date, end: date) -> list[date]:
    return [x.date() for x in calendar().sessions_in_range(str(start), str(end))]


def cutoff_at(session: date) -> datetime:
    return (calendar().session_close(str(session)) + timedelta(minutes=30)).to_pydatetime()
