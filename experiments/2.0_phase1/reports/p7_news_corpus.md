# P7 - News Corpus Unblock & Incremental-Value Test

Pre-registration context: `RESEARCH_ROADMAP.md` P7 was BLOCKED on corpus size
(106 scored articles in cycle 25 E5). This phase removes that block and runs
the existing incremental-value protocol for the first time on real coverage.

## 1. What unblocked it

1. **NSE corporate-announcements API supports date ranges.** The collector only
   fetched the latest list; `scripts/p7_news_backfill.py` backfills month by
   month (2019-01 .. 2026-12), filtering to the 50 configured universe symbols,
   scoring with the lexicon scorer, and appending through `NewsStore`
   (append-only, dedupe by `article_id`, existing articles never removed).
2. **Symbol attribution bug fixed.** `match_entities` only accepted a
   provider-supplied symbol if it was already in the 5-entry `ENTITY_ALIASES`
   map, so NSE announcements for 45 of 50 names were silently discarded.
   Provider symbols are now authoritative (`src/quantedge/news/schemas.py`,
   unit-tested).
3. **Forward collection scheduled**: automation `quantedge-news-collect-weekdays`
   runs `scripts/news_collect.ps1` weekdays 08:00 and 18:00 IST.

## 2. Corpus (after backfill)

- **66,715 articles**, 2019-01-01 .. 2026-12-19, **all 50 symbols** attributed.
- By year: 2019 6,167 · 2020 6,560 · 2021 7,923 · 2022 8,743 · 2023 10,153 ·
  2024 11,401 · 2025 8,025 · 2026 7,743.
- Event categories: other 46,232 · regulatory 8,101 · earnings 4,998 ·
  management_change 3,106 · deal 2,324 · corporate_action 1,393 · contract 324 ·
  litigation 212.
- Scorer: lexicon fallback 66,609 · FinBERT 106 (bulk FinBERT re-scoring is a
  possible later step; `scorer_name` is stored per article).
- Source: NSE announcements (public, free) + the existing RSS/Yahoo feeds.

Sentiment feature files were rebuilt for all 50 symbols: **41.62%** of
193,207 bars have news in the trailing 7 days (80,407 rows).

## 3. Incremental-value protocol (the actual P7 test)

`quantedge news evaluate-incremental` - same purged splits, Logistic
Regression, features vs features+sentiment (`p7_incremental_value.json`):

| Split | Coverage (news rows / rows) | Without sentiment bacc | With sentiment bacc | Delta |
|---|---|---|---|---|
| train | 8,368 / 83,335 | | | |
| val | 26,502 / 38,511 | 0.3750 (PF 1.137) | 0.3708 (PF 1.063) | **−0.0042** |
| test | 31,797 / 39,282 | 0.3711 (PF 0.898) | 0.3682 (PF 0.848) | −0.0029 |

**Verdict: KILL.** Sentiment features lower balanced accuracy on validation
(pre-registered selection split) and on test; profit factor drops in both.
The corpus limit is gone, but the sentiment signal does not add value in this
protocol.

## 4. Caveats / what could change the verdict

- 99.8% of scores come from the lexicon fallback, not FinBERT - a re-score with
  FinBERT is the obvious next variant.
- NSE filings are mostly routine ("other"); an earnings/guidance-only slice is
  a different, narrower hypothesis.
- Aggregation is a 1d/7d window per symbol; event-window features may behave
  differently.
- One protocol (LR, all features) - but the direction is consistent across
  val and test, so it is not a borderline call.

## 5. Artifacts

- `scripts/p7_news_backfill.py`, `scripts/news_collect.ps1`
- `experiments/2.0_phase1/reports/p7_news_backfill.json` (per-month log)
- `experiments/2.0_phase1/reports/p7_incremental_value.json` (protocol output)
- `src/quantedge/news/schemas.py` (attribution fix) + `tests/unit/test_news.py`

## 6. FinBERT re-score variant (P7b)

All 66,715 articles were re-scored with FinBERT on the RTX 3050 and saved to a
NEW file (`data/news/scored_articles_finbert_v1.parquet`); the lexicon-scored
store was not modified. The incremental-value protocol was re-run in memory
(`scripts/p7b_finbert_rescore.py`, `p7b_finbert_incremental.json`):

| Split | Without sentiment | Lexicon sentiment | FinBERT sentiment |
|---|---|---|---|
| val bacc | 0.3750 | 0.3708 | 0.3703 |
| val PF | 1.137 | 1.063 | 1.006 |
| test bacc | 0.3711 | 0.3682 | 0.3680 |
| test PF | 0.898 | 0.848 | 0.844 |

**FinBERT does not rescue the signal**: the delta is still negative
(val balanced accuracy −0.0047) and slightly worse than the lexicon on PF.
The P7 verdict remains KILL with both scorers.

## 7. Event-window variant (P7c)

Only earnings/guidance announcements enter the aggregation (same causal
windows; FinBERT corpus read-only; 4,998 earnings + 25 guidance articles;
val coverage 4,914 news rows). Pre-registered config
`experiments/2.0_phase1/configs/p7c_event_sentiment.yaml`:

| Split | Without sentiment | Event-window sentiment |
|---|---|---|
| val bacc | 0.3750 | 0.3755 (**+0.0005**) |
| val PF | 1.137 | 1.095 (**−0.042**) |
| test bacc | 0.3711 | 0.3724 |
| test PF | 0.898 | 0.895 |

**KILL**: accuracy ticks up but profit factor falls on validation (the
pre-registered rule requires both). Event filtering did not turn sentiment
into a usable feature either.


