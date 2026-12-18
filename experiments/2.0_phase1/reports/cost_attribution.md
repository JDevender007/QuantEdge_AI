# P2 - Transaction-Cost Attribution

Generated from `config/costs.yaml` against the verified reference at https://zerodha.com/charges fetched 2026-12-18. Price assumption Rs 1000/share. Slippage + half-spread = 14 bps round trip (implicit, in fill price).

Every number is computed by `scripts/cost_attribution.py`; the configured rows call the real `calculate_costs` code path. No cost assumption was changed by this analysis.

## 1. Round-trip friction by ticket size

### Delivery (NSE)

| Notional | Qty | Configured explicit | Slippage | Configured all-in | Reference explicit | Reference all-in | Ref - conf |
|---|---|---|---|---|---|---|---|
| Rs 20,000 | 20 | 36.00 bps | 14.00 bps | 50.00 bps | 29.92 bps | 43.92 bps | -6.08 bps |
| Rs 50,000 | 50 | 33.64 bps | 14.00 bps | 47.64 bps | 25.32 bps | 39.32 bps | -8.32 bps |
| Rs 100,000 | 100 | 28.92 bps | 14.00 bps | 42.92 bps | 23.78 bps | 37.78 bps | -5.14 bps |
| Rs 500,000 | 500 | 25.14 bps | 14.00 bps | 39.14 bps | 22.55 bps | 36.55 bps | -2.59 bps |

Component detail (bps, round trip):

| Notional | Source | Brokerage | STT | Exchange | SEBI | Stamp | GST | DP |
|---|---|---|---|---|---|---|---|---|
| Rs 20,000 | configured | 10.000 | 20.000 | 0.594 | 2.000 | 1.500 | 1.907 | 0.000 |
| Rs 20,000 | reference | 0.000 | 20.000 | 0.614 | 0.020 | 1.500 | 0.114 | 7.670 |
| Rs 50,000 | configured | 8.000 | 20.000 | 0.594 | 2.000 | 1.500 | 1.547 | 0.000 |
| Rs 50,000 | reference | 0.000 | 20.000 | 0.614 | 0.020 | 1.500 | 0.114 | 3.068 |
| Rs 100,000 | configured | 4.000 | 20.000 | 0.594 | 2.000 | 1.500 | 0.827 | 0.000 |
| Rs 100,000 | reference | 0.000 | 20.000 | 0.614 | 0.020 | 1.500 | 0.114 | 1.534 |
| Rs 500,000 | configured | 0.800 | 20.000 | 0.594 | 2.000 | 1.500 | 0.251 | 0.000 |
| Rs 500,000 | reference | 0.000 | 20.000 | 0.614 | 0.020 | 1.500 | 0.114 | 0.307 |

### Intraday (NSE)

| Notional | Qty | Configured explicit | Slippage | Configured all-in | Reference explicit | Reference all-in | Ref - conf |
|---|---|---|---|---|---|---|---|
| Rs 20,000 | 20 | 17.30 bps | 14.00 bps | 31.30 bps | 10.63 bps | 24.63 bps | -6.67 bps |
| Rs 50,000 | 50 | 14.94 bps | 14.00 bps | 28.94 bps | 10.63 bps | 24.63 bps | -4.31 bps |
| Rs 100,000 | 100 | 10.22 bps | 14.00 bps | 24.22 bps | 8.27 bps | 22.27 bps | -1.95 bps |
| Rs 500,000 | 500 | 6.44 bps | 14.00 bps | 20.44 bps | 4.49 bps | 18.49 bps | -1.95 bps |

Component detail (bps, round trip):

| Notional | Source | Brokerage | STT | Exchange | SEBI | Stamp | GST | DP |
|---|---|---|---|---|---|---|---|---|
| Rs 20,000 | configured | 10.000 | 2.500 | 0.594 | 2.000 | 0.300 | 1.907 | 0.000 |
| Rs 20,000 | reference | 6.000 | 2.500 | 0.614 | 0.020 | 0.300 | 1.194 | 0.000 |
| Rs 50,000 | configured | 8.000 | 2.500 | 0.594 | 2.000 | 0.300 | 1.547 | 0.000 |
| Rs 50,000 | reference | 6.000 | 2.500 | 0.614 | 0.020 | 0.300 | 1.194 | 0.000 |
| Rs 100,000 | configured | 4.000 | 2.500 | 0.594 | 2.000 | 0.300 | 0.827 | 0.000 |
| Rs 100,000 | reference | 4.000 | 2.500 | 0.614 | 0.020 | 0.300 | 0.834 | 0.000 |
| Rs 500,000 | configured | 0.800 | 2.500 | 0.594 | 2.000 | 0.300 | 0.251 | 0.000 |
| Rs 500,000 | reference | 0.800 | 2.500 | 0.614 | 0.020 | 0.300 | 0.258 | 0.000 |

## 2. Breakeven edge (per round trip, all-in)

Gross return a trade must earn just to net zero after costs and slippage (configured / reference schedule).

