# Improvement Cycle 23 (2026-12-13): swing capital-scenario diagnostic

## Method

`backtest run --strategy swing --capital-scenarios` on the PIT
75-symbol universe (20k/100k/500k), current code/data. The ₹100k leg
reproduces the cycle-22 audit exactly (253 trades, −2.0829%,
PF 0.9302), confirming determinism of the rerun.

## Results

| Capital | Trades | Total return | PF | Win % | Max DD |
|---|---|---|---|---|---|
| ₹20,000 | 176 | −3.06% | 0.855 | 41.5 | −5.15% |
| ₹100,000 | 253 | −2.08% | 0.930 | 44.7 | −4.53% |
| ₹500,000 | 125 | −4.52% | 0.752 | 38.4 | −5.15% |

## Interpretation

No capital level rescues the swing signal. At ₹20k (the project's
starting capital), integer-share rounding and the ₹20 brokerage cap
raise effective cost drag (PF 0.855 vs 0.930 at ₹100k). At ₹500k,
position/concentration caps bind differently — fewer, larger trades
(125) with worse selection coincidentally realized (PF 0.752); the
trade-count drop shows exposure limits, not edge, drive the mix.
Sizing cannot fix negative expectancy; it only changes how losses
are distributed. Artifacts: `reports/backtests/swing_event_20261213T1526*.json`.
