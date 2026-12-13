# Improvement Cycle 18 (2026-12-13): PIT value (earnings-yield) diagnostic

## Design (fixed ex ante)

`scripts/value_research.py`: at each month-end rank PIT members by
earnings yield = latest announced annual EPS / month-end adjusted
close (exact NSE announcement dates where parsed, else +60d), hold
the top quintile equal-weight for the following month. Benchmark:
PIT equal-weight of all EY-eligible members; identical turnover-cost
model (25 bps/side base, 0 gross).

## Results (120 monthly returns, ~2017–2026)

| Portfolio (25 bps/side) | Total | CAGR | Vol | Sharpe | Max DD |
|---|---|---|---|---|---|
| Value top-quintile EY | +273.0% | 14.07% | 22.59% | 0.697 | −46.7% |
| PIT equal-weight | +302.3% | 14.93% | 16.88% | 0.915 | −31.6% |

- Excess: +0.026%/month, t = 0.08 net (0.20 gross) — zero either way
- Gross: value CAGR 14.71% vs bench 15.00%; Sharpe 0.72 vs ~0.92
- Value quintile carries materially higher vol/DD (value traps in
  drawdowns: 2018 −9.4%, 2020 −3.9% vs bench +21.4%)
- Subperiods: strong only post-2023 (CAGR 17.5%, Sharpe 1.04) — but
  benchmark was equally strong then; relative excess ≈ 0 throughout

## Interpretation

No value premium over PIT equal-weight large caps in this window, net
or gross. With momentum (cycle 13), low-volatility (17), and value
(18) all tested PIT with identical costs/benchmarks, the classic
factor map for this universe is complete — and uniformly shows the
equal-weight benchmark dominating selection. Nothing adopted.
Artifacts: `reports/research/value_portfolio_25bps.json` (+ `_0bps`).
