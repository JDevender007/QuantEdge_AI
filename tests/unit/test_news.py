"""News ingestion/sentiment feature tests (fixture payloads, no network)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from quantedge.news.features import build_sentiment_features
from quantedge.news.providers import parse_nse_announcements, parse_rss_feed, parse_yahoo_search
from quantedge.news.schemas import NewsArticle, classify_event, match_entities
from quantedge.news.sentiment import LexiconScorer
from quantedge.news.storage import NewsStore, articles_to_frame

IST = ZoneInfo("Asia/Kolkata")
INGEST = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)


def test_match_entities_and_event_classification():
    assert match_entities("Reliance Industries announced a dividend") == ["RELIANCE"]
    assert match_entities("Infosys and ICICI Bank signed a contract") == ["ICICIBANK", "INFY"]
    # Provider-supplied symbols are authoritative even outside the alias map.
    assert match_entities("routine filing", ["ADANIENT"]) == ["ADANIENT"]
    assert match_entities("x", ["M&M.NS", ""]) == ["M&M"]
    assert classify_event("Board approved quarterly results and dividend") == "earnings"
    assert classify_event("CFO resignation tendered") == "management_change"


def test_parse_nse_announcements():
    payload = [
        {
            "symbol": "RELIANCE",
            "sm_name": "Reliance Industries Limited",
            "desc": "Dividend",
            "attchmntText": "Board declared a dividend of Rs 10 per share",
            "sort_date": "2026-12-11 10:00:00",
            "seq_id": "12345",
            "attchmntFile": "https://example.com/a.pdf",
        }
    ]
    articles = parse_nse_announcements(payload, INGEST)
    assert len(articles) == 1
    a = articles[0]
    assert a.symbols == ["RELIANCE"]
    # 10:00 IST -> 04:30 UTC
    assert a.published_at == datetime(2026, 12, 11, 4, 30, tzinfo=UTC)
    assert a.event_category == "corporate_action"
    assert a.article_id.startswith("nse_12345")


def test_parse_rss_feed():
    xml = """<rss version="2.0"><channel>
      <item><title>Infosys wins large contract</title><link>https://example.com/1</link>
      <description>Infosys bagged a work order worth contract value</description>
      <pubDate>Fri, 11 Dec 2026 09:30:00 +0530</pubDate></item>
      <item><title>Markets end flat</title><link>https://example.com/2</link>
      <description>Benchmarks closed little changed</description>
      <pubDate>Fri, 11 Dec 2026 15:30:00 +0530</pubDate></item>
    </channel></rss>"""
    articles = parse_rss_feed(xml, "test_rss", INGEST)
    assert len(articles) == 2
    assert articles[0].symbols == ["INFY"]
    assert articles[0].published_at == datetime(2026, 12, 11, 4, 0, tzinfo=UTC)
    assert articles[1].symbols == []


def test_parse_yahoo_search():
    payload = {
        "news": [
            {
                "title": "HDFC Bank shares rally after strong profit",
                "uuid": "abc-1",
                "publisher": "ExampleWire",
                "link": "https://example.com/n",
                "providerPublishTime": 1765500000,
                "relatedTickers": ["HDFCBANK.NS"],
            }
        ]
    }
    articles = parse_yahoo_search(payload, "HDFCBANK", INGEST)
    assert articles[0].symbols == ["HDFCBANK"]
    assert articles[0].published_at.tzinfo is not None


def test_naive_published_at_rejected():
    from quantedge.core.exceptions import DataQualityError

    with pytest.raises(DataQualityError):
        NewsArticle(source="x", title="t", published_at=datetime(2026, 1, 1))


def test_store_deduplication(tmp_path):
    article = NewsArticle(
        source="rss",
        title="Reliance growth story",
        body="strong profit growth",
        url="https://example.com/dup",
        published_at=datetime(2026, 12, 11, tzinfo=UTC),
        symbols=["RELIANCE"],
        ingestion_timestamp=INGEST,
    )
    frame = articles_to_frame([article])
    frame["sentiment_positive"] = 0.8
    frame["sentiment_negative"] = 0.1
    frame["sentiment_neutral"] = 0.1
    frame["scorer_name"] = "lexicon_fallback"
    store = NewsStore(tmp_path)
    first = store.append_articles(frame.copy())
    second = store.append_articles(frame.copy())
    assert first["added"] == 1
    assert second["added"] == 0 and second["duplicates_skipped"] == 1
    assert len(store.load_all()) == 1


def test_lexicon_scorer_direction():
    scorer = LexiconScorer()
    out = scorer.score(
        [
            "profit growth strong record beat guidance",
            "loss fraud penalty resignation decline",
            "company scheduled its annual meeting on tuesday",
        ]
    )
    assert out["sentiment_positive"].iloc[0] > out["sentiment_negative"].iloc[0]
    assert out["sentiment_negative"].iloc[1] > out["sentiment_positive"].iloc[1]
    assert out["sentiment_neutral"].iloc[2] > 0.3


def _bars(days):
    return pd.DataFrame(
        {
            "timestamp": [
                (datetime(2026, 1, 5, 9, 15, tzinfo=IST) + timedelta(days=i)).astimezone(UTC)
                for i in range(days)
            ]
        }
    )


def _article(pub_local: datetime, pos: float, neg: float) -> dict:
    return {
        "article_id": f"a{pub_local.isoformat()}",
        "source": "fixture",
        "title": "Reliance news",
        "body": "",
        "url": "",
        "publisher": "fixture",
        "published_at": pub_local.astimezone(UTC),
        "symbols": "RELIANCE",
        "event_category": "other",
        "ingestion_timestamp": INGEST,
        "sentiment_positive": pos,
        "sentiment_negative": neg,
        "sentiment_neutral": max(0.0, 1.0 - pos - neg),
        "scorer_name": "fixture",
    }


def test_sentiment_features_causal():
    bars = _bars(4)  # Jan5..Jan8 09:15 IST
    articles = pd.DataFrame(
        [
            _article(
                datetime(2026, 1, 5, 20, 0, tzinfo=IST), 0.8, 0.1
            ),  # after Jan5 bar, before Jan6
            _article(
                datetime(2026, 1, 6, 15, 0, tzinfo=IST), 0.1, 0.8
            ),  # after Jan6 bar, before Jan7
            _article(
                datetime(2026, 1, 9, 10, 0, tzinfo=IST), 0.9, 0.05
            ),  # after all bars: never included
        ]
    )
    feats = build_sentiment_features(bars, articles, "RELIANCE")
    assert feats["news_count_7d"].tolist() == [0, 1, 2, 2]
    # Jan6 bar sees only the first article: sentiment = 0.8-0.1
    assert feats["news_sentiment_7d"].iloc[1] == pytest.approx(0.7)
    # Jan7 sees both: mean(0.7, -0.7) = 0
    assert feats["news_sentiment_7d"].iloc[2] == pytest.approx(0.0)
    # hours since Jan5 20:00 IST at Jan6 09:15 IST bar = 13.25h
    assert feats["hours_since_last_news"].iloc[1] == pytest.approx(13.25)
