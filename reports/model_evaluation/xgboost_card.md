# Model Card — xgboost (direction_5)

- **Stage:** experimental (gate reasons: ['validation profit factor 0.8593695557599024 does not exceed 1.2', 'validation cost-aware net return is not positive'])
- **Artifact:** `D:\Projects\QuantEdge-AI\models\xgboost_direction_5_20261212T151111.joblib` sha256 `fe817d64986d8f22…`
- **Train/val/test rows:** 67543/22666/23489 (chronological per symbol, purged+embargoed)
- **Symbols:** ADANIENT, ADANIPORTS, APOLLOHOSP, ASIANPAINT, AXISBANK, BAJAJ-AUTO, BAJAJFINSV, BAJFINANCE, BEL, BHARTIARTL, BSE, CIPLA, COALINDIA, DRREDDY, EICHERMOT, ETERNAL, GRASIM, HCLTECH, HDFCBANK, HDFCLIFE, HINDALCO, HINDUNILVR, ICICIBANK, INDIGO, INFY, ITC, JIOFIN, JSWSTEEL, KOTAKBANK, LT, M&M, MARUTI, MAXHEALTH, NESTLEIND, NTPC, ONGC, POWERGRID, RELIANCE, SBILIFE, SBIN, SHRIRAMFIN, SUNPHARMA, TATACONSUM, TATASTEEL, TCS, TECHM, TITAN, TMPV, TRENT, ULTRACEMCO
- **Feature version:** v1 | **Labels:** v1

## Metrics (test is reported, never used for selection/approval)

| Split | Accuracy | Balanced acc | Macro F1 | Log loss | Sim net return | Sim profit factor |
|---|---|---|---|---|---|---|
| train | 0.6349 | 0.4665 | 0.4435 | 0.8460 | 90.6647 | 2.421152519157657 |
| val | 0.4668 | 0.3409 | 0.3234 | 0.9484 | -0.3100 | 0.8593695557599024 |
| test | 0.4656 | 0.3459 | 0.3258 | 0.9643 | -0.0572 | 0.9584475817867475 |

## Limitations

- Tiny dataset (247 bars/symbol, 1y daily): estimates are noisy; treat all results as exploratory.
- `close` labels are unadjusted close-to-close; costs are a 0.1%/side proxy, not a broker schedule.
- Features use train-fitted median imputation; all-NaN-in-train features (e.g. sma_200) are dropped by the imputer for this split.
- Simulation is a daily-rebalance proxy, not the Phase 10 event-driven backtester.
- A high score here is NOT evidence of future profitability.
