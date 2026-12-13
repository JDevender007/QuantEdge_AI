# Improvement Cycle 4 (2026-12-13): adjusted price levels (v4) + paper clock live

## Features v4 — corporate-action-adjusted indicators

`build_features` now computes all indicators/returns on split/dividend
adjusted OHLC (scaled by `adj_close/close` per bar), while passthrough
OHLC columns remain RAW prices for execution. Swing/positional compare
adjusted levels and convert ATR stops back to raw scale
(`atr_raw = atr_adj × raw_close/adj_close`). Adjusted returns are
causal: the adjustment factor change is known at the ex-date bar.
66 registered features (61 v2 + 5 adj_log_ret). Tests: split-safety
(adj return equals pre-split series return while raw passthrough halves;
SMA computed on adjusted series).

## Re-evaluation results (PIT universe, v4 features)

| Evaluation | Result |
|---|---|
| ML single-split | LogReg test sim +2.56%, XGB −0.55%, LGBM −5.16%, CatBoost −4.77%, RF −12.4%; majority +5.86% still best; no gates pass |
| Walk-forward OOF | LogReg bal-acc 0.363, sim −24.3%; LGBM 0.354, sim −41.5% |
| Deep (all arch) | Test bal-acc 0.35–0.37; sims −10.4%…+13.7% (Transformer); **all gates fail** (best epochs still 0–4) |
| Ensemble | Gate rejected (val PF 0.95); equal-weight test +7.72% is the only positive candidate, below its own validation gate and not pre-registered as primary |
| Swing event (PIT, adj momentum) | 253 trades, PF 0.94, −1.91% |
| Positional event (PIT, adj trend + fund filter) | 51 trades, PF 1.13, +0.87% — still below the 1.2 investigation threshold, stays disabled |

Adjusted levels changed trade selection materially (swing signals
105 → 253 trades) but not the verdict: expectancy after costs remains
≤ ~0 with no validation-gate pass anywhere.

## Paper clock — live incident found & fixed

First live Docker start crashed: resume priming treated symbols without
timestamps as "replay all history", legitimately tripping the drawdown
kill switch, then trailing-stop modification hit a cancelled order.
Fixes: per-symbol priming (latest bar only for unseen symbols),
cancelled-order guards in bracket handling, per-cycle exception
containment in the clock runner. Regression tests added. The clock
now runs continuously in Docker (`quantedge-paper`, hourly, `--resume`,
snapshot every cycle) and resumed cleanly with its pending orders.
Two further build/ops lessons: compose must pass `--cycles 0`
explicitly (CLI default is 2), and the Dockerfile now uses
`--no-build-isolation` after repeated PyPI timeouts in isolated builds.
