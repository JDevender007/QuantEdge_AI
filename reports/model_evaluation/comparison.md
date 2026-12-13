# Phase 5 Model Comparison — direction_5 (pooled equities)

Selection/gate metrics use **validation**; test is untouched reporting.

| Model | Val bal-acc | Val sim net | Val PF | Test acc | Test bal-acc | Test macro-F1 | Test sim net | Test PF | Approved |
|---|---|---|---|---|---|---|---|---|---|
| catboost | 0.3675 | -0.2429 | 0.8733035043083914 | 0.3975 | 0.3514 | 0.3440 | -0.0477 | 0.9526444550312335 | False |
| lightgbm | 0.3616 | -0.1747 | 0.9142947450122171 | 0.4389 | 0.3479 | 0.3470 | -0.0516 | 0.9488478062051113 | False |
| logistic_regression | 0.3606 | -0.0786 | 0.9520034396684498 | 0.4000 | 0.3583 | 0.3357 | 0.0256 | 1.042471381279415 | False |
| xgboost | 0.3448 | 0.0526 | 1.0417877511447509 | 0.4576 | 0.3400 | 0.3197 | -0.0055 | 1.0054463682423924 | False |
| random_forest | 0.3388 | -0.5099 | 0.6790058308262464 | 0.4573 | 0.3401 | 0.3217 | -0.1236 | 0.8374615803828801 | False |
| majority | 0.3333 | 0.1717 | 1.0822154285111347 | 0.4494 | 0.3333 | 0.2067 | 0.0586 | 1.049509577586658 | False |
| neutral | 0.3333 | 0.0000 | None | 0.1026 | 0.3333 | 0.0620 | 0.0000 | None | False |

Baselines: `majority` (train prior) and `neutral` (always flat). Simulation: position from predicted direction earns next-bar return, 0.1%/side cost on changes.
