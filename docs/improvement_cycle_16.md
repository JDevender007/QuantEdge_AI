# Improvement Cycle 16 (2026-12-13): barrier probability-threshold sweep

## Method

Cycle 15 found a small gross barrier edge (~24 bps/trade) below the
delivery cost hurdle (~50 bps round trip). Hypothesis: firing only on
high-confidence predictions (lower trade count, higher expectancy per
trade) might clear costs. Sweep at 25 bps/side with the faithful
event simulator (`scripts/barrier_event_research.py --min-proba`):
thresholds 0.5 / 0.6 / 0.7 on P(take-profit), selected on validation,
test reported once.

## Results (net, 25 bps/side)

| Threshold | Val trades | Val PF | Val exp. | Test trades | Test PF | Test exp. |
|---|---|---|---|---|---|---|
| argmax (cycle 15) | 561 | 0.87 | −26 bps | 622 | 0.87 | −25 bps |
| p ≥ 0.5 | 138 | 0.70 | −66 bps | 274 | 0.75 | −51 bps |
| p ≥ 0.6 | 16 | 0.93 | −14 bps | 122 | 0.56 | −101 bps |
| p ≥ 0.7 | 0 | — | — | 65 | 0.69 | −65 bps |

## Interpretation

Higher predicted probability does **not** identify higher-expectancy
trades — every threshold degrades both splits (the p≥0.6 validation
cell rests on 16 trades and collapses on test). The classifier's
probabilities are miscalibrated for barrier economics: confidence
concentrates in regimes/stocks whose event outcomes are worse, not
better. Best-by-validation remains the plain argmax rule, which still
fails the PF gate (0.87). **No threshold adopted; barrier thread
closed.** Artifacts: `reports/research/barrier_event_25bps_p*.json`.
