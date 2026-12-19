# P8 Revisit - Ranking Ensemble & Portfolio Construction

Pre-registration: `experiments/2.0_phase1/configs/p8_ranking_ensemble.yaml`. Reference: P6b LGBM EW top-10 H=5: val net -30.9 bps (t -3.04). Bonferroni t* = 2.241.

| Variant | Split | Cohorts | Gross excess | t | Net excess | t | Verdict |
|---|---|---|---|---|---|---|---|
| ensemble IC | val | | | 5.385 | 0.03301 | | |
| ensemble IC | test | | | 4.508 | 0.02493 | | |
| A_ensemble_ew_top10 | val | 163 | 8.7 bps | 0.845 | -29.1 bps | -2.814 | KILL |
| A_ensemble_ew_top10 | test | 166 | 14.6 bps | 1.961 | -23.1 bps | -3.099 |  |
| B_lgbm_invvol_top10 | val | 163 | 1.7 bps | 0.182 | -36.1 bps | -3.81 | KILL |
| B_lgbm_invvol_top10 | test | 166 | 15.6 bps | 1.934 | -22.2 bps | -2.742 |  |

Rule: USEFUL only if val net excess > 0 and val net t > t*; otherwise KILL.
