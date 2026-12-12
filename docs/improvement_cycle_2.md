# Improvement Cycle 2 (2026-12-12): 10y data, NIFTY-50 universe, VIX features, walk-forward

## What changed

- **Data:** daily history 1y → **10y** (2,472 bars/symbol) for ^NSEI + all
  current NIFTY-50 constituents (Wikipedia list fetched 2026-12-12 after
  NSE's constituent API 404'd; source + survivorship caveat recorded in
  `config/universe.yaml`). Shorter listings have less history
  (JIOFIN 817, ETERNAL 1,332, MAXHEALTH 1,561 bars). India VIX fetched 10y.
- **Features v2:** +2 India-VIX features (`india_vix`, `india_vix_change_5d`),
  61 registered features. Old v1 datasets remain on disk for reference.
- **Models config** now defaults to the 50-symbol universe.
- **Walk-forward ML** (`models/walkforward.py`): validation-only grid
  selection (LogReg C∈{0.01…10} → C=0.01; LightGBM lr/leaves → 0.05/31),
  then expanding-window folds with per-symbol purge — test never touched
  by selection.

## Results (all still no validated edge)

Single-split (60/20/20, purged), pooled 50 stocks:

| Model family | Val bal-acc | Test bal-acc | Test sim net |
|---|---|---|---|
| ML best (LogReg) | 0.368 | 0.367 | −8.03% |
| ML others | 0.34–0.37 | 0.34–0.36 | −4.2% … −18.1% |
| Deep (all arch) | 0.34–0.41 | 0.33–0.36 | −17.4% … +2.1% (LSTM60) |
| Ensemble weighted | 0.351 | 0.341 | −4.24% (gate rejected on val) |
| Ensemble stacking | 0.460* | 0.368 | −6.26% |

\* stacking val is meta-in-sample. Majority baseline test sim: +7.32%
(always-long won in the recent bull test window).

Walk-forward pooled OOF (last 40% ≈ 4y, retrained per fold):
LogReg bal-acc 0.365 (folds 0.361–0.379), sim **−34.8%**;
LightGBM bal-acc 0.365 (best macro-F1 0.360), sim **−14.8%**.
Consistent weak classification signal that does not survive
positioning + costs. Deep best epochs remain 0–1 even at 5× data.

**Correction (PIT cycle):** the first PIT walk-forward run pooled
per-symbol fold windows spanning different calendar eras into one
simulation, producing a spurious +2,599% LightGBM figure. Diagnosis
showed no train/test leakage (0 overlapping symbols) but the pooled
panel chained single-name days from different eras — not a tradable
portfolio. Walk-forward was rewritten with **global calendar folds**
(35-day purge buffer, inner-split hyperparameter selection that
cannot touch fold data). Corrected pooled OOF: LogReg bal-acc 0.367,
sim **−28.3%**; LightGBM bal-acc 0.362, sim **−29.1%**. The weak
classification signal (~0.36) is consistent across folds; the
tradable result is negative. The spurious figure is retained here
only as a documented methodology warning.

Event backtests @₹100k (risk-sized, costs in):
- Swing 50-stock: 102 trades, PF 1.04, +0.54% total (exposure ~small;
  ^NSEI +217% over the decade). Walk-forward folds (first 817 bars,
  shortest-listing truncated): fold0 PF 1.56 (+3.13%), folds 1–3 negative.
- Positional: 35 trades, **PF 1.75, +2.78%** — first PF>1.2 strategy
  result, BUT on a survivorship-biased universe (current constituents
  backfilled 10y) with 35 trades and tiny exposure. Not an edge claim;
  stays disabled pending point-in-time universe validation.
- Intraday unchanged (same 1mo 5m data): PF 0.74.

## Caveats that bound every number above

1. Current-constituent universe backfilled 10y = survivorship bias
   inflating especially momentum/positional results.
2. Single-split test window is the most recent ~2y bull regime —
   short-biased models are punished there regardless of skill.
3. Event-engine capital returns are diluted by 0.25% risk sizing and
   the 2-position cap; per-trade PF is the cleaner signal-quality read.
4. Walk-forward strategy folds truncate to the shortest listing (817 bars).

## Verdict

More/better data and proper walk-forward protocol **strengthened the
negative conclusion**: weak classification signal (~0.35–0.37 balanced
accuracy OOF) exists in places, but no candidate converts it into
net-of-cost profit vs baselines. Next levers, in order: point-in-time
constituent history, point-in-time fundamentals, longer paper
accumulation, and only then larger model searches.

---

## Addendum — Point-in-time universe cycle (2026-12-12, commit after 3372a33)

Membership history built from Wikipedia NIFTY 50 revision snapshots
(quarterly, 2016-09-30…2026-12-31; 42 snapshots, 93 intervals,
85 unique symbols; `config/universe_history.csv`). Quarterly
granularity approximates official effective dates (documented in the
module). Historical-only symbols downloaded 10y: 25/35 ok; 10 delisted/
renamed tickers (CAIRN, HDFC, HPCL, LTIM, ZOMATO, ULTRATECH, …) have no
Yahoo data and contribute no rows — a stated gap.

PIT integration: ML panel auto-filters to member-on-date rows over all
ever-member symbols with data (74 symbols, ~117k rows); backtester
gates signals by membership on the signal date (swing PIT run dropped
6,453 non-member signals).

| Evaluation (PIT) | Result |
|---|---|
| ML single-split | Test bal-acc 0.34–0.37; LogReg val-gate approved, test sim −4.58%; all ML sims negative (majority +5.86%) |
| Deep (all arch) | Test bal-acc 0.354–0.372; GRU test sim +14.90% (PF 1.24) and TCN +5.32%, but both **fail the validation gate** (val PF 0.95/0.85); LSTM/Transformer negative. Best epochs 0–2 everywhere. |
| Ensemble (9 eligible) | Gate **rejected on validation** (PF 0.87); test: equal +5.88%, weighted −5.35%, stacking −4.49%, regime-aware −7.99% |
| Swing event (PIT-gated) | 105 trades, PF 0.79, −3.01% |
| Positional event (PIT-gated) | 63 trades, **PF 0.69, −3.03%** — the pre-PIT PF 1.75 was survivorship bias, as suspected. Stays disabled. |

Updated verdict: point-in-time correctness **removes** the one
positive-looking strategy result and leaves classification at
~0.35–0.37 balanced accuracy with no net-of-cost tradable edge in
any family. Remaining levers: point-in-time fundamentals, longer
paper accumulation (clock not yet started), and — only with those
in place — larger model searches.
