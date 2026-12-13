# Phase 6 Deep Learning vs Phase 5 Baselines (direction_5)

Hardware: NVIDIA GeForce RTX 3050 Laptop GPU | torch 2.11.0+cu128 | CUDA True (12.8) | AMP per config

| Model | Seq | Params | Train s | Peak VRAM GB | Val bal-acc | Test bal-acc | Test macro-F1 | Test sim net | Test PF | Gate |
|---|---|---|---|---|---|---|---|---|---|---|
| transformer | 20 | 72131 | 537.384 | 0.0324 | 0.3544 | 0.3560 | 0.3494 | 0.0536 | 1.077094740013059 | False |

## Phase 5 reference (test, from latest Phase 5 run)

- majority: test bal-acc 0.3333, macro-F1 0.2067, sim net 0.0586
- neutral: test bal-acc 0.3333, macro-F1 0.0620, sim net 0.0000
- logistic_regression: test bal-acc 0.3583, macro-F1 0.3357, sim net 0.0256
- random_forest: test bal-acc 0.3401, macro-F1 0.3217, sim net -0.1236
- xgboost: test bal-acc 0.3400, macro-F1 0.3197, sim net -0.0055
- lightgbm: test bal-acc 0.3479, macro-F1 0.3470, sim net -0.0516
- catboost: test bal-acc 0.3514, macro-F1 0.3440, sim net -0.0477

Negative or flat results are reported as-is; no test-informed selection was performed.
