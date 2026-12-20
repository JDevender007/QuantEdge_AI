# NIFTY Derivatives Daily Study (Cycle 27 follow-up)

Pre-registration: `experiments/cycle_27/configs/p4b_derivatives_study.yaml`. 259 trading days, DSR at n_trials = 4. Descriptive only - nothing is promoted.

| Signal | n | IC 1d | t | IC 5d | t | IC 5d (non-overlap) | t | Q5-Q1 5d | DSR (sign L/S) | Worth studying |
|---|---|---|---|---|---|---|---|---|---|---|
| basis_bps | 254 | -0.0839 | -1.337 | -0.1842 | -2.974 | -0.1983 | -1.416 | -0.881% | 0.022 | False |
| basis_chg5 | 249 | -0.0106 | -0.167 | -0.009 | -0.141 | 0.0025 | 0.018 | 0.101% | 0.1928 | False |
| oi_chg_pct | 253 | -0.1086 | -1.73 | -0.1905 | -3.074 | -0.0473 | -0.332 | -0.889% | 0.0091 | False |
| pcr | 254 | 0.0129 | 0.204 | 0.0461 | 0.732 | 0.0574 | 0.402 | 0.977% | 0.2958 | False |

Any signal worth studying: **False**.

Rule: worth studying only if |t| > 2 on both 1-day and 5-day targets with the same sign and non-overlapping 5-day t > 2. This cannot promote a strategy.
