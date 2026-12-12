"""Individual pre-trade checks (Phase 10). Pure functions of context."""

from __future__ import annotations

from datetime import time as dtime
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def market_is_open(timestamp, mode: str = "daily") -> bool:
    """NSE cash session 09:15-15:30 IST Mon-Fri (daily bars: any weekday bar
    timestamp is a session bar; intraday bars must fall in session)."""
    local = timestamp.astimezone(IST) if hasattr(timestamp, "astimezone") else timestamp
    if local.weekday() >= 5:
        return False
    if mode == "intraday":
        t = local.time()
        return dtime(9, 15) <= t <= dtime(15, 30)
    return True


def data_is_fresh(last_bar_timestamp, now_timestamp, max_age_minutes: float | None) -> bool:
    if last_bar_timestamp is None or now_timestamp is None:
        return False
    if max_age_minutes is None:
        return True
    age_min = (now_timestamp - last_bar_timestamp).total_seconds() / 60.0
    return age_min <= max_age_minutes


def price_within_band(
    entry_price: float, prev_close: float | None, max_move_pct: float = 0.10
) -> bool:
    if prev_close is None or prev_close <= 0:
        return True
    return abs(entry_price / prev_close - 1.0) <= max_move_pct