| Mode | Notional | 5d | 5d ann. | 30d | 30d ann. | 60d | 60d ann. |
|---|---|---|---|---|---|---|---|
| delivery | Rs 20,000 | 50.0 / 43.9 | 25.2% / 22.1% | 50.0 / 43.9 | 4.2% / 3.7% | 50.0 / 43.9 | 2.1% / 1.8% |
| delivery | Rs 50,000 | 47.6 / 39.3 | 24.0% / 19.8% | 47.6 / 39.3 | 4.0% / 3.3% | 47.6 / 39.3 | 2.0% / 1.6% |
| delivery | Rs 100,000 | 42.9 / 37.8 | 21.6% / 19.0% | 42.9 / 37.8 | 3.6% / 3.2% | 42.9 / 37.8 | 1.8% / 1.6% |
| delivery | Rs 500,000 | 39.1 / 36.6 | 19.7% / 18.4% | 39.1 / 36.6 | 3.3% / 3.1% | 39.1 / 36.6 | 1.6% / 1.5% |
| intraday | Rs 20,000 | 31.3 / 24.6 | 15.8% / 12.4% | 31.3 / 24.6 | 2.6% / 2.1% | 31.3 / 24.6 | 1.3% / 1.0% |
| intraday | Rs 50,000 | 28.9 / 24.6 | 14.6% / 12.4% | 28.9 / 24.6 | 2.4% / 2.1% | 28.9 / 24.6 | 1.2% / 1.0% |
| intraday | Rs 100,000 | 24.2 / 22.3 | 12.2% / 11.2% | 24.2 / 22.3 | 2.0% / 1.9% | 24.2 / 22.3 | 1.0% / 0.9% |
| intraday | Rs 500,000 | 20.4 / 18.5 | 10.3% / 9.3% | 20.4 / 18.5 | 1.7% / 1.6% | 20.4 / 18.5 | 0.9% / 0.8% |

## 3. Sensitivity (delivery, Rs 100,000, one factor at a time)

| Factor | Value | Explicit bps | Slippage bps | All-in bps |
|---|---|---|---|---|
| sebi_pct | 0.0001 | 28.92 | 14.00 | 42.92 |
| sebi_pct | 1e-06 | 26.94 | 14.00 | 40.94 |
| brokerage_pct | 0.0005 | 28.92 | 14.00 | 42.92 |
| brokerage_pct | 0.0 | 24.20 | 14.00 | 38.20 |
| exchange_txn_pct | 2.97e-05 | 28.92 | 14.00 | 42.92 |
| exchange_txn_pct | 3.07e-05 | 28.94 | 14.00 | 42.94 |
| dp_charge_inr_sell | 0.0 | 28.92 | 14.00 | 42.92 |
| dp_charge_inr_sell | 15.34 | 30.45 | 14.00 | 44.45 |
| slippage_bps_per_side | 0.0 | 28.92 | 4.00 | 32.92 |
| slippage_bps_per_side | 5.0 | 28.92 | 14.00 | 42.92 |
| slippage_bps_per_side | 10.0 | 28.92 | 24.00 | 52.92 |
| slippage_bps_per_side | 15.0 | 28.92 | 34.00 | 62.92 |

## 4. Realized costs in recorded backtests

| Family | Report | Mode | Trades | Median explicit RT bps | Mean | Aggregate bps |
|---|---|---|---|---|---|---|
| intraday | 20261214T115239 | intraday | 34 | 17.30 | 17.30 | n/a |
| pead | 20261218T114620 | delivery | 66 | 36.08 | 36.07 | 36.05 |
| positional | 20261218T063013 | delivery | 233 | 36.04 | 36.17 | 36.18 |
| swing | 20261217T163245 | delivery | 532 | 35.84 | 36.08 | 36.05 |

Realized explicit charges exclude slippage (it lives in the fill prices): add 14 bps for full friction.

## 5. Hypothesis verdicts

| ID | Verdict | Evidence |
|---|---|---|
| H1 SEBI 100x | CONFIRMED | configured 2.000 bps vs reference 0.020 bps per round trip at Rs 100k |
| H2 delivery brokerage | CONFIRMED | configured 4.000 bps vs reference 0.000 bps at Rs 100k (10.0 bps at Rs 20k) |
| H3 missing DP charge | CONFIRMED | reference DP 1.53 bps at Rs 100k, 7.67 bps at Rs 20k |
| H4 STT+slippage dominate | CONFIRMED at Rs 100k+ | 90% of reference all-in friction (20.0 STT + 14.0 slippage of 37.8 bps) |
| H5 realized matches model | CONFIRMED | positional median 36.04 bps vs configured 36.00 bps at Rs 20k; intraday median 17.30 bps |

## 6. Proposal (requires approval - nothing changed)

The configured model OVERSTATES delivery round-trip friction by 5.1 bps at Rs 100k (42.9 vs 37.8 bps all-in). Proposed `config/costs.yaml` + `cost_model.py` correction:

- delivery `brokerage_pct: 0.0` (verified zero for retail equity delivery);
- `sebi_pct: 0.000001` (Rs 10/crore, both modes);
- delivery `exchange_txn_pct: 0.0000307` (NSE);
- add a sell-side DP charge (Rs 15.34/scrip) to `ModeCosts`/`CostBreakdown`;
- GST base: include SEBI charges (negligible, ~0.1 bps).

This correction makes backtests slightly MORE favorable, so it must not be used to re-rank or promote any strategy: breakeven stays ~38 bps all-in at Rs 100k and no strategy family currently passes the promotion gates (Phase 2 context: PEAD KILL PF 0.724). Approval requested before applying.
