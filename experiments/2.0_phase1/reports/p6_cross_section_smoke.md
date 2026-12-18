# P6 - Cross-Sectional Ranking

Pre-registration: `experiments\2.0_phase1\configs\p6_cross_section.yaml`. Symbols: 15. Forward return is evaluation-only; test never promotes.

| Model | Split | Dates | IC mean | IC t | IC t (non-overlap) | Top excess | t | Long-short | t | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| logistic_regression | val | 812 | 0.0292 | 2.842 | 0.813 | 0.00213 | 1.952 | 0.00452 | 2.673 | KILL |
| logistic_regression | test | 828 | 0.0139 | 1.406 | 0.32 | 0.00200 | 2.453 | 0.00203 | 1.714 |  |

Verdict rule (pre-registered): val IC > 0 with t > 2, val top-excess t > 2 and non-overlap IC t > 0; otherwise KILL.
