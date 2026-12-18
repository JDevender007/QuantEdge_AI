# P10 - Paper Trading vs Backtest Deviation Report

State saved 2026-12-18T10:00:29.309504+00:00; window 2026-12-14 03:45:00+00:00 -> 2026-12-18 03:45:00+00:00 (5 sessions).

## 1. Paper account

| Metric | Value |
|---|---|
| Initial cash | INR 100,000.00 |
| Cash | INR 67,019.22 |
| Equity | INR 99,967.72 |
| Position value | INR 32,948.50 |
| Unrealized PnL | INR 141.75 |
| Realized PnL (closed) | INR -112.52 |
| Open positions | 7 |
| Paper return | -0.0323% |
| NIFTY over the same window | -1.046% |
| Position cost basis | INR 32,806.75 |
| Position gross return | 0.4321% |

Reconciliation of the equity change: equity change -32.28 INR = realized + unrealized 29.23 - entry costs of open positions 61.51 (= -32.28). Exact: the broker deducts entry costs from cash while position avg price excludes them.

Caveat: the paper book is only ~33% invested, so the equity return is not comparable to the NIFTY return; the position gross return is the fairer line.

Orders: 30 total, {'FILLED': 13, 'PENDING': 14, 'CANCELLED': 3}, 14 pending exits, 0 rejected.

## 2. Fill cost audit (per filled order)

| Order | Symbol | Side | Qty | Notional | Actual bps | Conservative bps | Verified bps | Adverse slippage bps |
|---|---|---|---|---|---|---|---|---|
| PB-000001 | ASIANPAINT | buy | 2 | 5,283.70 | 18.75 | 18.93 | 11.874 | +50.02 |
| PB-000002 | BSE | buy | 1 | 4,092.86 | 18.75 | 18.93 | 11.874 | -63.45 |
| PB-000003 | HDFCBANK | buy | 6 | 5,250.97 | 18.75 | 18.93 | 11.874 | +1.85 |
| PB-000004 | ITC | buy | 20 | 6,114.28 | 18.75 | 18.93 | 11.874 | +170.12 |
| PB-000005 | KOTAKBANK | buy | 10 | 5,242.67 | 18.75 | 18.93 | 11.874 | +35.73 |
| PB-000006 | M&M | buy | 1 | 3,515.46 | 18.75 | 18.93 | 11.874 | -27.07 |
| PB-000007 | POWERGRID | buy | 18 | 4,799.46 | 18.75 | 18.93 | 11.874 | -60.15 |
| PB-000008 | SBIN | buy | 5 | 5,678.97 | 18.75 | 18.93 | 11.874 | +77.14 |
| PB-000009 | SUNPHARMA | buy | 3 | 5,851.09 | 18.75 | 18.93 | 11.874 | -204.10 |
| PB-000010 | TATACONSUM | buy | 4 | 4,621.63 | 18.75 | 18.93 | 11.874 | +100.61 |
| PB-000017 | ITC | sell | 20 | 5,867.60 | 17.25 | 17.43 | 36.518 | +362.03 |
| PB-000025 | SBIN | sell | 5 | 5,465.90 | 17.25 | 17.43 | 38.439 | -178.58 |
| PB-000028 | SUNPHARMA | sell | 3 | 6,261.76 | 17.25 | 17.43 | 34.872 | -59.06 |

## 3. Backtest expectation (latest swing walk-forward)

`reports\backtests\swing_event_20261217T163245.json` (run 20261217T163245): fold returns [0.698, -0.243, -1.014, 1.509, -0.478]%, fold exposures [3.162, 6.769, 8.976, 8.597, 7.858]%, avg holding 12.12 bars.

## 4. Deviations

| ID | Severity | Deviation | Measured | Explanation |
|---|---|---|---|---|
| D1 | MEDIUM | Paper fills costed with the pre-2.0 schedule (and no DP charge) | buys actual 18.75 bps vs conservative 18.93 / verified 11.87; sells actual 17.25 vs conservative 17.43 / verified 36.61 | The session started 2026-12-14, before the 2026-12-18 cost correction, so fills used the conservative assumptions (matches within ~0.2 bps). On buys the verified schedule is CHEAPER (zero brokerage, lower SEBI); on sells it is EXPENSIVE because of the Rs 15.34 DP charge that neither model had at the time. Going forward the service loads the verified schedule including DP. No trading decision is affected. |
| D2 | LOW | Fill price vs same-day close (execution proxy, not clean slippage) | mean adverse +15.78 bps per fill | Fill prices are compared with the same day's close. The dispersion is large per fill (+362 to -204 bps) because fills land on different bars than the order dates, so this proxy is noisy. It is tracked for gross mis-execution only; the assumed 7 bps/side is not verifiable from 13 fills. |
| D3 | HIGH | Paper exposure is far above the backtest's | paper ~33.0% invested vs backtest avg 7.1% (3.2-9.0% by fold) | The paper manager runs a multi-position book (7-10 names) while the walk-forward simulation averaged ~7% exposure. Paper P&L variance will be much larger than the backtest's, so paper results cannot validate the backtest's return scale - only its operations. |
| D4 | HIGH | Sample size: no statistical comparison is possible yet | 5 sessions vs ~16 years of backtest | With 5 sessions, the paper equity path carries no information about the strategy's edge. The report tracks operations (fills, costs, exposure) and must not be read as a verdict on profitability. |

Nothing here is waved through: D1 is a documented cost-schedule lag, D3/D4 mean paper P&L cannot validate the backtest's profitability at this stage. The session keeps running; the weekly review re-checks these deviations.
