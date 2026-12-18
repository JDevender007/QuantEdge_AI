# P9 - Statistical Validation

Pre-registration: `experiments\2.0_phase1\configs\p9_statistical_validation.yaml`. Multiple-testing ledger: n_trials = 30 (Bonferroni |t| needed: 3.144).

## 1. Block-bootstrap 95% CIs and Deflated Sharpe (P6 series)

| Model | Split | IC mean [CI] | Top excess [CI] | LS q20 [CI] | Sharpe LS [CI] | DSR LS | DSR top-excess |
|---|---|---|---|---|---|---|---|
| logistic_regression | val | 0.0216 [-0.0024, 0.0436] | 0.0001 [-0.0015, 0.0016] | 0.0012 [-0.0018, 0.0042] | 0.8111 [-1.1602, 2.8184] | 0.267 | 0.031 |
| logistic_regression | test | 0.0151 [-0.0056, 0.0355] | 0.0015 [0.0001, 0.0028] | 0.0011 [-0.0010, 0.0032] | 1.0352 [-0.9470, 3.1181] | 0.425 | 0.974 |
| lightgbm | val | 0.0351 [0.0140, 0.0567] | 0.0016 [0.0001, 0.0030] | 0.0029 [0.0001, 0.0057] | 1.8935 [0.0913, 3.7812] | 0.903 | 0.867 |
| lightgbm | test | 0.0293 [0.0114, 0.0466] | 0.0013 [0.0001, 0.0025] | 0.0030 [0.0011, 0.0049] | 2.9211 [1.0979, 4.7472] | 1.000 | 0.923 |

## 2. Probability of Backtest Overfitting (8 quantile x model variants)

| Split | PBO | Combinations | Median logit | Configs | Periods |
|---|---|---|---|---|---|
| val | 0.583 | 252 | -0.788 | 8 | 812 |
| test | 0.393 | 252 | 0.788 | 8 | 828 |

## 3. Positional backtest trades (latest report)

`reports\backtests\positional_event_20261218T063013.json` - 233 trades.

- Mean PnL: 20.3287 [-21.0507, 58.9880] INR
- Profit factor: 1.1942 [0.8305, 1.6603]

## 4. Verdicts (pre-registered rules)

- logistic_regression / val: **FRAGILE**
- logistic_regression / test: **FRAGILE**
- lightgbm / val: **FRAGILE**
- lightgbm / test: **FRAGILE**
