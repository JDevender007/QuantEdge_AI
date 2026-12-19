"""News article schema and entity/event helpers (Phase 7)."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime

from quantedge.core.exceptions import DataQualityError

# Canonical symbol -> name aliases for entity matching in headlines.
ENTITY_ALIASES: dict[str, list[str]] = {
    "RELIANCE": ["reliance industries", "reliance"],
    "TCS": ["tata consultancy", "tcs"],
    "HDFCBANK": ["hdfc bank"],
    "INFY": ["infosys"],
    "ICICIBANK": ["icici bank"],
}

_EVENT_KEYWORDS: list[tuple[str, list[str]]] = [
    (
        "earnings",
        ["result", "earnings", "profit", "quarterly", "q1", "q2", "q3", "q4", "revenue", "eps"],
    ),
    (
        "management_change",
        ["resignation", "appointed", "ceo", "cfo", "director", "md ", "chairman"],
    ),
    ("deal", ["merger", "acquisition", "acquires", "stake sale", "buyback", "demerger"]),
    ("regulatory", ["sebi", "rbi", "regulatory", "penalty", "show cause", "compliance"]),
    ("contract", ["order win", "contract", "bagged", "work order", "loi"]),
    ("corporate_action", ["dividend", "bonus", "split", "rights issue", "record date"]),
    ("litigation", ["litigation", "lawsuit", "court", "arbitration", "dispute"]),
    ("guidance", ["guidance", "outlook", "raised its", "lowered"]),
]


def classify_event(text: str) -> str:
    lowered = f" {text.lower()} "
    for category, keywords in _EVENT_KEYWORDS:
        if any(k in lowered for k in keywords):
            return category
    return "other"


def match_entities(text: str, extra_symbols: list[str] | None = None) -> list[str]:
    symbols: set[str] = set()
    lowered = text.lower()
    for symbol, aliases in ENTITY_ALIASES.items():
        for alias in aliases:
            if re.search(rf"\b{re.escape(alias)}\b", lowered):
                symbols.add(symbol)
                break
    for raw in extra_symbols or []:
        # Provider-supplied symbols come from the source's own metadata
        # (NSE symbol field, Yahoo tickers) and are authoritative: trust
        # them even when absent from ENTITY_ALIASES (2.0 P7 fix - the old
        # gate silently dropped 45 of the 50 universe names).
        cleaned = str(raw).upper().replace(".NS", "").replace(".BO", "").strip()
        if cleaned:
            symbols.add(cleaned)
    return sorted(symbols)


def make_article_id(source: str, url: str, title: str) -> str:
    key = f"{source}|{url or title.strip().lower()}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]


@dataclass(frozen=True)
class NewsArticle:
    source: str
    title: str
    published_at: datetime  # timezone-aware UTC
    url: str = ""
    body: str = ""
    publisher: str = ""
    symbols: list[str] = field(default_factory=list)
    event_category: str = "other"
    ingestion_timestamp: datetime | None = None
    article_id: str = ""

    def __post_init__(self):
        if self.published_at.tzinfo is None:
            raise DataQualityError("published_at must be timezone-aware (UTC canonical)")
        if not self.article_id:
            object.__setattr__(
                self, "article_id", make_article_id(self.source, self.url, self.title)
            )
        if not self.event_category or self.event_category == "other":
            object.__setattr__(
                self, "event_category", classify_event(f"{self.title} {self.body} {self.source}")
            )

    def to_dict(self) -> dict:
        return {
            "article_id": self.article_id,
            "source": self.source,
            "title": self.title,
            "body": self.body,
            "url": self.url,
            "publisher": self.publisher,
            "published_at": self.published_at,
            "symbols": ",".join(self.symbols),
            "event_category": self.event_category,
            "ingestion_timestamp": self.ingestion_timestamp,
        }
