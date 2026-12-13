# Improvement Cycle 5 (2026-12-13): adjusted price levels + engine ATR parity

## Features v4 — indicators on adjusted OHLC

`build_features` now scales OHLC by `adj_close/close` per bar before all
indicator/return/volatility/statistical computations, then restores RAW
passthrough OHLC in the output. Split-day jumps no longer corrupt
levels, ATR, momentum or drawdown features. Swing/positional compare
adjusted levels (`adj_close` vs adjusted EMAs; positional momentum-60/
EMA100 were already adjusted) and convert ATR stops back to raw scale
(`atr_raw = atr_adj × raw_close/adj_close`). Both simulators (prototype
and event engine) apply the same conversion for trailing stops —
regression tests pin the exact stop price on a synthetic split path.

Note on causality: downloaded `adj_close` incorporates adjustment
factors known at each ex-date; adjusted returns between consecutive
bars use only information available at the later bar.

## Re-evaluation (PIT universe, v4 features, fundamentals included)

| Evaluation | Result |
|---|---|
| ML single-split | LogReg +2.56%, XGB −0.55%, LGBM −5.16%, CatBoost −4.77%, RF −12.4% (majority +5.86% still best); no gates pass |
| Walk-forward OOF | LogReg bal-acc 0.363, sim −24.3%; LGBM 0.354, sim −41.5% |
| Deep | All gates fail; Transformer test sim +13.7% (PF 1.15) is the only positive, val PF 0.83 |
| Ensemble | Gate rejected (val PF 0.95); equal-weight +7.72% test vs majority +5.86% |
| Swing event (PIT) | 210 trades, PF 0.80, −5.50% → with adj momentum **253 trades, PF 0.94, −1.91%** |
| Positional event (PIT+fund) | 51 trades, PF 1.13, +0.87% (was PF 1.06 pre-v4) — still < 1.2, stays disabled |

Adjusted levels changed trade selection materially (swing signals
105 → 253 trades) and improved swing expectancy, but no candidate
passes validation gates or beats baselines net of costs.

## Moneycontrol probe (deeper quarterly history?)

Old MC financials URL returns 410; the current quote page embeds only
recent quarters (Sep 2025–Sep 2026 labels). No deeper history than
Screener's 13 quarters was found — integration skipped, documented here.

## Paper clock in Docker

Image rebuilt cleanly (BUILD=0) after pruning a poisoned pip cache from
container-network timeouts; Dockerfile now uses `--no-build-isolation`
with preinstalled setuptools/wheel. `quantedge-paper` runs hourly cycles
with `--resume` state snapshots (10 pending orders restored across
recreates), Postgres healthy, monitoring ok. Bind-mounted `src/` +
`PYTHONPATH` remains as a dev override on top of the baked image.
