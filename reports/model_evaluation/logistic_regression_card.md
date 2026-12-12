# Model Card — logistic_regression (direction_5)

- **Stage:** experimental (gate reasons: ['validation profit factor 1.0429891518548282 does not exceed 1.2'])
- **Artifact:** `D:\Projects\QuantEdge-AI\models\logistic_regression_direction_5_20261212T140333.joblib` sha256 `4d52e2140696f98a…`
- **Train/val/test rows:** 69642/22614/23416 (chronological per symbol, purged+embargoed)
- **Symbols:** ADANIENT, ADANIPORTS, APOLLOHOSP, ASIANPAINT, AXISBANK, BAJAJ-AUTO, BAJAJFINSV, BAJFINANCE, BEL, BHARTIARTL, BSE, CIPLA, COALINDIA, DRREDDY, EICHERMOT, ETERNAL, GRASIM, HCLTECH, HDFCBANK, HDFCLIFE, HINDALCO, HINDUNILVR, ICICIBANK, INDIGO, INFY, ITC, JIOFIN, JSWSTEEL, KOTAKBANK, LT, M&M, MARUTI, MAXHEALTH, NESTLEIND, NTPC, ONGC, POWERGRID, RELIANCE, SBILIFE, SBIN, SHRIRAMFIN, SUNPHARMA, TATACONSUM, TATASTEEL, TCS, TECHM, TITAN, TMPV, TRENT, ULTRACEMCO
- **Feature version:** v1 | **Labels:** v1

## Metrics (test is reported, never used for selection/approval)

| Split | Accuracy | Balanced acc | Macro F1 | Log loss | Sim net return | Sim profit factor |
|---|---|---|---|---|---|---|
| train | 0.3763 | 0.3877 | 0.3485 | 1.0890 | 0.5585 | 1.1002325399566755 |
| val | 0.3656 | 0.3684 | 0.3231 | 1.0947 | 0.0546 | 1.0429891518548282 |
| test | 0.4012 | 0.3672 | 0.3377 | 1.0764 | -0.0803 | 0.9023987012837867 |

## Limitations

- Tiny dataset (247 bars/symbol, 1y daily): estimates are noisy; treat all results as exploratory.
- `close` labels are unadjusted close-to-close; costs are a 0.1%/side proxy, not a broker schedule.
- Features use train-fitted median imputation; all-NaN-in-train features (e.g. sma_200) are dropped by the imputer for this split.
- Simulation is a daily-rebalance proxy, not the Phase 10 event-driven backtester.
- A high score here is NOT evidence of future profitability.
