# Volatility Forecasting Research (Cycle 27, Phase 2)

Pre-registration: `experiments/cycle_27/configs/p2_volatility.yaml`. 50 symbols, v4 daily, purged splits. Target RV_5 (variance units); selection on validation, test reported only.

| Split | Model | n | QLIKE | MSE | MAE (vol) | RMSE (vol) |
|---|---|---|---|---|---|---|
| val | hist20 | 37381 | -5.204629 | 2.1705531e-05 | 0.017143 | 0.024863 |
| val | hist60 | 37381 | -5.267066 | 2.1850568e-05 | 0.0175 | 0.025268 |
| val | ewma94 | 37381 | -5.281484 | 1.8938138e-05 | 0.016674 | 0.023708 |
| val | garch11 | 37381 | -5.287823 | 1.6996496e-05 | 0.016436 | 0.022575 |
| val | egarch11 | 37381 | -5.287863 | 1.7399721e-05 | 0.016113 | 0.022408 |
| val | gjr_garch11 | 37381 | -5.294156 | 1.6060794e-05 | 0.016282 | 0.022298 |
| val | random_forest | 37381 | -5.19394 | 1.9804495e-05 | 0.01446 | 0.022524 |
| val | lightgbm | 37381 | -5.202739 | 1.976528e-05 | 0.014361 | 0.022421 |
| val | lgbm_q10 | 37381 | -2.817775 | 2.4438318e-05 | 0.021289 | 0.031001 |
| test | hist20 | 38180 | -5.523599 | 1.2065427e-05 | 0.014132 | 0.020988 |
| test | hist60 | 38180 | -5.601536 | 1.051309e-05 | 0.013705 | 0.01977 |
| test | ewma94 | 38180 | -5.601557 | 1.1006577e-05 | 0.01363 | 0.019942 |
| test | garch11 | 38180 | -5.625803 | 1.0457625e-05 | 0.015811 | 0.020716 |
| test | egarch11 | 38180 | -5.640224 | 9.897715e-06 | 0.015027 | 0.01988 |
| test | gjr_garch11 | 38180 | -5.631207 | 1.0861115e-05 | 0.015581 | 0.020639 |
| test | random_forest | 38180 | -5.556528 | 9.999508e-06 | 0.011823 | 0.018139 |
| test | lightgbm | 38180 | -5.564217 | 1.0004475e-05 | 0.011762 | 0.018089 |
| test | lgbm_q10 | 38180 | -3.300959 | 1.123525e-05 | 0.016537 | 0.024017 |

| Split | Quantile loss (q10) | 10% coverage | Conformal 90% coverage |
|---|---|---|---|
| val | 0.00020061 | 0.108 | 0.9042 |
| test | 0.00012371 | 0.1205 | 0.898 |

## QLIKE vs best baseline (paired, block bootstrap by date)

- **val**: gjr_garch11 vs ewma94: mean diff -0.007287 CI [-0.039277, 0.022652] -> improves >2% excluding 0: **False**
- **test**: egarch11 vs ewma94: mean diff -0.038652 CI [-0.071726, -0.008958] -> improves >2% excluding 0: **False**

## Horizons (GARCH11 vs hist20, scaled)

- rv1: GARCH QLIKE -7.072555 vs hist20 -6.99873 (n=75561)
- rv20: GARCH QLIKE -4.073364 vs hist20 -3.945442 (n=74811)

## Portfolio volatility (5-day EW top-10, month-ends)

- n dates: 81
- MAE GARCH-based forecast: 0.0077834
- MAE trailing baseline: 0.00799403

## Allocation test (inverse-vol weights)

| Mode | CAGR | Sharpe | Max DD | DSR (n=2) |
|---|---|---|---|---|
| garch_vol | 5.8% | 0.662 | -19.74% | 0.9916 |
| trailing_vol | 14.95% | 1.025 | -23.72% | 0.9997 |

**Allocation verdict: KILL** (PROMISING only if Sharpe improves AND DSR >= 0.95 at n=2).

## Fit summary

GARCH-family fits: 150, converged 150, errors 0 []

Limitations: fixed GARCH parameters (no rolling refit), normal innovations, single train window, no 15m/tick data, portfolio correlation from a trailing 60-day window. Better volatility estimates are NOT assumed to improve profit.
