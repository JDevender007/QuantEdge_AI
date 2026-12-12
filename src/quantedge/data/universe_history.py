"""Point-in-time index membership history (improvement cycle 2).

Source: English Wikipedia NIFTY 50 article revision history via the
MediaWiki API. For each quarter-end date we take the last revision
at/before that date and parse its constituents table. Effective dates
are the snapshot (quarter-end) dates - an approximation of official
rebalance effective dates (Wikipedia edits usually land within days
of announcements; quarterly granularity can lag a mid-quarter change
by up to ~3 months). This is vastly less biased than backfilling
today's constituents, and every record carries its source revision so
the approximation is auditable. Official NSE membership archives
were unreachable (404/403) during probes.
"""

from __future__ import annotations

import csv
import re
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd

from quantedge.core.exceptions import ProviderError

API_URL = "https://en.wikipedia.org/w/api.php"
USER_AGENT = "QuantEdgeAI/1.0 (point-in-time index research; contact: jdevender007@gmail.com)"
INDEX_NAME = "NIFTY 50"


@dataclass(frozen=True)
class MembershipRecord:
    symbol: str
    index_name: str
    effective_from: date
    effective_to: date | None  # exclusive; None = still a member at last snapshot
    source: str = ""
    source_revision: int | None = None


# Whitespace-tolerant: Parsoid/API HTML puts newlines inside cells
# (`</a>\n</td>`, `SYMBOL\n</td>`), classic page HTML does not.
# Company cell may be <td> (newer) or <th> (older revisions).
_PAIR_RE = re.compile(
    r'<a\b[^>]*title="([^"]+)"[^>]*>[^<]+</a>\s*</t[dh]>\s*<td[^>]*>\s*([A-Za-z0-9&.;\-]+)\s*</td>'
)


def _normalize_symbol(raw: str) -> str:
    s = raw.strip().replace("&amp;", "&").replace("&quot;", '"')
    for suffix in (".NS", ".BO"):
        if s.endswith(suffix):
            s = s[: -len(suffix)]
    return s.strip().upper()


def parse_constituents_html(html: str) -> list[str]:
    """Extract constituent symbols from the Constituents section only.

    The page also contains a Nifty Next 50 table after it; restricting to
    the segment between the Constituents heading and the next <h2>
    prevents mixing the two universes.
    """

    def _extract(text: str) -> list[str]:
        out: list[str] = []
        seen: set[str] = set()
        for _title, raw in _PAIR_RE.findall(text):
            sym = _normalize_symbol(raw)
            if sym and sym not in seen and len(sym) >= 2:
                seen.add(sym)
                out.append(sym)
        return out

    # Anchor on the actual <h2 id="Constituents"> heading (TOC mentions of
    # "constituents" appear earlier and would truncate the segment).
    heading = re.search(r'<h2\b[^>]*id="Constituents"', html, flags=re.I)
    if heading is None:
        heading = re.search(
            r'<h2\b[^>]*>(?:(?!</h2>).)*?id="Constituents"', html, flags=re.I | re.S
        )
    symbols: list[str] = []
    if heading is not None:
        start = heading.start()
        end = html.lower().find("<h2", start + 10)
        segment = html[start : end if end != -1 else len(html)]
        symbols = _extract(segment)
        if len(symbols) >= 40:
            return symbols
    # Fallback for older/different page formats: the constituents table is
    # the first symbol table on the page; take its first 50 distinct pairs.
    # Some early revisions list only 47-49 extractable rows - accept >=45
    # (documented imperfection) rather than discarding the whole history.
    # A non-empty section segment still wins when further tables follow it.
    all_symbols = _extract(html)
    if symbols and len(all_symbols) > len(symbols):
        return symbols
    if len(all_symbols) >= 45:
        return all_symbols[:50]
    raise ProviderError(
        f"could not parse constituents table (segment={len(symbols) if heading else 'no-heading'}, "
        f"whole-doc pairs={len(all_symbols)})"
    )


def build_membership_intervals(
    snapshots: list[tuple[date, list[str]]],
    *,
    source: str = "wikipedia:NIFTY_50",
    revision_ids: dict[date, int] | None = None,
) -> list[MembershipRecord]:
    """Snapshots must be chronological. Intervals are [from, to)."""
    if not snapshots:
        return []
    revision_ids = revision_ids or {}
    records: list[MembershipRecord] = []
    open_since: dict[str, date] = {}
    prev: set[str] = set()
    for snap_date, symbols in snapshots:
        current = set(symbols)
        for symbol in sorted(current - prev):
            open_since[symbol] = snap_date
        for symbol in sorted(prev - current):
            start = open_since.pop(symbol, snap_date)
            records.append(
                MembershipRecord(
                    symbol=symbol,
                    index_name=INDEX_NAME,
                    effective_from=start,
                    effective_to=snap_date,
                    source=source,
                    source_revision=revision_ids.get(snap_date),
                )
            )
        prev = current
    for symbol in sorted(prev):
        records.append(
            MembershipRecord(
                symbol=symbol,
                index_name=INDEX_NAME,
                effective_from=open_since.get(symbol, snapshots[0][0]),
                effective_to=None,
                source=source,
                source_revision=revision_ids.get(snapshots[-1][0]),
            )
        )
    return sorted(records, key=lambda r: (r.effective_from, r.symbol))


