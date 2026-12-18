# P2 - Transaction-Cost Attribution

Generated from `costs.yaml` against the verified reference at https://zerodha.com/charges fetched 2026-12-18. Price assumption Rs 1000/share. Slippage + half-spread = 14 bps round trip (implicit, in fill price).

Every number is computed by `scripts/cost_attribution.py`; the configured rows call the real `calculate_costs` code path. No cost assumption was changed by this analysis.

## 1. Round-trip friction by ticket size

### Delivery (NSE)

| Notional | Qty | Configured explicit | Slippage | Configured all-in | Reference explicit | Reference all-in | Ref - conf |
|---|---|---|---|---|---|---|---|
| Rs 20,000 | 20 | 29.92 bps | 14.00 bps | 43.92 bps | 29.92 bps | 43.92 bps | +0.00 bps |
| Rs 50,000 | 50 | 25.32 bps | 14.00 bps | 39.32 bps | 25.32 bps | 39.32 bps | +0.00 bps |
| Rs 100,000 | 100 | 23.78 bps | 14.00 bps | 37.78 bps | 23.78 bps | 37.78 bps | +0.00 bps |
| Rs 500,000 | 500 | 22.55 bps | 14.00 bps | 36.55 bps | 22.55 bps | 36.55 bps | +0.00 bps |

Component detail (bps, round trip):

| Notional | Source | Brokerage | STT | Exchange | SEBI | Stamp | GST | DP |
|---|---|---|---|---|---|---|---|---|
| Rs 20,000 | configured | 0.000 | 20.000 | 0.614 | 0.020 | 1.500 | 0.114 | 7.670 |
| Rs 20,000 | reference | 0.000 | 20.000 | 0.614 | 0.020 | 1.500 | 0.114 | 7.670 |
| Rs 50,000 | configured | 0.000 | 20.000 | 0.614 | 0.020 | 1.500 | 0.114 | 3.068 |
| Rs 50,000 | reference | 0.000 | 20.000 | 0.614 | 0.020 | 1.500 | 0.114 | 3.068 |
| Rs 100,000 | configured | 0.000 | 20.000 | 0.614 | 0.020 | 1.500 | 0.114 | 1.534 |
| Rs 100,000 | reference | 0.000 | 20.000 | 0.614 | 0.020 | 1.500 | 0.114 | 1.534 |
| Rs 500,000 | configured | 0.000 | 20.000 | 0.614 | 0.020 | 1.500 | 0.114 | 0.307 |
| Rs 500,000 | reference | 0.000 | 20.000 | 0.614 | 0.020 | 1.500 | 0.114 | 0.307 |

### Intraday (NSE)

| Notional | Qty | Configured explicit | Slippage | Configured all-in | Reference explicit | Reference all-in | Ref - conf |
|---|---|---|---|---|---|---|---|
| Rs 20,000 | 20 | 10.63 bps | 14.00 bps | 24.63 bps | 10.63 bps | 24.63 bps | +0.00 bps |
| Rs 50,000 | 50 | 10.63 bps | 14.00 bps | 24.63 bps | 10.63 bps | 24.63 bps | +0.00 bps |
| Rs 100,000 | 100 | 8.27 bps | 14.00 bps | 22.27 bps | 8.27 bps | 22.27 bps | +0.00 bps |
| Rs 500,000 | 500 | 4.49 bps | 14.00 bps | 18.49 bps | 4.49 bps | 18.49 bps | +0.00 bps |

Component detail (bps, round trip):

| Notional | Source | Brokerage | STT | Exchange | SEBI | Stamp | GST | DP |
|---|---|---|---|---|---|---|---|---|
| Rs 20,000 | configured | 6.000 | 2.500 | 0.614 | 0.020 | 0.300 | 1.194 | 0.000 |
| Rs 20,000 | reference | 6.000 | 2.500 | 0.614 | 0.020 | 0.300 | 1.194 | 0.000 |
| Rs 50,000 | configured | 6.000 | 2.500 | 0.614 | 0.020 | 0.300 | 1.194 | 0.000 |
| Rs 50,000 | reference | 6.000 | 2.500 | 0.614 | 0.020 | 0.300 | 1.194 | 0.000 |
| Rs 100,000 | configured | 4.000 | 2.500 | 0.614 | 0.020 | 0.300 | 0.834 | 0.000 |
| Rs 100,000 | reference | 4.000 | 2.500 | 0.614 | 0.020 | 0.300 | 0.834 | 0.000 |
| Rs 500,000 | configured | 0.800 | 2.500 | 0.614 | 0.020 | 0.300 | 0.258 | 0.000 |
| Rs 500,000 | reference | 0.800 | 2.500 | 0.614 | 0.020 | 0.300 | 0.258 | 0.000 |

