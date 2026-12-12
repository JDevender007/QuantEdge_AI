# Model Card — catboost (direction_5)

- **Stage:** experimental (gate reasons: ['validation profit factor 0.8964280883020055 does not exceed 1.2', 'validation cost-aware net return is not positive'])
- **Artifact:** `D:\Projects\QuantEdge-AI\models\catboost_direction_5_20261212T163241.joblib` sha256 `0385a87cd7494f0d…`
- **Train/val/test rows:** 67543/22666/23489 (chronological per symbol, purged+embargoed)
- **Symbols:** ADANIENT, ADANIPORTS, APOLLOHOSP, ASIANPAINT, AXISBANK, BAJAJ-AUTO, BAJAJFINSV, BAJFINANCE, BEL, BHARTIARTL, BSE, CIPLA, COALINDIA, DRREDDY, EICHERMOT, ETERNAL, GRASIM, HCLTECH, HDFCBANK, HDFCLIFE, HINDALCO, HINDUNILVR, ICICIBANK, INDIGO, INFY, ITC, JIOFIN, JSWSTEEL, KOTAKBANK, LT, M&M, MARUTI, MAXHEALTH, NESTLEIND, NTPC, ONGC, POWERGRID, RELIANCE, SBILIFE, SBIN, SHRIRAMFIN, SUNPHARMA, TATACONSUM, TATASTEEL, TCS, TECHM, TITAN, TMPV, TRENT, ULTRACEMCO
- **Feature version:** v1 | **Labels:** v1

## Metrics (test is reported, never used for selection/approval)

| Split | Accuracy | Balanced acc | Macro F1 | Log loss | Sim net return | Sim profit factor |
|---|---|---|---|---|---|---|
| train | 0.5187 | 0.5224 | 0.4761 | 1.0214 | 15.0961 | 2.0880662103362497 |
| val | 0.4052 | 0.3680 | 0.3533 | 1.0722 | -0.2045 | 0.8964280883020055 |
| test | 0.4055 | 0.3586 | 0.3511 | 1.0663 | -0.0904 | 0.9078316866150172 |

## Limitations

- Tiny dataset (247 bars/symbol, 1y daily): estimates are noisy; treat all results as exploratory.
- `close` labels are unadjusted close-to-close; costs are a 0.1%/side proxy, not a broker schedule.
- Features use train-fitted median imputation; all-NaN-in-train features (e.g. sma_200) are dropped by the imputer for this split.
- Simulation is a daily-rebalance proxy, not the Phase 10 event-driven backtester.
- A high score here is NOT evidence of future profitability.
