"""NSE financial-result announcement dates (official exchange filings).

The symbol-filtered corporate-announcements API returns the company's
full filing history; items whose text states "financial results for
the period ended <date>" give the EXACT announcement timestamp
(sort_date, IST) per quarter - replacing the conservative +60d lag
assumption with observed filing dates where available.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from quantedge.core.exceptions import ProviderError
from quantedge.news.providers import DEFAULT_HEADERS

IST = ZoneInfo("Asia/Kolkata")
_PERIOD_RE = re.compile(
    r"(?:period|quarter|year|months?)\s+ended\s+"
    r"([A-Za-z]+\s+\d{1,2},?\s*\d{4}|\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]+,?\s+\d{4})",
    flags=re.I,
)
_PERIOD_FORMATS = (
    "%B %d, %Y",
    "%b %d, %Y",
    "%d %B %Y",
    "%d %b %Y",
    "%d %B, %Y",
    "%d %b, %Y",
    "%B %d %Y",
    "%b %d %Y",
)
_ORDINAL_RE = re.compile(r"(\d+)(?:st|nd|rd|th)\b", flags=re.I)
_RESULTS_ENDED_RE = re.compile(r"\bresults\b.{0,100}\bended\b", flags=re.I | re.S)
# Board-meeting / earnings-call intimations are filed BEFORE results are
# approved/submitted; using them would leak. Exclude anything that merely
# announces a meeting or call.
_INTIMATION_MARKERS = ("scheduled to be held", "scheduled to meet", "to consider and approve")


def _parse_period_end(raw: str) -> date | None:
    text = _ORDINAL_RE.sub(r"\1", raw.strip())
    text = re.sub(r"\s+", " ", text.replace(",", ", "))
    text = re.sub(r",\s*", ", ", text)
    for fmt in _PERIOD_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def parse_result_announcements(payload: list) -> dict[date, datetime]:
    """period_end -> earliest announcement datetime (tz-aware UTC)."""
    found: dict[date, datetime] = {}
    for item in payload if isinstance(payload, list) else []:
        text = f"{item.get('desc') or ''} {item.get('attchmntText') or ''}"
        lower = text.lower()
        # Genuine submissions say "financial results ... ended <date>" or,
        # tersely, "Results for the quarter ... ended <date> is enclosed".
        if "financial results" not in lower and not _RESULTS_ENDED_RE.search(lower):
            continue
        if (
            "intimation" in str(item.get("desc") or "").lower()
            or "intimation of" in lower
            or any(marker in lower for marker in _INTIMATION_MARKERS)
        ):
            continue
        m = _PERIOD_RE.search(text)
        if not m:
            continue
        period_end = _parse_period_end(m.group(1))
        if period_end is None:
            continue
        raw_dt = str(item.get("sort_date") or item.get("an_dt") or "").strip()
        announced = None
        for fmt in ("%Y-%m-%d %H:%M:%S", "%d-%b-%Y %H:%M:%S"):
            try:
                announced = datetime.strptime(raw_dt, fmt).replace(tzinfo=IST).astimezone(UTC)
                break
            except ValueError:
                continue
        if announced is None:
            continue
        # An announcement cannot precede its period end; such matches are
        # comparative/future-period mentions in unrelated filings and must
        # not shadow the genuine later submission.
        if announced.astimezone(IST).date() < period_end:
            continue
        if period_end not in found or announced < found[period_end]:
            found[period_end] = announced
    return found


def fetch_result_dates(symbol: str, session_get=None, timeout: int = 30) -> dict[date, datetime]:
    if session_get is None:
        import requests

        session_get = requests.get
    resp = session_get(
        "https://www.nseindia.com/api/corporate-announcements",
        params={"index": "equities", "symbol": symbol},
        headers=DEFAULT_HEADERS,
        timeout=timeout,
    )
    if resp.status_code != 200:
        raise ProviderError(f"NSE announcements HTTP {resp.status_code} for {symbol}")
    try:
        payload = resp.json()
    except ValueError as exc:
        raise ProviderError(f"NSE announcements non-JSON for {symbol}") from exc
    return parse_result_announcements(payload)
