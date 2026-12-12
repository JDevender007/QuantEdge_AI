# Phase 6 Deep Learning vs Phase 5 Baselines (direction_5)

Hardware: NVIDIA GeForce RTX 3050 Laptop GPU | torch 2.11.0+cu128 | CUDA True (12.8) | AMP per config

| Model | Seq | Params | Train s | Peak VRAM GB | Val bal-acc | Test bal-acc | Test macro-F1 | Test sim net | Test PF | Gate |
|---|---|---|---|---|---|---|---|---|---|---|
| lstm | 20 | 12259 | 158.817 | 0.0455 | 0.3513 | 0.3527 | 0.3439 | -0.0352 | 0.9590222486638915 | False |
| gru | 20 | 9219 | 152.941 | 0.0427 | 0.3491 | 0.3574 | 0.3581 | -0.0378 | 0.9480933214086069 | False |
| tcn | 20 | 11587 | 263.936 | 0.0236 | 0.3385 | 0.3508 | 0.3465 | -0.1266 | 0.7873177901957804 | False |
| transformer | 20 | 71107 | 438.503 | 0.031 | 0.3681 | 0.3530 | 0.3494 | -0.0670 | 0.9072326383157279 | False |
| lstm | 40 | 12259 | 157.546 | 0.0639 | 0.3687 | 0.3577 | 0.3575 | 0.0010 | 1.007469684847288 | False |
| lstm | 60 | 12259 | 159.217 | 0.0831 | 0.3594 | 0.3587 | 0.3568 | 0.0208 | 1.0398593635222175 | False |

## Phase 5 reference (test, from latest Phase 5 run)

- majority: test bal-acc 0.3333, macro-F1 0.2073, sim net 0.0732
- neutral: test bal-acc 0.3333, macro-F1 0.0621, sim net 0.0000
- logistic_regression: test bal-acc 0.3672, macro-F1 0.3377, sim net -0.0803
- random_forest: test bal-acc 0.3365, macro-F1 0.3171, sim net -0.1806
- xgboost: test bal-acc 0.3409, macro-F1 0.3177, sim net -0.0424
- lightgbm: test bal-acc 0.3520, macro-F1 0.3510, sim net -0.0741
- catboost: test bal-acc 0.3550, macro-F1 0.3485, sim net -0.1034

Negative or flat results are reported as-is; no test-informed selection was performed.
