# Long-Horizon Portfolio Construction (Cycle 26, Phase 3)

Top-10 PIT members, cost 37.8 bps per cohort, benchmark NIFTY 50. Three independent chronological periods. Factors are equal-weight combined - never optimized on returns.

| Config | Cohorts | Mean excess | t | Win rate vs NIFTY | Portfolio mean | NIFTY mean | Periods (+/3) | Verdict |
|---|---|---|---|---|---|---|---|---|
| combined_h1_ew | 170 | -0.0026 | -1.304 | 0.524 | 0.00744 | 0.01004 | 0/3 | KILL |
| combined_h1_invvol | 170 | -0.0024 | -1.202 | 0.535 | 0.00763 | 0.01004 | 0/3 | KILL |
| combined_h3_ew | 56 | +0.0061 | 1.096 | 0.571 | 0.03379 | 0.02774 | 2/3 | KILL |
| combined_h3_invvol | 56 | +0.0062 | 1.131 | 0.554 | 0.03393 | 0.02774 | 2/3 | KILL |
| combined_h6_ew | 28 | +0.0180 | 1.982 | 0.607 | 0.07407 | 0.05604 | 2/3 | KILL |
| combined_h6_invvol | 28 | +0.0177 | 2.006 | 0.643 | 0.07376 | 0.05604 | 2/3 | PROMISING |
| combined_h12_ew | 13 | +0.0192 | 0.84 | 0.538 | 0.14277 | 0.12356 | 2/3 | KILL |
| combined_h12_invvol | 13 | +0.0189 | 0.859 | 0.615 | 0.14242 | 0.12356 | 2/3 | KILL |
| momentum_12_1_h3_ew | 54 | +0.0120 | 1.958 | 0.648 | 0.03969 | 0.02772 | 3/3 | KILL |
| low_vol_252_h3_ew | 56 | +0.0008 | 0.16 | 0.429 | 0.02854 | 0.02774 | 1/3 | KILL |
| quality_margin_h3_ew | 39 | -0.0007 | -0.094 | 0.513 | 0.0273 | 0.02799 | 2/3 | KILL |
| earnings_growth_h3_ew | 28 | +0.0049 | 0.54 | 0.5 | 0.03136 | 0.02647 | 2/3 | KILL |

## Per-period detail (independent thirds)

| Config | Period | Cohorts | Mean excess | t |
|---|---|---|---|---|
| combined_h1_ew | 1 | 57 | -0.0007 | -0.187 |
| combined_h1_ew | 2 | 57 | -0.0049 | -1.323 |
| combined_h1_ew | 3 | 56 | -0.0021 | -0.861 |
| combined_h1_invvol | 1 | 57 | -0.0003 | -0.082 |
| combined_h1_invvol | 2 | 57 | -0.0049 | -1.295 |
| combined_h1_invvol | 3 | 56 | -0.0019 | -0.803 |
| combined_h3_ew | 1 | 19 | +0.0129 | 1.06 |
| combined_h3_ew | 2 | 19 | -0.0029 | -0.357 |
| combined_h3_ew | 3 | 18 | +0.0083 | 1.065 |
| combined_h3_invvol | 1 | 19 | +0.0135 | 1.132 |
| combined_h3_invvol | 2 | 19 | -0.0027 | -0.316 |
| combined_h3_invvol | 3 | 18 | +0.0079 | 1.087 |
| combined_h6_ew | 1 | 10 | +0.0376 | 2.139 |
| combined_h6_ew | 2 | 9 | -0.0039 | -0.373 |
| combined_h6_ew | 3 | 9 | +0.0183 | 1.136 |
| combined_h6_invvol | 1 | 10 | +0.0384 | 2.208 |
| combined_h6_invvol | 2 | 9 | -0.0046 | -0.454 |
| combined_h6_invvol | 3 | 9 | +0.0171 | 1.165 |
| combined_h12_ew | 1 | 5 | +0.0482 | 1.262 |
| combined_h12_ew | 2 | 4 | -0.0193 | -0.447 |
| combined_h12_ew | 3 | 4 | +0.0215 | 0.529 |
| combined_h12_invvol | 1 | 5 | +0.0473 | 1.319 |
| combined_h12_invvol | 2 | 4 | -0.0192 | -0.446 |
| combined_h12_invvol | 3 | 4 | +0.0213 | 0.559 |
| momentum_12_1_h3_ew | 1 | 18 | +0.0198 | 1.988 |
| momentum_12_1_h3_ew | 2 | 18 | +0.0077 | 0.669 |
| momentum_12_1_h3_ew | 3 | 18 | +0.0084 | 0.795 |
| low_vol_252_h3_ew | 1 | 19 | +0.0107 | 1.203 |
| low_vol_252_h3_ew | 2 | 19 | -0.0063 | -0.632 |
| low_vol_252_h3_ew | 3 | 18 | -0.0022 | -0.346 |
| quality_margin_h3_ew | 1 | 13 | -0.0267 | -2.173 |
| quality_margin_h3_ew | 2 | 13 | +0.0088 | 0.776 |
| quality_margin_h3_ew | 3 | 13 | +0.0158 | 1.272 |
| earnings_growth_h3_ew | 1 | 10 | -0.0096 | -0.609 |
| earnings_growth_h3_ew | 2 | 9 | +0.0071 | 0.394 |
| earnings_growth_h3_ew | 3 | 9 | +0.0188 | 1.437 |

