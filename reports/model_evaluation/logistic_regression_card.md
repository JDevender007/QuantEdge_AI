# Model Card — logistic_regression (direction_5)

- **Stage:** paper_approved (gate reasons: [])
- **Artifact:** `D:\Projects\QuantEdge-AI\models\logistic_regression_direction_5_20261212T151111.joblib` sha256 `362a4d33b711f051…`
- **Train/val/test rows:** 67543/22666/23489 (chronological per symbol, purged+embargoed)
- **Symbols:** ADANIENT, ADANIPORTS, APOLLOHOSP, ASIANPAINT, AXISBANK, BAJAJ-AUTO, BAJAJFINSV, BAJFINANCE, BEL, BHARTIARTL, BSE, CIPLA, COALINDIA, DRREDDY, EICHERMOT, ETERNAL, GRASIM, HCLTECH, HDFCBANK, HDFCLIFE, HINDALCO, HINDUNILVR, ICICIBANK, INDIGO, INFY, ITC, JIOFIN, JSWSTEEL, KOTAKBANK, LT, M&M, MARUTI, MAXHEALTH, NESTLEIND, NTPC, ONGC, POWERGRID, RELIANCE, SBILIFE, SBIN, SHRIRAMFIN, SUNPHARMA, TATACONSUM, TATASTEEL, TCS, TECHM, TITAN, TMPV, TRENT, ULTRACEMCO
- **Feature version:** v1 | **Labels:** v1

## Metrics (test is reported, never used for selection/approval)

| Split | Accuracy | Balanced acc | Macro F1 | Log loss | Sim net return | Sim profit factor |
|---|---|---|---|---|---|---|
| train | 0.3832 | 0.3885 | 0.3526 | 1.0887 | 0.2181 | 1.0782693344452916 |
| val | 0.3610 | 0.3667 | 0.3184 | 1.0977 | 0.3368 | 1.2235055319159835 |
| test | 0.3801 | 0.3660 | 0.3289 | 1.0859 | -0.0458 | 0.9424549645498134 |

## Limitations

- Tiny dataset (247 bars/symbol, 1y daily): estimates are noisy; treat all results as exploratory.
- `close` labels are unadjusted close-to-close; costs are a 0.1%/side proxy, not a broker schedule.
- Features use train-fitted median imputation; all-NaN-in-train features (e.g. sma_200) are dropped by the imputer for this split.
- Simulation is a daily-rebalance proxy, not the Phase 10 event-driven backtester.
- A high score here is NOT evidence of future profitability.
