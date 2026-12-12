# Model Card — catboost (direction_5)

- **Stage:** experimental (gate reasons: ['validation profit factor 1.0354028736970977 does not exceed 1.2'])
- **Artifact:** `D:\Projects\QuantEdge-AI\models\catboost_direction_5_20261212T151111.joblib` sha256 `7516d44d7b7d5b99…`
- **Train/val/test rows:** 67543/22666/23489 (chronological per symbol, purged+embargoed)
- **Symbols:** ADANIENT, ADANIPORTS, APOLLOHOSP, ASIANPAINT, AXISBANK, BAJAJ-AUTO, BAJAJFINSV, BAJFINANCE, BEL, BHARTIARTL, BSE, CIPLA, COALINDIA, DRREDDY, EICHERMOT, ETERNAL, GRASIM, HCLTECH, HDFCBANK, HDFCLIFE, HINDALCO, HINDUNILVR, ICICIBANK, INDIGO, INFY, ITC, JIOFIN, JSWSTEEL, KOTAKBANK, LT, M&M, MARUTI, MAXHEALTH, NESTLEIND, NTPC, ONGC, POWERGRID, RELIANCE, SBILIFE, SBIN, SHRIRAMFIN, SUNPHARMA, TATACONSUM, TATASTEEL, TCS, TECHM, TITAN, TMPV, TRENT, ULTRACEMCO
- **Feature version:** v1 | **Labels:** v1

## Metrics (test is reported, never used for selection/approval)

| Split | Accuracy | Balanced acc | Macro F1 | Log loss | Sim net return | Sim profit factor |
|---|---|---|---|---|---|---|
| train | 0.5190 | 0.5232 | 0.4766 | 1.0223 | 21.2825 | 2.3142395259036204 |
| val | 0.4057 | 0.3668 | 0.3524 | 1.0717 | 0.0333 | 1.0354028736970977 |
| test | 0.4067 | 0.3628 | 0.3543 | 1.0657 | -0.0777 | 0.9235564804502305 |

## Limitations

- Tiny dataset (247 bars/symbol, 1y daily): estimates are noisy; treat all results as exploratory.
- `close` labels are unadjusted close-to-close; costs are a 0.1%/side proxy, not a broker schedule.
- Features use train-fitted median imputation; all-NaN-in-train features (e.g. sma_200) are dropped by the imputer for this split.
- Simulation is a daily-rebalance proxy, not the Phase 10 event-driven backtester.
- A high score here is NOT evidence of future profitability.
