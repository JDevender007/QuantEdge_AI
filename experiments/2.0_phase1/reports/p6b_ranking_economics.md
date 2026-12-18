# P6b - Ranking Economics: Can the Edge Clear Costs?

Pre-registration: `experiments\2.0_phase1\configs\p6b_ranking_economics.yaml`. Cost per cohort 37.8 bps (verified all-in at Rs 100k). 9 configs -> Bonferroni t* = 2.773.

| H (days) | K | Split | Cohorts | Gross excess | t | Net excess | t |
|---|---|---|---|---|---|---|---|
| 5 | 5 | val | 163 | 6.9 bps | 0.529 | -30.9 bps | -2.377 |
| 5 | 5 | test | 166 | 19.9 bps | 1.708 | -17.9 bps | -1.537 |
| 5 | 10 | val | 163 | 6.9 bps | 0.683 | -30.9 bps | -3.044 |
| 5 | 10 | test | 166 | 18.1 bps | 2.063 | -19.7 bps | -2.247 |
| 5 | 20 | val | 163 | 9.5 bps | 1.509 | -28.3 bps | -4.482 |
| 5 | 20 | test | 166 | 11.8 bps | 2.568 | -26.0 bps | -5.669 |
| 10 | 5 | val | 82 | 7.2 bps | 0.229 | -30.6 bps | -0.964 |
| 10 | 5 | test | 83 | 26.1 bps | 1.167 | -11.7 bps | -0.525 |
| 10 | 10 | val | 82 | 5.1 bps | 0.264 | -32.7 bps | -1.687 |
| 10 | 10 | test | 83 | 21.3 bps | 1.474 | -16.5 bps | -1.143 |
| 10 | 20 | val | 82 | 13.2 bps | 1.001 | -24.6 bps | -1.87 |
| 10 | 20 | test | 83 | 14.9 bps | 1.864 | -22.9 bps | -2.874 |
| 20 | 5 | val | 41 | 51.6 bps | 0.919 | 13.8 bps | 0.246 |
| 20 | 5 | test | 41 | -3.8 bps | -0.103 | -41.7 bps | -1.118 |
| 20 | 10 | val | 41 | 24.3 bps | 0.53 | -13.5 bps | -0.293 |
| 20 | 10 | test | 41 | 12.0 bps | 0.487 | -25.8 bps | -1.052 |
| 20 | 20 | val | 41 | 8.7 bps | 0.412 | -29.1 bps | -1.369 |
| 20 | 20 | test | 41 | -10.3 bps | -0.6 | -48.1 bps | -2.8 |

**Verdict: KILL** (val net excess > 0 with t > t* for at least one H,K; test reported only).
