# Model Card — xgboost (direction_5)

- **Stage:** experimental (gate reasons: ['validation profit factor 0.9635204119768045 does not exceed 1.2', 'validation cost-aware net return is not positive'])
- **Artifact:** `D:\Projects\QuantEdge-AI\models\xgboost_direction_5_20261212T140333.joblib` sha256 `a4872c72b306cd94…`
- **Train/val/test rows:** 69642/22614/23416 (chronological per symbol, purged+embargoed)
- **Symbols:** ADANIENT, ADANIPORTS, APOLLOHOSP, ASIANPAINT, AXISBANK, BAJAJ-AUTO, BAJAJFINSV, BAJFINANCE, BEL, BHARTIARTL, BSE, CIPLA, COALINDIA, DRREDDY, EICHERMOT, ETERNAL, GRASIM, HCLTECH, HDFCBANK, HDFCLIFE, HINDALCO, HINDUNILVR, ICICIBANK, INDIGO, INFY, ITC, JIOFIN, JSWSTEEL, KOTAKBANK, LT, M&M, MARUTI, MAXHEALTH, NESTLEIND, NTPC, ONGC, POWERGRID, RELIANCE, SBILIFE, SBIN, SHRIRAMFIN, SUNPHARMA, TATACONSUM, TATASTEEL, TCS, TECHM, TITAN, TMPV, TRENT, ULTRACEMCO
- **Feature version:** v1 | **Labels:** v1

## Metrics (test is reported, never used for selection/approval)

| Split | Accuracy | Balanced acc | Macro F1 | Log loss | Sim net return | Sim profit factor |
|---|---|---|---|---|---|---|
| train | 0.6336 | 0.4626 | 0.4390 | 0.8486 | 408.6788 | 2.0730878355924216 |
| val | 0.4880 | 0.3510 | 0.3324 | 0.9422 | -0.1559 | 0.9635204119768045 |
| test | 0.4595 | 0.3409 | 0.3177 | 0.9647 | -0.0424 | 0.9724398088430729 |

## Limitations

- Tiny dataset (247 bars/symbol, 1y daily): estimates are noisy; treat all results as exploratory.
- `close` labels are unadjusted close-to-close; costs are a 0.1%/side proxy, not a broker schedule.
- Features use train-fitted median imputation; all-NaN-in-train features (e.g. sma_200) are dropped by the imputer for this split.
- Simulation is a daily-rebalance proxy, not the Phase 10 event-driven backtester.
- A high score here is NOT evidence of future profitability.
