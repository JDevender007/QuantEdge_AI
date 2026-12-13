# Improvement Cycle 12 (2026-12-13): label-horizon diagnostic

## Question

All ML work so far uses the `direction_5` target (5-bar forward
direction with volatility-scaled thresholds). Labels for horizons
1/3/5/10/20 already exist. Does a different horizon rescue the signal?

Method: single-split train (LogReg + LightGBM) per horizon via
`models train --target direction_<h>`, PIT panel, v4 features +
exact-date fundamentals. Gates remain validation-only and unchanged.
Note the simulation is a daily-rebalanced 1-bar-hold sim for every
horizon (position from each day's prediction, costs per side change) —
a coherent trading interpretation, but longer-horizon models are
effectively traded faster than their forecast horizon.

## Results (latest run per cell)

| Target | Model | Val BA | Val PF | Test BA | Test sim | Test PF | Gate |
|---|---|---|---|---|---|---|---|
| direction_1 | LogReg | 0.376 | 0.86 | 0.372 | −9.35% | 0.85 | fail |
| direction_1 | LightGBM | 0.373 | 0.75 | 0.370 | −3.25% | 0.97 | fail |
| direction_3 | LogReg | 0.375 | 0.84 | 0.369 | −5.45% | 0.93 | fail |
| direction_3 | LightGBM | 0.358 | 0.73 | 0.352 | −10.00% | 0.89 | fail |
| direction_5 | LogReg | 0.367 | 0.88 | 0.359 | +0.61% | 1.01 | fail |
| direction_5 | LightGBM | 0.364 | 0.94 | 0.347 | −6.37% | 0.94 | fail |
| direction_10 | LogReg | 0.359 | 0.78 | 0.346 | +1.18% | 1.02 | fail |
| direction_10 | LightGBM | 0.352 | 0.92 | 0.338 | −7.95% | 0.91 | fail |
| direction_20 | LogReg | 0.354 | 0.68 | 0.354 | +4.80% | 1.06 | fail |
| direction_20 | LightGBM | 0.357 | 0.94 | 0.333 | −0.03% | 1.01 | fail |

Majority (always-long) baseline at direction_5: val PF 1.08,
test +5.86% — still beats every learned model on the test window.

## Interpretation

Classification quality decays monotonically with horizon
(val BA 0.376 @1d → 0.354 @20d for LogReg), yet **validation profit
factor is below 1.0 at every horizon for every model** — the gate
metric never passes, and test-window positives (LogReg @10/20d) are
exactly the val/test divergence pattern seen in all prior cycles.
Short horizons classify better but flip positions daily and pay more
costs. No horizon is adopted; `direction_5` remains the pre-registered
target. Testing five horizons also multiplies selection risk — with
validation gates unchanged, none of these would have been promoted.
