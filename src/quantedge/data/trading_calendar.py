"""Trading-session expectations (Phase 2 approximation).

Official NSE/BSE holiday calendars were not reliably reachable during
Phase 2 research (NSE site returned 503/timeouts), so expected sessions
default to weekdays (Mon-Fri) and gaps are reported as WARNINGS via
``missing_weekday_sessions`` — holidays will appear there until an official
holiday list is supplied. Pass an explicit session set to override.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta


def weekday_sessions(start: date, end: date) -> list[date]:
    """All Mon-Fri dates in [start, end] inclusive."""
    sessions: list[date] = []
    current = start
    while current <= end:
        if current.weekday() < 5:
            sessions.append(current)
        current += timedelta(days=1)
    return sessions


def symbol_session_date(ts: datetime, exchange_tz) -> date:
    """Session date of a bar in exchange-local time."""
    return ts.astimezone(exchange_tz).date()
