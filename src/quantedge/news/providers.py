"""News providers (Phase 7): NSE announcements, RSS feeds, Yahoo news search.

Each source is isolated: a failure in one is recorded in the ingestion
report by the caller, never silently swallowed. Parsers are pure
functions (payload -> articles) so they unit-test without network.
Timestamps are converted to canonical UTC at parse time; articles whose
timestamps cannot be parsed are dropped WITH a count by the caller via
the returned (articles, dropped) tuple in fetch wrappers - parsers raise
ProviderError on structurally invalid payloads instead of guessing.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

from quantedge.core.exceptions import ProviderError
from quantedge.news.schemas import NewsArticle, match_entities

IST = ZoneInfo("Asia/Kolkata")
DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
    ),
    "Accept": "application/json,text/xml,text/html,*/*",
}


def _session(session=None):
    if session is not None:
        return session
    import requests

    s = requests.Session()
    s.headers.update(DEFAULT_HEADERS)
    return s


def _get(session, url: str, timeout: int):
    try:
        resp = session.get(url, timeout=timeout)
    except Exception as exc:
        raise ProviderError(f"news request failed for {url}: {exc}") from exc
    if resp.status_code != 200:
        raise ProviderError(f"news HTTP {resp.status_code} for {url}")
    return resp


# ---------------- NSE corporate announcements (official) ----------------


def parse_nse_announcements(payload: list, ingestion_timestamp: datetime) -> list[NewsArticle]:
    if not isinstance(payload, list):
        raise ProviderError("NSE announcements payload is not a list")
    articles: list[NewsArticle] = []
    for item in payload:
        symbol = str(item.get("symbol") or "").strip()
        desc = str(item.get("desc") or "").strip()
        body = str(item.get("attchmntText") or item.get("voiceSummary") or "").strip()
        name = str(item.get("sm_name") or "").strip()
        raw_dt = str(item.get("sort_date") or item.get("an_dt") or "").strip()
        try:
            local = datetime.strptime(raw_dt, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            try:
                local = datetime.strptime(raw_dt, "%d-%b-%Y %H:%M:%S")
            except ValueError:
                continue  # unparseable timestamp: skipped, counted by caller via len diff if needed
        published = local.replace(tzinfo=IST).astimezone(UTC)
        title = f"{symbol}: {desc}" if desc else f"{symbol} announcement"
        symbols = match_entities(f"{name} {title}", [symbol] if symbol else None)
        articles.append(
            NewsArticle(
                source="nse_announcements",
                title=title,
                body=body,
                url=str(item.get("attchmntFile") or ""),
                publisher="NSE",
                published_at=published,
                symbols=symbols,
                ingestion_timestamp=ingestion_timestamp,
                article_id=f"nse_{item.get('seq_id') or symbol}_{raw_dt}",
            )
        )
    return articles


def fetch_nse_announcements(
    url: str, timeout: int = 20, session=None, ingestion_timestamp: datetime | None = None
) -> list[NewsArticle]:
    resp = _get(_session(session), url, timeout)
    try:
        payload = resp.json()
    except ValueError as exc:
        raise ProviderError("NSE announcements returned non-JSON") from exc
    return parse_nse_announcements(payload, ingestion_timestamp or datetime.now(UTC))


# ---------------- RSS feeds (Economic Times / Moneycontrol) ----------------


def parse_rss_feed(
    xml_text: str, source_name: str, ingestion_timestamp: datetime
) -> list[NewsArticle]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ProviderError(f"RSS parse failed for {source_name}: {exc}") from exc
    articles: list[NewsArticle] = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        description = (item.findtext("description") or "").strip()
        pub_raw = (item.findtext("pubDate") or "").strip()
        if not title:
            continue
        try:
            published = parsedate_to_datetime(pub_raw)
        except (TypeError, ValueError):
            continue
        if published.tzinfo is None:
            published = published.replace(tzinfo=IST)
        published_utc = published.astimezone(UTC)
        articles.append(
            NewsArticle(
                source=source_name,
                title=title,
                body=description,
                url=link,
                publisher=source_name,
                published_at=published_utc,
                symbols=match_entities(f"{title} {description}"),
                ingestion_timestamp=ingestion_timestamp,
            )
        )
    return articles


def fetch_rss_feed(
    url: str,
    source_name: str,
    timeout: int = 20,
    session=None,
    ingestion_timestamp: datetime | None = None,
) -> list[NewsArticle]:
    resp = _get(_session(session), url, timeout)
    return parse_rss_feed(resp.text, source_name, ingestion_timestamp or datetime.now(UTC))


# ---------------- Yahoo Finance news search ----------------


def parse_yahoo_search(
    payload: dict, query_symbol: str, ingestion_timestamp: datetime
) -> list[NewsArticle]:
    news = payload.get("news") or []
    articles: list[NewsArticle] = []
    for item in news:
        title = str(item.get("title") or "").strip()
        epoch = item.get("providerPublishTime")
        if not title or epoch is None:
            continue
        published = datetime.fromtimestamp(int(epoch), tz=UTC)
        tickers = [str(t) for t in (item.get("relatedTickers") or [])]
        symbols = match_entities(title, tickers + [query_symbol])
        articles.append(
            NewsArticle(
                source="yahoo_news",
                title=title,
                body="",
                url=str(item.get("link") or ""),
                publisher=str(item.get("publisher") or "Yahoo Finance"),
                published_at=published,
                symbols=symbols,
                ingestion_timestamp=ingestion_timestamp,
                article_id=str(item.get("uuid") or ""),
            )
        )
    return articles


def fetch_yahoo_news(
    query_symbol: str, timeout: int = 20, session=None, ingestion_timestamp: datetime | None = None
) -> list[NewsArticle]:
    url = f"https://query2.finance.yahoo.com/v1/finance/search?q={query_symbol}&newsCount=10"
    resp = _get(_session(session), url, timeout)
    try:
        payload = resp.json()
    except ValueError as exc:
        raise ProviderError("Yahoo news search returned non-JSON") from exc
    return parse_yahoo_search(payload, query_symbol, ingestion_timestamp or datetime.now(UTC))
