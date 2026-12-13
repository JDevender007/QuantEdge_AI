# Model Card — logistic_regression (direction_5)

- **Stage:** experimental (gate reasons: ['validation profit factor 0.9587638062276207 does not exceed 1.2', 'validation cost-aware net return is not positive'])
- **Artifact:** `D:\Projects\QuantEdge-AI\models\logistic_regression_direction_5_20261212T180913.joblib` sha256 `d1763bf2ed7d3800…`
- **Train/val/test rows:** 67543/22666/23489 (chronological per symbol, purged+embargoed)
- **Symbols:** ADANIENT, ADANIPORTS, APOLLOHOSP, ASIANPAINT, AXISBANK, BAJAJ-AUTO, BAJAJFINSV, BAJFINANCE, BEL, BHARTIARTL, BSE, CIPLA, COALINDIA, DRREDDY, EICHERMOT, ETERNAL, GRASIM, HCLTECH, HDFCBANK, HDFCLIFE, HINDALCO, HINDUNILVR, ICICIBANK, INDIGO, INFY, ITC, JIOFIN, JSWSTEEL, KOTAKBANK, LT, M&M, MARUTI, MAXHEALTH, NESTLEIND, NTPC, ONGC, POWERGRID, RELIANCE, SBILIFE, SBIN, SHRIRAMFIN, SUNPHARMA, TATACONSUM, TATASTEEL, TCS, TECHM, TITAN, TMPV, TRENT, ULTRACEMCO
- **Feature version:** v1 | **Labels:** v1

## Metrics (test is reported, never used for selection/approval)

| Split | Accuracy | Balanced acc | Macro F1 | Log loss | Sim net return | Sim profit factor |
|---|---|---|---|---|---|---|
| train | 0.3856 | 0.3906 | 0.3547 | 1.0881 | 1.2021 | 1.301962239839151 |
| val | 0.3730 | 0.3635 | 0.3251 | 1.0921 | -0.0712 | 0.9587638062276207 |
| test | 0.3996 | 0.3586 | 0.3353 | 1.1017 | 0.0261 | 1.0429893429814558 |

## Limitations

- Tiny dataset (247 bars/symbol, 1y daily): estimates are noisy; treat all results as exploratory.
- `close` labels are unadjusted close-to-close; costs are a 0.1%/side proxy, not a broker schedule.
- Features use train-fitted median imputation; all-NaN-in-train features (e.g. sma_200) are dropped by the imputer for this split.
- Simulation is a daily-rebalance proxy, not the Phase 10 event-driven backtester.
- A high score here is NOT evidence of future profitability.
