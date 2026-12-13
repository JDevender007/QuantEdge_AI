# Improvement Cycle 17 (2026-12-13): PIT low-volatility portfolio diagnostic

## Design (fixed ex ante)

`scripts/lowvol_research.py`: at each month-end rank PIT members by
trailing 6-month realized volatility (daily adjusted log returns,
≥100 obs), hold the lowest-volatility quintile equal-weight for the
following month. Benchmark: PIT equal-weight of all vol-eligible
members; identical turnover-cost model (25 bps/side base, 0 gross).

## Results (114 monthly returns, ~2017–2026)

| Portfolio (25 bps/side) | Total | CAGR | Vol | Sharpe | Max DD |
|---|---|---|---|---|---|
| Low-vol quintile | +186.5% | 11.71% | 14.63% | 0.834 | −21.4% |
| PIT equal-weight | +253.3% | 14.21% | 17.70% | 0.845 | −33.0% |

- Excess: −0.23%/month, t = −0.99 net (−0.60 gross) — not significant
- Gross: low-vol Sharpe 0.91 vs bench 0.85; CAGR 12.98% vs 14.28%
- Turnover 38%/month vs benchmark 2%
- Subperiod Sharpe (low-vol): 0.95 (2016–19), 0.89 (2020–22), 0.73 (2023–)

## Interpretation

The low-volatility effect shows its classic defensive signature —
materially lower volatility and drawdown (−21% vs −33%) for
**equal** net Sharpe — but no significant excess return over the
equal-weight benchmark in this universe/window. As a return-seeking
selection it adds nothing beyond benchmark beta (consistent with
cycles 12–13); as a risk overlay it is a portfolio-construction
choice, not an alpha claim, and is not adopted into any strategy.
Artifacts: `reports/research/lowvol_portfolio_25bps.json` (+ `_0bps`).
