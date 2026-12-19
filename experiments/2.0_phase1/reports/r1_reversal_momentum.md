# R1 - Cross-Sectional Reversal vs Momentum

Pre-registration: `experiments/2.0_phase1/configs/r1_reversal_momentum.yaml`. Top-10 cohort, 5-day hold, 37.8 bps cost, non-overlapping t. Bonferroni t* = 2.241.

| Signal | Split | IC | t | Cohorts | Gross excess | t | Net excess | t | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| reversal | val | 0.0285 | 3.665 | 162 | 1.6 bps | 0.142 | -36.2 bps | -3.31 | KILL |
| reversal | test | 0.0185 | 2.555 | 165 | 8.2 bps | 0.912 | -29.6 bps | -3.295 |  |
| momentum | val | 0.0081 | 0.795 | 112 | 1.8 bps | 0.114 | -36.0 bps | -2.217 | KILL |
| momentum | test | 0.0027 | 0.354 | 116 | -5.5 bps | -0.592 | -43.3 bps | -4.657 |  |