## 2. Breakeven edge (per round trip, all-in)

Gross return a trade must earn just to net zero after costs and slippage (configured / reference schedule).

| Mode | Notional | 5d | 5d ann. | 30d | 30d ann. | 60d | 60d ann. |
|---|---|---|---|---|---|---|---|
| delivery | Rs 20,000 | 43.9 / 43.9 | 22.1% / 22.1% | 43.9 / 43.9 | 3.7% / 3.7% | 43.9 / 43.9 | 1.8% / 1.8% |
| delivery | Rs 50,000 | 39.3 / 39.3 | 19.8% / 19.8% | 39.3 / 39.3 | 3.3% / 3.3% | 39.3 / 39.3 | 1.6% / 1.6% |
| delivery | Rs 100,000 | 37.8 / 37.8 | 19.0% / 19.0% | 37.8 / 37.8 | 3.2% / 3.2% | 37.8 / 37.8 | 1.6% / 1.6% |
| delivery | Rs 500,000 | 36.6 / 36.6 | 18.4% / 18.4% | 36.6 / 36.6 | 3.1% / 3.1% | 36.6 / 36.6 | 1.5% / 1.5% |
| intraday | Rs 20,000 | 24.6 / 24.6 | 12.4% / 12.4% | 24.6 / 24.6 | 2.1% / 2.1% | 24.6 / 24.6 | 1.0% / 1.0% |
| intraday | Rs 50,000 | 24.6 / 24.6 | 12.4% / 12.4% | 24.6 / 24.6 | 2.1% / 2.1% | 24.6 / 24.6 | 1.0% / 1.0% |
| intraday | Rs 100,000 | 22.3 / 22.3 | 11.2% / 11.2% | 22.3 / 22.3 | 1.9% / 1.9% | 22.3 / 22.3 | 0.9% / 0.9% |
| intraday | Rs 500,000 | 18.5 / 18.5 | 9.3% / 9.3% | 18.5 / 18.5 | 1.6% / 1.6% | 18.5 / 18.5 | 0.8% / 0.8% |

## 3. Sensitivity (delivery, Rs 100,000, one factor at a time)

| Factor | Value | Explicit bps | Slippage bps | All-in bps |
|---|---|---|---|---|
| sebi_pct | 0.0001 | 24.58 | 14.00 | 38.58 |
| sebi_pct | 1e-06 | 22.25 | 14.00 | 36.25 |
| brokerage_pct | 0.0005 | 26.97 | 14.00 | 40.97 |
| brokerage_pct | 0.0 | 22.25 | 14.00 | 36.25 |
| exchange_txn_pct | 2.97e-05 | 22.22 | 14.00 | 36.22 |
| exchange_txn_pct | 3.07e-05 | 22.25 | 14.00 | 36.25 |
| dp_charge_inr_sell | 0.0 | 22.25 | 14.00 | 36.25 |
| dp_charge_inr_sell | 15.34 | 23.78 | 14.00 | 37.78 |
| slippage_bps_per_side | 0.0 | 22.25 | 4.00 | 26.25 |
| slippage_bps_per_side | 5.0 | 22.25 | 14.00 | 36.25 |
| slippage_bps_per_side | 10.0 | 22.25 | 24.00 | 46.25 |
| slippage_bps_per_side | 15.0 | 22.25 | 34.00 | 56.25 |

## 4. Realized costs in recorded backtests

| Family | Report | Mode | Trades | Median explicit RT bps | Mean | Aggregate bps |
|---|---|---|---|---|---|---|
| intraday | 20261214T115239 | intraday | 34 | 17.30 | 17.30 | n/a |
| pead | 20261218T114620 | delivery | 66 | 36.08 | 36.07 | 36.05 |
| positional | 20261218T063013 | delivery | 233 | 36.04 | 36.17 | 36.18 |
| swing | 20261217T163245 | delivery | 532 | 35.84 | 36.08 | 36.05 |

Realized explicit charges exclude slippage (it lives in the fill prices): add 14 bps for full friction.

## 5. Post-correction verification

The configured schedule now matches the verified reference: Rs 100k all-in 37.78 vs 37.78 bps (delta +0.00 bps); Rs 20k all-in 43.92 vs 43.92 bps.

Pre-2.0 assumptions are preserved in `config/costs_conservative.yaml` (`QUANTEDGE_COST_PRESET=conservative`) for promotion decisions.
