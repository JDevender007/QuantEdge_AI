# Residual Edge Analysis

**Status:** RESIDUAL_FRAGILE
**Decision eligibility:** REVIEW_REQUIRED
**Period:** 2016-12-12 to 2026-12-11 (2467 observations)
**Primary model:** market

## Primary Model

| Metric | Value |
|---|---:|
| R² | 0.0154 |
| Adjusted R² | 0.0150 |
| Annualized alpha | -0.5444% |
| Alpha HAC t-stat | -1.188 |
| Annualized residual volatility | 1.2694% |
| Residual edge ratio | -0.429 |

## Baseline Loadings

| Baseline | Loading | HAC t-stat | VIF |
|---|---:|---:|---:|
| market_return | 0.0098 | 3.789 | 1.000 |

## Model Sensitivity

| Model | Role | R² | Annualized alpha | Residual edge ratio | Status |
|---|---|---:|---:|---:|---|
| market | primary | 0.0154 | -0.5444% | -0.429 | RESIDUAL_FRAGILE |
| equal_weight | sensitivity | 0.0196 | -0.5890% | -0.465 | RESIDUAL_FRAGILE |
| market_plus_equal_weight | sensitivity | 0.0204 | -0.6027% | -0.476 | RESIDUAL_FRAGILE |

## Evidence Warnings

- **HIGH — NOT_OUT_OF_SAMPLE:** Treat in-sample residual edge as exploratory until confirmed out of sample.
- **HIGH — ROLLING_ANALYSIS_INCOMPLETE:** Model market could not estimate 2009 rolling windows.
- **HIGH — ROLLING_ANALYSIS_INCOMPLETE:** Model equal_weight could not estimate 2009 rolling windows.
- **HIGH — ROLLING_ANALYSIS_INCOMPLETE:** Model market_plus_equal_weight could not estimate 2009 rolling windows.
- **HIGH — MULTICOLLINEARITY:** Model market_plus_equal_weight baseline market_return has VIF > 10 or is singular.
- **HIGH — MULTICOLLINEARITY:** Model market_plus_equal_weight baseline equal_weight_return has VIF > 10 or is singular.

## Regime Breakdown

### volatility_regime

| Regime | N | Evidence | Annualized active return | Active Sharpe |
|---|---:|---|---:|---:|
| BEAR_TREND | 237 | ADEQUATE | -0.1039% | -0.185 |
| BULL_TREND | 457 | ADEQUATE | -0.5098% | -0.556 |
| HIGH_VOLATILITY | 457 | ADEQUATE | -0.2184% | -0.783 |
| LOW_VOLATILITY | 728 | ADEQUATE | -1.2135% | -0.625 |
| SIDEWAYS | 588 | ADEQUATE | -0.1737% | -0.155 |

## Interpretation

- 2009 rolling windows could not be estimated.
- This report does not authorize a trade or an automatic exposure change.
- Confirm exploratory findings on untouched out-of-sample or live data.
