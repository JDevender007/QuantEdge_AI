# Portfolio Risk Research (Cycle 27, Phase 3)

Pre-registration: `experiments/cycle_27/configs/p3_portfolio_risk.yaml`. Existing risk controls unchanged; live trading disabled. Descriptive metrics - stress scenarios cannot pass or fail a strategy.

## Tail metrics (monthly returns)

| Series | n | Vol (ann.) | Worst | Skew | Ex. kurt | VaR95 | CVaR95 | VaR99 | CVaR99 | Normal VaR95 | Max DD |
|---|---|---|---|---|---|---|---|---|---|---|---|
| w_ew | 176 | 0.1503 | -0.1839 | -0.147 | 3.063 | 0.0528 | 0.0871 | 0.0909 | 0.154 | 0.0613 | -0.4008 |
| w_min_variance_shrunk | 176 | 0.1333 | -0.1631 | -0.395 | 2.063 | 0.0502 | 0.0788 | 0.0823 | 0.1287 | 0.0531 | -0.2978 |
| NIFTY | 203 | 0.1658 | -0.2325 | -0.405 | 2.774 | 0.0616 | 0.0929 | 0.1023 | 0.1493 | 0.0694 | -0.2934 |

## Volatility targeting (w_min_variance_shrunk, monthly, 12m window)

| Config | Sharpe | Max DD | Mean exposure | DSR (n=3) | Verdict |
|---|---|---|---|---|---|
| baseline | 0.913 | -0.2978 | - | - | - |
| target_10pct | 0.805 | -0.2801 | 0.802 | 0.9739 | KILL |
| target_12pct | 0.83 | -0.2978 | 0.886 | 0.9774 | KILL |
| target_15pct | 0.868 | -0.2978 | 0.937 | 0.9849 | KILL |

## Stress scenarios (paper book, existing limits)

Paper book: 7 positions, gross exposure 32.96%, equity INR 99,967.72.

### B1 consecutive losses at max risk (Rs 100/trade on Rs 20k)

- Daily limit (Rs 200) trips after **2** worst-case losses.
- Weekly limit (Rs 400) after **4**.
- Max-drawdown shutdown (Rs 1000) after **10**.

### B2 gap crash at current exposure

| Scenario | Equity impact % | Equity impact INR (Rs 20k) |
|---|---|---|
| gap_5pct | -1.648% | -329.59 |
| gap_10pct | -3.296% | -659.18 |
| gap_20pct | -6.592% | -1318.37 |
| gap_30pct | -9.888% | -1977.55 |

### B3-B6

- Correlation spike: portfolio vol 0.010799 -> 0.016874 (x1.563), mean pairwise corr 0.316.
- Volatility spike: exposure 33% -> ~11% under ATR x3.
- Liquidity: Cycle 27 P4: Rs 500k needed 0.003 median bars at 5% participation; with volume /10 it is ~0.03 bars - still not binding for NIFTY-50 names.
- Sector concentration: NOT TESTABLE - no sector mapping in the project; largest single name is 16.1% of the invested book.

## Reading

- Vol targeting is judged on Sharpe, drawdown and DSR (n=3): see the verdicts.
- The stress results show how fast the EXISTING limits would stop trading in a
  crash: the 5% drawdown shutdown at Rs 1,000 is hit by a ~30% gap at 33% exposure.
- Nothing here changes the risk configuration or trading behavior.
