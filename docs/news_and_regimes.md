# News Sentiment + Market Regimes (Phase 7)

## News sources — verified 2026-12-11 from this machine

| Source | Endpoint | Result | Limits |
|---|---|---|---|
| NSE corporate announcements (official) | `nseindia.com/api/corporate-announcements?index=equities` | HTTP 200, 20 latest items, parsed (symbol, subject, attachment text, IST timestamps → UTC) | Latest-first page only in this probe; no historical archive parameter verified. Forward collection only. |
| Economic Times RSS | `rssfeedstopstories.cms` | HTTP 200, 51 items | Recent top stories only; one stale 2019 evergreen item rides along (timestamps preserved as-is). |
| Moneycontrol RSS | `latestnews.xml` | HTTP 200, 15 items | Recent only. |
| Yahoo news search | `v1/finance/search?q=<symbol>` | 200; RELIANCE/INFY returned 10 each, TCS/HDFCBANK/ICICIBANK 0 in this probe | Recent only; unofficial endpoint (same caveat as Phase 2 data). |

First real collection: **106 unique articles** (dedupe by source URL/title
hash; re-runs add 0 duplicates — tested). Entity mapping by ticker/name
aliases matched 25 articles to the 5-stock universe (RELIANCE 13, INFY 11,
HDFCBANK 1, TCS/ICICIBANK 0). Sentiment means: pos 0.259 / neg 0.174 /
neu 0.567.

## FinBERT integration — verified working

`ProsusAI/finbert` via transformers on the RTX 3050 (GPU). One environment
hazard found and fixed in code: the shared env's TensorFlow/Keras 3 breaks
transformers' TF paths, so the scorer forces `USE_TF=0` before import.
Sanity scores: profit/outlook headline → positive 0.954; heavy-losses
headline → negative 0.966; holiday-unchanged headline → neutral 0.768.
A lexicon scorer exists only as a labelled fallback (`scorer_name` column
records which scorer produced each row; the real run used `finbert`).

## Sentiment features — causal by construction

`news.features.build_sentiment_features`: bar t sees only articles with
`published_at <= t` (daily bar timestamp = 09:15 IST session start), in
trailing 1d/7d windows (counts, mean pos−neg, prob means, hours since last
news, 7d change). Unit tests prove an article published after bar t is
invisible at t and visible at t+1. Caveat: historical bars before the
first real collection have ~no coverage and `hours_since_last_news` can
reflect stale feed items — sentiment features are trustworthy only from
collection start forward (Phase 11 paper trading will accumulate them).

## Incremental-value test — INCONCLUSIVE (documented negative)

Protocol implemented (`news evaluate-incremental`): identical purged splits,
Logistic Regression with Phase 3 features vs +sentiment, requiring ≥30
sentiment-covered rows per split. Result: **0 covered rows in every split**
(the newest articles fall on tail bars whose `direction_5` is NaN, and the
configured sources provide no 1-year archive). Verdict: **INCONCLUSIVE —
no claim that sentiment helps or hurts.** Do not force sentiment into any
ensemble (Phase 8) until forward-collected coverage exists.

## Regimes — fitted on train only, causal prediction

Inputs: ^NSEI realized vol (20), momentum (20), trend dist (SMA50), plus
^INDIAVIX (ingested via the Phase 2 pipeline, 99.6% alignment coverage).
Market-breadth inputs were **not** used: a 5-stock universe cannot measure
breadth honestly. Detectors are fitted on the train segment (127 rows) only.

| Detector | Transitions | Mean duration | Distribution highlights |
|---|---|---|---|
| Volatility rules (train vol quantiles) | 25 | 9.5 bars | LOW_VOL 96, SIDEWAYS 68, HIGH_VOL 28, BULL 28, BEAR 26 |
| KMeans (3 clusters) | 13 | 17.6 bars (median 3.5) | SIDEWAYS 182, BULL 42, BEAR 22 |
| HMM (3 comp., forward-filtered) | 141 | 1.7 bars | LOW_VOL 105, HIGH_VOL 72, BEAR 69 |

Conditional next-bar benchmark returns differ by regime (e.g. rule
BULL_TREND mean +0.30%/bar hit-rate 0.70 vs BEAR_TREND −0.25%/bar), but
counts are tiny (22–105) — descriptive, not predictive proof.

**Stability finding:** the HMM flickers (57% switch rate) on daily noisy
features despite causal filtering — raw HMM labels are unsuitable for
daily strategy switching without smoothing/min-duration logic. The rule
detector is the most stable; KMeans is stable on average but has
3-bar median runs. All three are saved causally in
`data/regimes/benchmark_regimes_v1.parquet` for Phase 8 to evaluate
carefully rather than assume.

Design fix during Phase 7: trend features use SMA50, not SMA200 — the
train segment has no complete SMA200 windows on 247 bars of data.