## Not available (documented, not faked)

- Value factor: no PIT valuation multiples (PE/PB/market cap) in the data.
- Sector-relative strength: no sector mapping.
- NIFTY 500 benchmark: no index bars; NIFTY 50 is the only benchmark.
- Delisted securities: the universe is built from current constituents; survivorship bias is inherited and acknowledged.

Decision rule: PROMISING only if mean excess > 0, t > 2 and at least 2 of 3 periods positive; otherwise KILL. No combo is a profitable-strategy claim.

## Interpretation (written after the run)

- **16 configurations were tested** (12 combined + 4 single-factor). Only
  `combined_h6_invvol` passes the mechanical rule, at **t = 2.006** with a
  NEGATIVE middle period (−0.46%). The Bonferroni threshold for 16 tests is
  **t* ≈ 2.87**, so it does not survive multiple testing - treat it as KILL.
- **Momentum** is the most consistent single factor: +1.2% per quarter excess
  with **3/3 periods positive** (t = 1.96) - the most stable pattern in the
  table, yet still below the t > 2 rule and far below t*.
- One-month holding is **negative** (−0.24..−0.26%/month excess): monthly
  turnover at ~38 bps per round trip eats the ranking.
- Low-vol, quality and earnings-growth are flat (t < 0.6): the fundamental
  factors available here do not separate returns in this sample.
- Direction of the better results (3-6 month holds, momentum-led) is
  economically plausible, but **nothing here is significant after
  multiple-testing adjustment** and the survivorship bias works in FAVOR of
  these numbers. No configuration is promoted.


## Validation battery (Cycle 26 follow-up, pre-registered)

Deflated Sharpe uses n_trials = 16; PBO uses the 6-config H=3 matrix.

| Lead | Cohorts | Mean excess | Bootstrap 95% CI | CI > 0 | DSR | DSR >= 0.95 | Final |
|---|---|---|---|---|---|---|---|
| L1_momentum_h3 | 54 | +0.0120 | [+0.0007, +0.0240] | True | 0.957 | True | INVITE_DEEPER_VALIDATION |
| L2_combined_h6_invvol | 28 | +0.0177 | [+0.0008, +0.0363] | True | 0.8699 | False | KILL |

PBO (H=3 matrix): **0.271** over 70 combinations (6 configs x 56 cohorts).

Specification curve (momentum):

| Variant | Cohorts | Mean excess | t |
|---|---|---|---|
| V1_base | 54 | +0.0120 | 1.958 |
| V2_k5 | 54 | +0.0092 | 0.989 |
| V3_k20 | 54 | +0.0065 | 1.597 |
| V4_bench_ew | 54 | +0.0039 | 0.639 |
| V5_h6 | 27 | +0.0245 | 2.129 |
| V6_month_start | 43 | +0.0046 | 0.56 |
| V7_invvol | 54 | +0.0116 | 2.07 |

Specification robustness: 7/7 variants positive, median t 1.597 -> **SPEC-ROBUST**.

## Momentum portfolio walk-forward (compounded, overlapping tranches)

Capital Rs 1,000,000, monthly rebalance, top-10 EW, verified delivery
costs per trade (incl. DP), DSR at n_trials = 16.

| Variant | Months | Total | CAGR | NIFTY CAGR | Sharpe | NIFTY Sharpe | Sortino | Max DD | DSR | Cost drag/yr | Turnover/yr | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| tranches_3 | 176 | 249.05% | 8.9% | 11.43% | 0.592 | 0.761 | 0.889 | -31.31% | 0.6071 | 1.49% | 7.74x | KILL |
| tranches_6 | 176 | 258.22% | 9.09% | 11.43% | 0.6 | 0.761 | 0.899 | -32.29% | 0.6124 | 0.78% | 3.85x | KILL |
