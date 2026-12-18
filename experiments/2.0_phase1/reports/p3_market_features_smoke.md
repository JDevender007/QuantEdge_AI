# P3 - Market-Context Feature Ablation

Pre-registration: `experiments\2.0_phase1\configs\p3_market_features.yaml`. Symbols: 5. Selection is validation-only; test is reported, never used.

| Model | Feature set | #Feat | Val bal-acc | Val PF | Val net | Test bal-acc | Test PF | Test net | Approved | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| logistic_regression | baseline | 77 | 0.3718 | 1.0613 | 11.42% | 0.3530 | 0.8921 | -25.37% | False | baseline |
| logistic_regression | breadth | 80 | 0.3710 | 1.0106 | -2.71% | 0.3523 | 0.9269 | -18.70% | False | KILL |

Verdict rule (pre-registered): USEFUL only if val PF AND val balanced accuracy both beat the same model's baseline; otherwise KILL.

## Market feature coverage

Rows 4181, 2010-01-04 03:45:00+00:00 .. 2026-12-17 03:45:00+00:00.

| Column | Non-null | Mean |
|---|---|---|
| mkt_breadth_50 | 3628 | 0.571798 |
| mkt_breadth_200 | 3628 | 0.636325 |
| mkt_breadth_50_chg_5d | 3623 | 0.000461 |
| mkt_vix_close | 4148 | 17.634972 |
| mkt_vix_chg_5d | 4126 | 0.005865 |
| mkt_vix_rank_252 | 4040 | 0.470376 |
| mkt_bench_trend_50 | 4116 | 0.010076 |
| mkt_bench_vol_20 | 4145 | 0.009282 |
| mkt_regime_BULL_TREND | 4165 | 0.144778 |
| mkt_regime_BEAR_TREND | 4165 | 0.097959 |
| mkt_regime_SIDEWAYS | 4165 | 0.166387 |
| mkt_regime_HIGH_VOLATILITY | 4165 | 0.167347 |
| mkt_regime_LOW_VOLATILITY | 4165 | 0.358223 |