def write_membership_csv(records: list[MembershipRecord], path: Path | str) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            ["symbol", "index_name", "effective_from", "effective_to", "source", "source_revision"]
        )
        for r in records:
            writer.writerow(
                [
                    r.symbol,
                    r.index_name,
                    r.effective_from.isoformat(),
                    r.effective_to.isoformat() if r.effective_to else "",
                    r.source,
                    r.source_revision or "",
                ]
            )
    return path


def load_membership_index(path: Path | str) -> dict[str, list[tuple[date, date | None]]]:
    """symbol -> sorted [(from, to_exclusive)] intervals."""
    index: dict[str, list[tuple[date, date | None]]] = {}
    with Path(path).open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            start = date.fromisoformat(row["effective_from"])
            end = date.fromisoformat(row["effective_to"]) if row.get("effective_to") else None
            index.setdefault(row["symbol"], []).append((start, end))
    for intervals in index.values():
        intervals.sort()
    return index


def is_member(index: dict, symbol: str, on: date) -> bool:
    return any(start <= on and (end is None or on < end) for start, end in index.get(symbol, []))


def filter_panel_point_in_time(
    panel: pd.DataFrame, index: dict, symbol_col: str = "symbol", time_col: str = "timestamp"
) -> pd.DataFrame:
    """Keep only rows where the symbol was an index member on that date."""
    if not index:
        return panel
    dates = pd.to_datetime(panel[time_col], utc=True).dt.date
    keep = [is_member(index, str(s), d) for s, d in zip(panel[symbol_col], dates, strict=True)]
    return panel.loc[keep].reset_index(drop=True)


def quarter_ends(start: date, end: date) -> list[date]:
    out: list[date] = []
    for year in range(start.year - 1, end.year + 2):
        for month, day in ((3, 31), (6, 30), (9, 30), (12, 31)):
            d = date(year, month, day)
            if start <= d <= end:
                out.append(d)
    return out


def fetch_snapshot(
    session_get, as_of: date, delay_seconds: float = 0.3, sleep_fn=time.sleep
) -> tuple[list[str], int]:
    """Latest revision at/before as_of -> (symbols, revision_id)."""
    headers = {"User-Agent": USER_AGENT}
    params = {
        "action": "query",
        "prop": "revisions",
        "titles": "NIFTY 50",
        "rvlimit": "1",
        "rvstart": f"{as_of.isoformat()}T23:59:59Z",
        "rvdir": "older",
        "rvprop": "ids|timestamp",
        "format": "json",
    }
    resp = session_get(API_URL, params=params, headers=headers, timeout=30)
    if resp.status_code != 200:
        raise ProviderError(f"MediaWiki revisions HTTP {resp.status_code} for {as_of}")
    pages = resp.json().get("query", {}).get("pages", {})
    revs = next(iter(pages.values())).get("revisions") or []
    if not revs:
        raise ProviderError(f"no Wikipedia revision at/before {as_of}")
    revid = int(revs[0]["revid"])
    if delay_seconds:
        sleep_fn(delay_seconds)
    resp2 = session_get(
        API_URL,
        params={
            "action": "parse",
            "oldid": str(revid),
            "prop": "text",
            "format": "json",
            "formatversion": "2",
        },
        headers=headers,
        timeout=60,
    )
    if resp2.status_code != 200:
        raise ProviderError(f"MediaWiki parse HTTP {resp2.status_code} for rev {revid}")
    html = resp2.json()["parse"]["text"]
    return parse_constituents_html(html), revid


def build_universe_history(
    start: date, end: date, session_get=None, delay_seconds: float = 0.3
) -> tuple[list[MembershipRecord], list[dict]]:
    if session_get is None:
        import requests

        session_get = requests.get
    snapshots: list[tuple[date, list[str]]] = []
    revision_ids: dict[date, int] = {}
    report: list[dict] = []
    for snap_date in quarter_ends(start, end):
        symbols, revid = fetch_snapshot(session_get, snap_date, delay_seconds=delay_seconds)
        # de-dupe preserving order; sanity: index should have ~50 members
        uniq = list(dict.fromkeys(symbols))
        snapshots.append((snap_date, uniq))
        revision_ids[snap_date] = revid
        report.append(
            {"snapshot_date": snap_date.isoformat(), "revision_id": revid, "count": len(uniq)}
        )
    records = build_membership_intervals(snapshots, revision_ids=revision_ids)
    return records, report
