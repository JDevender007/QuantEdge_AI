"""Screener.in results-table parser (Phase: fundamentals cycle).

No HTML-parsing dependency: the quarterly/annual tables are regular
enough for targeted regex extraction (validated against live pages).
Values are Rs crores as displayed; EPS in Rs. This is public web data
for personal research - fetch politely (descriptive UA, delay between
requests) and store derived numbers locally only.
"""

from __future__ import annotations

import re
from datetime import date

import pandas as pd

from quantedge.core.exceptions import ProviderError

_ROW_RE = re.compile(r"<tr[^>]*>(.*?)</tr>", flags=re.S)
_CELL_RE = re.compile(r"<t[hd][^>]*>(.*?)</t[hd]>", flags=re.S)
_TAG_RE = re.compile(r"<[^>]+>")
_HEADER_RE = re.compile(r'data-date-key="(\d{4}-\d{2}-\d{2})"')

_LABEL_MAP = {
    "Sales": "sales",
    "Operating Profit": "operating_profit",
    "Net Profit": "net_profit",
    "EPS in Rs": "eps",
}


def _clean_cell(text: str) -> str:
    text = _TAG_RE.sub("", text)
    return text.replace("&nbsp;", " ").strip()


def _parse_number(text: str) -> float | None:
    t = text.strip().replace(",", "").replace("%", "")
    if t in ("", "-", "—"):
        return None
    negative = False
    if t.startswith("(") and t.endswith(")"):
        negative = True
        t = t[1:-1]
    try:
        value = float(t)
    except ValueError:
        return None
    return -value if negative else value


def _extract_tables(html: str) -> list[str]:
    tables = []
    for marker in re.finditer(r"data-result-table", html):
        start = html.find("<table", marker.start())
        if start == -1:
            continue
        end = html.find("</table>", start)
        if end != -1:
            tables.append(html[start:end])
    return tables


def parse_screener_tables(html: str, symbol: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (quarterly, annual) DataFrames with columns
    symbol, period_end (date), sales, operating_profit, net_profit, eps."""
    quarterly_rows: list[dict] = []
    annual_rows: list[dict] = []
    for table in _extract_tables(html):
        headers = _HEADER_RE.findall(table)
        if len(headers) < 2:
            continue
        months = {int(h[5:7]) for h in headers}
        is_annual = months == {3}
        values: dict[str, list[float | None]] = {}
        for row_html in _ROW_RE.findall(table):
            cells = [_clean_cell(c) for c in _CELL_RE.findall(row_html)]
            if len(cells) < 2:
                continue
            label = cells[0].rstrip("+").strip()
            field = _LABEL_MAP.get(label)
            if field is None:
                continue
            values[field] = [_parse_number(c) for c in cells[1:]]
        if "sales" not in values:
            continue
        target = annual_rows if is_annual else quarterly_rows
        for j, header in enumerate(headers):
            rec = {
                "symbol": symbol,
                "period_end": date.fromisoformat(header),
                "sales": values.get("sales", [])[j] if j < len(values.get("sales", [])) else None,
                "operating_profit": values.get("operating_profit", [])[j]
                if j < len(values.get("operating_profit", []))
                else None,
                "net_profit": values.get("net_profit", [])[j]
                if j < len(values.get("net_profit", []))
                else None,
                "eps": values.get("eps", [])[j] if j < len(values.get("eps", [])) else None,
            }
            if rec["sales"] is None and rec["net_profit"] is None:
                continue  # period not reported yet
            target.append(rec)
    quarterly = pd.DataFrame(
        quarterly_rows,
        columns=["symbol", "period_end", "sales", "operating_profit", "net_profit", "eps"],
    )
    annual = pd.DataFrame(
        annual_rows,
        columns=["symbol", "period_end", "sales", "operating_profit", "net_profit", "eps"],
    )
    return quarterly, annual


def fetch_screener_company(
    symbol: str, session_get, timeout: int = 30
) -> tuple[pd.DataFrame, pd.DataFrame]:
    from urllib.parse import quote

    url = f"https://www.screener.in/company/{quote(symbol, safe='')}/consolidated/"
    headers = {"User-Agent": "QuantEdgeAI/1.0 (personal research; contact: jdevender007@gmail.com)"}
    resp = session_get(url, headers=headers, timeout=timeout)
    if resp.status_code != 200:
        raise ProviderError(f"Screener HTTP {resp.status_code} for {symbol}")
    return parse_screener_tables(resp.text, symbol)
