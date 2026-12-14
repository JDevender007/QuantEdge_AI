# Improvement cycle 29 — deep history (2010), PIT membership to 2012, walk-forward verdict unchanged

Date: 2026-12-14 · Trigger: "continue developing" — extend the data back in
time, retrain the models walk-forward, evaluate predictions honestly.
Outcome: **data depth completed and audited; the extra 6 years of history did
not create a model edge — no promotion, verdict unchanged.**

## 1. What was done

### 1.1 Deep-history download (`--start` / `--end`)

- `data download --start 2010-01-01 [--end ISO]` (CLI → `run_download` →
  `ingest_symbol` → provider), all in `src/quantedge/{main,data/pipeline}.py`.
- **Yahoo fix:** `period1` without `period2` makes the chart endpoint answer
  `endDate = -1`; a start-only request now defaults `period2` to *now*
  (`data/providers/yahoo.py`). Yahoo `range=max` had also started returning
  **monthly** granularity — explicit `period1/period2` + `interval=1d` keeps
  daily bars.
- Regression tests: `tests/unit/test_cycle29_history.py` (7 tests: period1+2
  wiring, exact bounds, range fallback, end-only, pipeline passthrough, CLI
  parsing).
- Downloaded **1d bars from 2010-01-01 for all 76 instruments** (plus the 25
  historical members below): every symbol OK; shorter histories reflect
  genuine listing dates (JIOFIN 818 rows from 2023, ETERNAL 1,333 from 2021,
  BSE 2,435 from 2017).

### 1.2 Universe gap closed

25 historical NIFTY members held in `data/processed/bars` (ABB, ACC, WIPRO,
YESBANK, ZEEL, IOC, GAIL, …) were **not in `config/universe.yaml`**, so they
could never be re-downloaded — their bars silently stayed at the old 2016+
range (25 feature files started 2016-12-12). Added to the universe (membership
gating remains in `universe_history.csv`) and re-downloaded: all now 4,183
rows, 2010-01-04 → 2026-12-14.

### 1.3 PIT membership extended back to 2012-03-31

Wikipedia NIFTY 50 revision history, diagnosed era by era:

| Era | Page state | Handling |
|---|---|---|
| 2010-03 → 2011-12 | **no constituents table at all** | impossible — documented honest limit |
| 2012-03 | `Company \| Symbol` table | parsed directly (50 pairs) |
| 2012-06 → 2014-06 | company **names only** | name→symbol resolution |
| 2014-09 → 2015-12 | names + **BSE numeric codes** | names extracted; digit-only symbols rejected |
| 2016-03 → now | NSE symbols | parsed directly; joins the existing file |

Name→symbol dictionary built **only from good-era (name, symbol) pairs**
(2012-03, 2016+, current page), with strict normalization (HTML entities,
"I T C" acronyms, "(India)" suffixes, bidirectional token-subset match, unique
result required — ambiguity drops the name rather than guess). Fail-closed
gates before the CSV was touched:

- **join-set equality at 2016-09-30: 50/50** (same Wikipedia revision as the
  existing file's first snapshot);
- **zero probe mismatches** on 2017/2020/2024 dates vs the previous file;
- every bridge snapshot resolved ≥ 40 members or the run aborted.

Result: `config/universe_history.csv` **108 records, 98 symbols, earliest
effective_from 2012-03-31** (was 2016-09-30). Interval spot-checks match
independently known history (BEL added 2024, BRITANNIA out 2025, IOC out 2022,
ABB's two membership episodes, TITAN 2018, BAJFINANCE 2017).

Coverage effect on our 75 tracked symbols: **44,148 pre-2016-09 rows are now
PIT-kept** (was 0). 29 symbols have no pre-2016 membership — all genuine
post-2016 joiners (BSE 2018, ETERNAL 2025, JIOFIN 2025, BEL 2024, …), correctly
excluded. Residual honest limits: quarterly Wikipedia granularity can lag a
mid-quarter rebalance by up to ~3 months; a few ambiguous names (Ranbaxy
variants) were dropped rather than guessed.

### 1.4 Artifacts regenerated on 2010→2026

- features: 76 files; 68 start 2010-01-04 (SMA200 warmup now inside history);
  7 late starts are genuine listing dates.
- labels: regenerated (splits train/val/test per symbol unchanged in method).
- regimes: `benchmark_regimes_v1.parquet` **4,162 rows, 2010-01-04 →
  2026-12-14** (was ~2,400 rows from 2016).

## 2. Walk-forward retraining (6 folds, expanded window)

`models walkforward --folds 6` on the extended, PIT-filtered panel
(`reports/model_evaluation/walkforward_20261214T132155.json`), protocol
unchanged: global-calendar folds, 35-day purge, inner-split hyperparameter
selection, pooled out-of-fold calendar simulation **with costs**.

| model | inner train rows | pooled bal-acc | log-loss | pooled net (costs in) | PF/day | maxDD |
|---|---|---|---|---|---|---|
| logistic_regression | 67,345 → **92,207** | 0.365 | 1.103 | **−0.21%** (1,448 days) | 0.89 | −0.30% |
| lightgbm | 67,345 → **92,207** | 0.358 | 1.076 | **−0.50%** (1,448 days) | 0.79 | −0.55% |

Per-fold balanced accuracy (LR): 0.357, 0.373, 0.372, 0.361, 0.370, 0.369 —
stable, no decay, but no fold is individually convincing either.

### Comparison with the pre-extension run (4 folds, 2016+ data)

| model | bal-acc before → after | pooled net before → after |
|---|---|---|
| logistic_regression | 0.367 → 0.365 | −0.19% → −0.21% |
| lightgbm | 0.355 → 0.358 | −0.33% → −0.50% |

## 3. Honest verdict

- **+37% training data and +6 years of market history did not move the
  verdict.** Balanced accuracy sits at ~0.36 against a 0.33 chance baseline;
  after round-trip costs both models are net-negative out-of-fold, exactly as
  before.
- No model is promoted. Nothing here is a reason to change strategy
  allocation, risk caps, or the paper session — the paper swing session
  remains the genuine out-of-sample test (8–12 week window opened
  2026-12-14).
- What *did* improve is infrastructure integrity: deep-history download with
  a fixed Yahoo contract, universe completeness (25 symbols were quietly
  un-refreshable), PIT membership now covering 2012→2026 (44k previously
  discarded rows available to every future backtest), and regimes/features
  spanning the full history.

## 4. Files

- `src/quantedge/main.py`, `src/quantedge/data/pipeline.py` — `--start`/`--end`
- `src/quantedge/data/providers/yahoo.py` — period2 default-to-now fix
- `config/universe.yaml` — +25 historical members
- `config/universe_history.csv` — 2012-03-31 → present (backup of the old file:
  `config/universe_history_backup_20261214.csv`)
- `tests/unit/test_cycle29_history.py` — 7 regression tests
- `reports/model_evaluation/walkforward_20261214T132155.json` — 6-fold report
- `reports/data_quality/ingest_20261214T*.json` — deep-download quality reports

Suite: **205 passed** (198 + 7), ruff clean.
