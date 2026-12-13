# Phase 8 Ensemble Report

- Eligible models (val bal-acc > majority 0.3333): logistic_regression, random_forest, xgboost, lightgbm, catboost, deep_lstm, deep_gru, deep_tcn, deep_transformer
- Gate (primary weighted_calibrated, validation only): {'approved_for_paper': False, 'reasons': ['validation profit factor 0.9625082040905558 does not exceed 1.2', 'validation cost-aware net return is not positive'], 'based_on': 'validation only (primary candidate = weighted_calibrated)'}
- Disagreement (test): {'n_models': 9, 'prediction_agreement_rate': 0.07088596790713554, 'mean_pairwise_kl': 0.0570746167501516, 'mean_prob_std': 0.06531047688375419}

## Candidates (test is reporting only; selection used validation)

| Candidate | Val bal-acc | Val LL* | Test bal-acc | Test F1 | Test net | PF |
|---|---|---|---|---|---|---|
| equal_weight | 0.3594 | 1.021575573302916 | 0.3508 | 0.3405 | 0.0715 | 1.0874338241907158 |
| weighted_calibrated | 0.3480 | 0.9475043479819247 | 0.3439 | 0.3236 | 0.0486 | 1.0529949320979244 |
| stacking_calibrated | 0.3862 | 1.087830823837249 | 0.3643 | 0.3430 | 0.0102 | 1.0218600852211068 |
| regime_aware_calibrated | 0.3735 | 1.0641121457005949 | 0.3514 | 0.3454 | -0.0968 | 0.8836815351816191 |
| weighted_calibrated_rejected | 0.3480 | 0.9475043479819247 | 0.3439 | 0.3236 | 0.0486 | 1.0529949320979244 |

*Stacking val metrics are in-sample for the meta-learner.

## Individual base models (test)

- majority: bal-acc 0.3333, F1 0.2067, net 0.0598
- neutral: bal-acc 0.3333, F1 0.0621, net 0.0000
- logistic_regression: bal-acc 0.3585, F1 0.3353, net 0.0249
- random_forest: bal-acc 0.3386, F1 0.3202, net -0.1289
- xgboost: bal-acc 0.3439, F1 0.3236, net 0.0486
- lightgbm: bal-acc 0.3539, F1 0.3529, net 0.0251
- catboost: bal-acc 0.3548, F1 0.3469, net -0.0613
- deep_lstm: bal-acc 0.3550, F1 0.3528, net -0.0306
- deep_gru: bal-acc 0.3552, F1 0.3496, net -0.0436
- deep_tcn: bal-acc 0.3529, F1 0.3454, net -0.1000
- deep_transformer: bal-acc 0.3475, F1 0.3051, net 0.1368

## Stability (primary candidate, test halves)

- test_first_half: bal-acc 0.3437, sim net -0.0345
- test_second_half: bal-acc 0.3412, sim net 0.0856

Interpretation: with all base models at chance level in Phases 5-6, any
ensemble gain here must be read skeptically (val n=120). Test results are
reported untouched; no candidate is approved for live use by this report.
