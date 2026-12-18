# P3 - Market-Context Feature Ablation

Pre-registration: `experiments\2.0_phase1\configs\p3_market_features.yaml`. Symbols: 50. Selection is validation-only; test is reported, never used.

| Model | Feature set | #Feat | Val bal-acc | Val PF | Val net | Test bal-acc | Test PF | Test net | Approved | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| logistic_regression | baseline | 77 | 0.3700 | 1.0430 | 10.30% | 0.3625 | 1.0011 | -0.53% | False | baseline |
| logistic_regression | breadth | 80 | 0.3691 | 1.0418 | 10.16% | 0.3624 | 0.9656 | -4.34% | False | KILL |
| logistic_regression | vix | 80 | 0.3696 | 1.1257 | 54.24% | 0.3585 | 0.9636 | -4.44% | False | KILL |
| logistic_regression | regime | 82 | 0.3709 | 1.0722 | 23.64% | 0.3547 | 0.9591 | -5.04% | False | USEFUL |
| logistic_regression | all | 90 | 0.3665 | 1.0417 | 10.77% | 0.3564 | 0.8787 | -15.14% | False | KILL |
| lightgbm | baseline | 77 | 0.3718 | 1.1264 | 61.29% | 0.3584 | 1.0578 | 6.30% | False | baseline |
| lightgbm | all | 90 | 0.3732 | 1.1369 | 69.02% | 0.3675 | 1.1184 | 16.83% | False | USEFUL |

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

## Interpretation (written after the run, from the table above)

- **logistic_regression / regime**: passes the pre-registered validation screen
  (bal-acc 0.3709 vs 0.3700, PF 1.0722 vs 1.0430) but the test split disagrees
  (PF 0.9591 vs 1.0011, net −5.04% vs −0.53%). Per the pre-registered noise rule the
  val gain is not corroborated -> **REFINE, not adopted**. This is the same
  val-up/test-down pattern recorded in cycle 25 E2.
- **logistic_regression / vix**: val PF jumps to 1.1257 but val bal-acc is slightly
  lower and test PF falls to 0.9636 -> **KILL** by the rule.
- **logistic_regression / breadth, all**: both val metrics below baseline -> **KILL**.
- **lightgbm / all**: passes the validation screen (bal-acc 0.3732 vs 0.3718,
  PF 1.1369 vs 1.1264) and test agrees (PF 1.1184 vs 1.0578). But neither run is near
  the promotion gate (PF >= 1.2), the deltas are small with no confidence interval,
  and one split cannot establish stability -> **INVITE a walk-forward confirmation**,
  not adoption.
- No run was approved for paper. Regime-aware strategy SELECTION remains deferred
  (the pre-registration requires RC3 dispersion evidence first).

Test is used only to VETO (never to promote): a candidate whose val gain does not
survive test is not adopted even if its val numbers pass the screen.

