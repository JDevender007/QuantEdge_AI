"""News storage with deduplication (Phase 7).

Scored articles live in data/news/scored_articles.parquet (git-ignored).
append_articles() merges by article_id, keeping the first-seen record,
so re-running ingestion never duplicates an article.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from quantedge.news.schemas import NewsArticle

COLUMNS = [
    "article_id",
    "source",
    "title",
    "body",
    "url",
    "publisher",
    "published_at",
    "symbols",
    "event_category",
    "ingestion_timestamp",
    "sentiment_positive",
    "sentiment_negative",
    "sentiment_neutral",
    "scorer_name",
]


class NewsStore:
    def __init__(self, data_dir: Path | str):
        self.path = Path(data_dir) / "news" / "scored_articles.parquet"

    def load_all(self) -> pd.DataFrame:
        if not self.path.is_file():
            return pd.DataFrame(columns=COLUMNS)
        return pd.read_parquet(self.path, engine="pyarrow")

    def append_articles(self, scored: pd.DataFrame) -> dict:
        """Merge scored articles by article_id. Returns counts."""
        existing = self.load_all()
        before = len(existing)
        if scored.empty:
            return {"before": before, "after": before, "added": 0, "duplicates_skipped": 0}
        for col in COLUMNS:
            if col not in scored.columns:
                scored[col] = None
        combined = (
            scored[COLUMNS].copy()
            if existing.empty
            else pd.concat([existing, scored[COLUMNS]], ignore_index=True)
        )
        deduped = combined.drop_duplicates(subset=["article_id"], keep="first")
        deduped = deduped.sort_values("published_at", kind="stable").reset_index(drop=True)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        deduped.to_parquet(self.path, engine="pyarrow", index=False)
        return {
            "before": int(before),
            "after": int(len(deduped)),
            "added": int(len(deduped) - before),
            "duplicates_skipped": int(len(combined) - len(deduped)),
        }


def articles_to_frame(articles: list[NewsArticle]) -> pd.DataFrame:
    if not articles:
        cols = COLUMNS[:10]
        df = pd.DataFrame(columns=cols)
        return df
    return pd.DataFrame([a.to_dict() for a in articles], columns=COLUMNS[:10])
