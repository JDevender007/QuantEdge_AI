"""P7b - FinBERT re-score of the corpus + incremental-value re-test.

Re-scores every stored article with FinBERT (GPU when available), saves the
re-scored corpus to a NEW file (the original lexicon-scored store is never
modified), then runs the same incremental-value protocol in memory.

Usage:  py -3.12 scripts/p7b_finbert_rescore.py
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from quantedge.models.config import load_models_config  # noqa: E402
from quantedge.news.pipeline import evaluate_incremental_value  # noqa: E402
from quantedge.news.sentiment import FinBERTScorer, score_articles  # noqa: E402
from quantedge.news.storage import NewsStore  # noqa: E402

OUT = ROOT / "experiments" / "2.0_phase1" / "reports" / "p7b_finbert_incremental.json"
RESCORED = ROOT / "data" / "news" / "scored_articles_finbert_v1.parquet"


def main() -> int:
    store = NewsStore(ROOT / "data")
    articles = store.load_all()
    print(f"articles to re-score: {len(articles)}")
    scorer = FinBERTScorer()
    rescored = score_articles(articles, scorer)
    rescored.to_parquet(RESCORED, engine="pyarrow", index=False)
    print(f"re-scored corpus saved (new file, original untouched): {RESCORED}")

    cfg = load_models_config(ROOT / "config")
    result = evaluate_incremental_value(ROOT / "data", list(cfg.symbols), articles=rescored)
    payload = {
        "generated_at": datetime.now(UTC).isoformat(),
        "scorer": scorer.name,
        "rescored_articles": int(len(rescored)),
        "rescored_path": str(RESCORED),
        "original_store": str(store.path),
        "protocol": result,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    print(f"written: {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
