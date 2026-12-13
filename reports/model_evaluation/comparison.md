# Phase 5 Model Comparison — direction_5 (pooled equities)

Selection/gate metrics use **validation**; test is untouched reporting.

| Model | Val bal-acc | Val sim net | Val PF | Test acc | Test bal-acc | Test macro-F1 | Test sim net | Test PF | Approved |
|---|---|---|---|---|---|---|---|---|---|
| catboost | 0.3685 | -0.0550 | 0.9865674094656597 | 0.4107 | 0.3618 | 0.3553 | -0.0807 | 0.9170098627886675 | False |
| logistic_regression | 0.3665 | -0.1953 | 0.8816511495027592 | 0.4020 | 0.3594 | 0.3364 | 0.0061 | 1.0145319925483702 | False |
| lightgbm | 0.3637 | -0.1375 | 0.9371194711879721 | 0.4354 | 0.3472 | 0.3470 | -0.0637 | 0.9365282534934424 | False |
| xgboost | 0.3490 | -0.2549 | 0.8883391295121906 | 0.4626 | 0.3439 | 0.3253 | 0.0376 | 1.0440218976595663 | False |
| random_forest | 0.3399 | -0.4335 | 0.7462707026795171 | 0.4577 | 0.3409 | 0.3235 | -0.1291 | 0.8326674126366548 | False |
| majority | 0.3333 | 0.1717 | 1.0822154285111347 | 0.4494 | 0.3333 | 0.2067 | 0.0586 | 1.049509577586658 | False |
| neutral | 0.3333 | 0.0000 | None | 0.1026 | 0.3333 | 0.0620 | 0.0000 | None | False |

Baselines: `majority` (train prior) and `neutral` (always flat). Simulation: position from predicted direction earns next-bar return, 0.1%/side cost on changes.
