# NIFTY Derivatives Daily Study (Cycle 27 follow-up)

Pre-registration: `experiments/cycle_27/configs/p4b_derivatives_study.yaml`. 731 trading days, DSR at n_trials = 4. Descriptive only - nothing is promoted.

| Signal | n | IC 1d | t | IC 5d | t | IC 5d (non-overlap) | t | Q5-Q1 5d | DSR (sign L/S) | Worth studying |
|---|---|---|---|---|---|---|---|---|---|---|
| basis_bps | 726 | -0.075 | -2.025 | -0.146 | -3.97 | -0.1305 | -1.58 | -0.71% | 0.0046 | False |
| basis_chg5 | 721 | -0.0006 | -0.017 | -0.0541 | -1.452 | -0.1719 | -2.086 | -0.367% | 0.2804 | False |
| oi_chg_pct | 725 | -0.0772 | -2.082 | -0.1521 | -4.138 | -0.1975 | -2.409 | -0.696% | 0.0117 | True |
| pcr | 726 | 0.0326 | 0.876 | 0.0129 | 0.347 | -0.1273 | -1.54 | 0.122% | 0.3171 | False |

Any signal worth studying: **True**.

Rule: worth studying only if |t| > 2 on both 1-day and 5-day targets with the same sign and non-overlapping 5-day t > 2. This cannot promote a strategy.
