# Improvement Cycle 13 (2026-12-13): PIT monthly momentum portfolio diagnostic

## Design (fixed ex ante, standard parameters)

`scripts/momentum_research.py`: at each month-end, rank point-in-time
NIFTY-50 members (Wikipedia-interval membership, 75 symbols with bars)
by adjusted-close momentum (month −12 → −1, skipping the most recent
month), hold the top quintile equal-weight for the following month.
Costs charged per side on traded notional (turnover from membership
changes): base case 25 bps/side ≈ delivery all-in (brokerage ~5 +
STT 10 + stamp/exchange ~1.5 + slippage/spread ~7). Benchmark: PIT
equal-weight of all members with identical cost treatment. Research
diagnostic only — not connected to the trading path.

## Results (108 monthly returns, ~Dec 2017–Nov 2026)

| Portfolio (25 bps/side) | Total | CAGR | Vol | Sharpe (rf=0) | Max DD |
|---|---|---|---|---|---|
| Momentum top-quintile | +140.4% | 10.24% | 18.97% | 0.61 | −29.8% |
| PIT equal-weight bench | +210.2% | 13.40% | 17.97% | 0.80 | −33.0% |

- Excess momentum vs benchmark: −0.22%/month, t = −0.74 (not significant)
- Gross of all costs (0 bps): momentum CAGR 11.84% vs bench 13.47%,
  excess t = −0.35 — still behind; costs explain only ~1.6%/yr of the gap
- Turnover: momentum 48.5%/month vs benchmark 2.0%
- Yearly: momentum won in 2018/19/22/24 but lost heavily in the 2020
  crash-recovery whipsaw (−1.9% vs +18.5%) and 2025/26
- Subperiods (momentum): 2016–19 CAGR 7.3%, 2020–22 11.7%, 2023– 10.7%
  — positive absolute returns everywhere, driven by equity beta

## Interpretation

There is no detectable momentum premium in this PIT large-cap universe
over the window: the equal-weight benchmark dominates on both return
and Sharpe, net and gross. The always-long baseline beating learned
models in earlier cycles is the same phenomenon — in this universe and
window, diversified large-cap beta was the return, and selection
signals (ML, rules, momentum) subtracted value after costs. No
momentum strategy is adopted. Artifacts:
`reports/research/momentum_portfolio_25bps.json` (and `_0bps` gross).
