"""P7 unblock - historical NSE announcement backfill (QUANTEDGE AI 2.0).

The news corpus was the binding limit for P7 (only ~100 articles). The NSE
corporate-announcements API accepts date ranges, so this backfills the
archive month by month, keeping ONLY announcements for the configured
universe symbols and appending them through the normal NewsStore (dedupe by
article_id, existing articles are never removed).

Scoped by design: universe symbols only, lexicon scoring by default (bulk
FinBERT re-scoring can follow later; scorer_name is stored per article).

Usage:
  py -3.12 scripts/p7_news_backfill.py --start 2025-01 --end 2025-01   # probe
  py -3.12 scripts/p7_news_backfill.py --start 2019-01 --end 2026-12   # full
"""

from __future__ import annotations

import argparse
import calendar
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from quantedge.models.config import load_models_config  # noqa: E402
from quantedge.news.pipeline import score_articles  # noqa: E402
from quantedge.news.providers import fetch_nse_announcements  # noqa: E402
from quantedge.news.sentiment import LexiconScorer  # noqa: E402
from quantedge.news.storage import NewsStore, articles_to_frame  # noqa: E402

NSE_URL = "https://www.nseindia.com/api/corporate-announcements?index=equities"
PROGRESS = ROOT / "experiments" / "2.0_phase1" / "reports" / "p7_news_backfill.json"


def month_windows(start: str, end: str) -> list[tuple[int, int]]:
    y0, m0 = (int(x) for x in start.split("-"))
    y1, m1 = (int(x) for x in end.split("-"))
    out = []
    y, m = y0, m0
    while (y, m) <= (y1, m1):
        out.append((y, m))
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", default="2019-01")
    parser.add_argument("--end", default="2026-12")
    parser.add_argument("--sleep", type=float, default=1.5)
    parser.add_argument("--timeout", type=int, default=40)
    args = parser.parse_args()

    cfg = load_models_config(ROOT / "config")
    universe = set(cfg.symbols)
    store = NewsStore(ROOT / "data")
    before = len(store.load_all())
    scorer = LexiconScorer()
    print(f"universe {len(universe)} symbols; store before {before} articles")

    months: dict[str, dict] = {}
    added_total = 0
    for year, month in month_windows(args.start, args.end):
        key = f"{year}-{month:02d}"
        last_day = calendar.monthrange(year, month)[1]
        url = (
            f"{NSE_URL}&from_date=01-{month:02d}-{year}&to_date={last_day:02d}-{month:02d}-{year}"
        )
        entry: dict = {"fetched": 0, "in_universe": 0, "added": 0, "status": "ok"}
        try:
            articles = fetch_nse_announcements(
                url, timeout=args.timeout, ingestion_timestamp=datetime.now(UTC)
            )
            entry["fetched"] = len(articles)
            kept = [a for a in articles if set(a.symbols) & universe]
            entry["in_universe"] = len(kept)
            if kept:
                frame = articles_to_frame(kept)
                frame = frame.drop_duplicates(subset=["article_id"], keep="first")
                frame = score_articles(frame, scorer)
                summary = store.append_articles(frame)
                entry["added"] = int(summary["added"])
                entry["duplicates_skipped"] = int(summary["duplicates_skipped"])
                added_total += entry["added"]
        except Exception as exc:  # recorded, retried once
            entry["status"] = f"failed: {type(exc).__name__}: {exc}"
            time.sleep(2.0)
            try:
                articles = fetch_nse_announcements(
                    url, timeout=args.timeout, ingestion_timestamp=datetime.now(UTC)
                )
                kept = [a for a in articles if set(a.symbols) & universe]
                entry.update(
                    fetched=len(articles), in_universe=len(kept), status="ok (retry)"
                )
                if kept:
                    frame = score_articles(
                        articles_to_frame(kept).drop_duplicates(
                            subset=["article_id"], keep="first"
                        ),
                        scorer,
                    )
                    summary = store.append_articles(frame)
                    entry["added"] = int(summary["added"])
                    added_total += entry["added"]
            except Exception as exc2:
                entry["status"] = f"failed twice: {type(exc2).__name__}: {exc2}"
        months[key] = entry
        print(
            f"{key}: fetched {entry['fetched']}, in-universe {entry['in_universe']}, "
            f"added {entry['added']} [{entry['status']}]"
        )
        PROGRESS.parent.mkdir(parents=True, exist_ok=True)
        PROGRESS.write_text(
            json.dumps(
                {
                    "generated_at": datetime.now(UTC).isoformat(),
                    "range": [args.start, args.end],
                    "universe_size": len(universe),
                    "store_before": before,
                    "added_total": added_total,
                    "months": months,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        time.sleep(args.sleep)

    after = len(store.load_all())
    print(f"done: store {before} -> {after} (+{added_total}); progress in {PROGRESS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
