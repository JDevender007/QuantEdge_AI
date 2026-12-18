# P6 - Cross-Sectional Ranking

Pre-registration: `experiments\2.0_phase1\configs\p6_cross_section.yaml`. Symbols: 50. Forward return is evaluation-only; test never promotes.

| Model | Split | Dates | IC mean | IC t | IC t (non-overlap) | Top excess | t | Long-short | t | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| logistic_regression | val | 812 | 0.0216 | 3.442 | 1.145 | 0.00010 | 0.205 | 0.00122 | 1.456 | KILL |
| logistic_regression | test | 828 | 0.0151 | 2.694 | 1.338 | 0.00146 | 4.024 | 0.00108 | 1.876 |  |
| lightgbm | val | 812 | 0.0351 | 5.613 | 2.182 | 0.00155 | 3.155 | 0.00286 | 3.399 | CONFIRMED |
| lightgbm | test | 828 | 0.0293 | 5.463 | 2.402 | 0.00125 | 3.407 | 0.00298 | 5.295 |  |

Verdict rule (pre-registered): val IC > 0 with t > 2, val top-excess t > 2 and non-overlap IC t > 0; otherwise KILL.
