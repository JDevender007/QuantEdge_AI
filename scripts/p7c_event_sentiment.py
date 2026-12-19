"""P7c - event-window sentiment variant (pre-registered).

Restricts sentiment aggregation to earnings/guidance announcements (same
causal windows), using the FinBERT-scored corpus copy read-only, then runs
the incremental-value protocol.

Usage:  py -3.12 scripts/p7c_event_sentiment.py
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from quantedge.models.config import load_models_config  # noqa: E402
from quantedge.news.features import (  # noqa: E402
    EVENT_CATEGORIES,
    EVENT_SENTIMENT_COLUMNS,
    build_event_sentiment_features,
)
from quantedge.news.pipeline import evaluate_incremental_value  # noqa: E402
from quantedge.news.storage import NewsStore  # noqa: E402

OUT = ROOT / "experiments" / "2.0_phase1" / "reports" / "p7c_event_sentiment.json"
FINBERT_STORE = ROOT / "data" / "news" / "scored_articles_finbert_v1.parquet"


def main() -> int:
    cfg = load_models_config(ROOT / "config")
    symbols = list(cfg.symbols)
    if FINBERT_STORE.is_file():
        articles = pd.read_parquet(FINBERT_STORE, engine="pyarrow")
        corpus = str(FINBERT_STORE)
    else:
        articles = NewsStore(ROOT / "data").load_all()
        corpus = "data/news/scored_articles.parquet (lexicon)"
    counts = articles["event_category"].value_counts()
    event_counts = {c: int(counts.get(c, 0)) for c in EVENT_CATEGORIES}
    print(f"corpus: {corpus} ({len(articles)} articles); event counts: {event_counts}")

    frames = []
    for symbol in symbols:
        bars_path = (
            ROOT / "data" / "processed" / "bars" / f"{symbol.replace('^', 'IDX_')}_1d.parquet"
        )
        if not bars_path.is_file():
            continue
        bars = pd.read_parquet(bars_path, engine="pyarrow")[["timestamp"]]
        frames.append(build_event_sentiment_features(bars, articles, symbol))

    result = evaluate_incremental_value(
        ROOT / "data",
        symbols,
        sentiment_frames=frames,
        sentiment_columns=EVENT_SENTIMENT_COLUMNS,
    )
    payload = {
        "generated_at": datetime.now(UTC).isoformat(),
        "corpus": corpus,
        "event_categories": list(EVENT_CATEGORIES),
        "event_article_counts": event_counts,
        "feature_columns": EVENT_SENTIMENT_COLUMNS,
        "protocol": result,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    print(f"written: {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
