# Improvement Cycle 15 (2026-12-13): faithful barrier-hold event simulation

## Method

Cycle 14 found strong barrier-label classification (LogReg val BA
0.4045) but the shared daily-rebalanced sim mismatched barrier
semantics. This cycle evaluates the barrier model faithfully with the
prototype event simulator (`scripts/barrier_event_research.py`):
signal at bar close when the model predicts take-profit (+1), entry
next bar open, exit at +5% target / −3% stop / 20-bar timeout, no
trailing stop, one position per symbol. Label precision of raw
signals: ~40% realized take-profit-first in both splits.

## Results

| Split | Costs | Trades | Win % | PF | Expectancy/trade |
|---|---|---|---|---|---|
| Val | 25 bps/side | 561 | 45.1 | **0.87** | −0.26% |
| Test | 25 bps/side | 622 | 42.1 | **0.87** | −0.25% |
| Val | gross (0 bps) | 561 | 45.5 | 1.14 | +0.24% |
| Test | gross (0 bps) | 622 | 42.9 | 1.15 | +0.25% |

Exit mix (net): ~45% take-profit, ~53% stop-loss, ~3% timeout —
consistent with the label-generation process itself.

## Interpretation

The barrier signal carries a **small gross edge** (~24 bps per trade
over ~8-bar holds, PF ~1.14 both splits — unusually consistent), but
delivery costs at ~25 bps/side all-in (STT 10 bps/side is statutory)
impose ~50 bps round trip, roughly double the gross expectancy.
Breakeven ≈ 12 bps/side. Net of realistic costs the strategy loses
money in both validation and test (PF 0.87). **Not adopted.**

This closes the barrier thread honestly: the classification signal is
real but too weak per trade for the cost structure of the cash
delivery segment. A futures-based execution could in principle cut
statutory costs, but that is a different instrument/basis/roll problem
outside this system's equity-delivery scope and is not claimed here.
Artifacts: `reports/research/barrier_event_25bps.json` (+ `_0bps` gross).
