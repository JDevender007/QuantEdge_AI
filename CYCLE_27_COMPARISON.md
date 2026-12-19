# CYCLE_27_COMPARISON

Cycle 27 · Portfolio Intelligence, Risk Forecasting and Quantitative Optimization ·
Branch `research/cycle-27` · 2026-12-19

**Headline: no candidate in Cycle 27 passed its pre-registered rule.** The strongest
directions are risk-based portfolio weighting and regime-transition exposure cuts; both
improve risk-adjusted metrics over equal weight but neither clears Deflated Sharpe 0.95
after multiple-testing adjustment.

## 1. What was tested

| Phase | Question | Result |
|---|---|---|
| 1 | Does better allocation beat better prediction? (22 configs) | KILL - but risk-based weighting is the strongest direction measured |
| 2 | Can volatility be forecast better than a baseline, and does it improve allocation? | KILL - no model meets the >2% QLIKE rule; GARCH-based allocation is worse |
| 3 | Can portfolio risk controls improve outcomes? | Vol targeting KILL; tail/stress metrics informative |
| 4 | Is derivatives data available? | Daily NSE F&O data AVAILABLE (free, verified); tick depth BLOCKED |
| 5 | Do regimes improve allocation? (6 configs) | KILL - drawdowns improve, DSR doesn't |

(Phase 6 is this validation/comparison.)

## 2. Key numbers

**Allocation (Phase 1, monthly, ₹100k, NIFTY 11.53% CAGR / 0.761 Sharpe):**

| Config | CAGR | Sharpe | Max DD | DSR |
|---|---|---|---|---|
| min-variance (sample cov) | 12.82% | **0.960** | −28.7% | 0.916 |
| quarterly rebalance | 11.14% | 0.857 | −26.6% | **0.927** |
| risk parity | 12.45% | 0.887 | −34.4% | 0.895 |
| inverse-vol | 12.12% | 0.858 | −35.5% | 0.876 |
| EW baseline | 11.67% | 0.810 | −40.1% | 0.839 |

**Volatility (Phase 2):** best test QLIKE EGARCH −5.6402 vs EWMA −5.6016 (CI excludes 0 but
only 0.69%, below the 2% rule). Inverse-vol allocation with GARCH vol: Sharpe 0.662 vs
1.025 with trailing 20-day vol.

**Risk (Phase 3):** monthly CVaR95 - min-variance 7.9%, EW 8.7%, NIFTY 9.3%. Vol targeting
Sharpe 0.805–0.868 vs 0.913 baseline (KILL). At 33% exposure a −20% gap is −6.59% equity,
breaching the 5% shutdown. Existing limits stop trading after 2 (daily), 4 (weekly) or 10
(drawdown) worst-case losses at ₹20k.

**Regime (Phase 5):** best Sharpe 0.836 (transition cut) and 0.828 (regime weight switch);
drawdowns −30.9% to −35.0% vs −40.8% static; all DSR ≤ 0.9463 (KILL).

## 3. Statistical validation (Phase 6)

- **PBO** over the 23-config Phase 1 matrix (monthly portfolio returns, the correct unit):
  **0.371** - below 0.5, so in-sample winners still tend to rank above median out of
  sample. The allocation matrix is not pure noise.
- **DSR** was applied per configuration with the trial count of its phase (22 / 3 / 6);
  none reached 0.95.
- **Cost sensitivity** (min-variance): Sharpe 0.940 / 0.913 / 0.886 at 0x / 1x / 2x
  costs (CAGR 12.28 / 11.88 / 11.48%) - the result is cost-robust even though it does
  not clear the DSR bar.
- **Independent periods**: every phase reported three chronological thirds; no config
  had all thirds positive.
- **No survivor exists**, so there was nothing to re-validate - itself the result.

## 4. Direction ranking (Phase 5 selection criteria)

1. **Risk-based allocation (min-variance / risk parity)** - best risk-adjusted profile,
   PBO acceptable, cost-robust, operationally simple (monthly rebalance of 10 names).
   Closest to a real improvement; still not statistically established.
2. **Regime-aware exposure** - best drawdown control; the transition-based variant had
   the best Sharpe. Useful as a risk overlay, not as an edge.
3. **Volatility forecasting** - statistically marginal, economically harmful when used
   for allocation. Not a priority.
4. **Derivatives** - a data audit, not a strategy: daily data is feasible and free; tick
   data is blocked without a paid feed.

## 5. Honest conclusion

Cycle 27 did not find a repeatable trading advantage. It did find that **risk-based
weighting** consistently improves risk-adjusted outcomes relative to equal weight and
NIFTY (Sharpe 0.96 vs 0.81/0.76, drawdown −29% vs −40%), with an acceptable PBO and cost
robustness - the single most credible direction so far, one DSR step short of the bar.
Nothing was promoted; the paper session continues; live trading stays disabled.

## 6. Deliverables

`CYCLE_27_BASELINE.md` · `CYCLE_27_EXPERIMENT_REGISTER.md` · `PORTFOLIO_ALLOCATION_RESEARCH.md` ·
`VOLATILITY_FORECASTING_RESEARCH.md` · `PORTFOLIO_RISK_RESEARCH.md` · `DERIVATIVES_DATA_AUDIT.md` ·
`CYCLE_27_COMPARISON.md` · results in `experiments/cycle_27/results/`.

## Follow-up: allocation robustness battery (pre-registered)

8 fixed variants, DSR at n_trials = 8, EW baseline Sharpe 0.81.

| Variant | CAGR | Sharpe | Sortino | Calmar | Max DD | Turnover/yr | Cost/yr | DSR |
|---|---|---|---|---|---|---|---|---|
| minvar_k10_w252 | 12.22% | 0.903 | 1.495 | 0.388 | -31.52% | 0.83x | 0.43% | 0.9591 |
| minvar_k5_w252 | 10.58% | 0.782 | 1.233 | 0.298 | -35.52% | 0.17x | 0.1% | 0.8947 |
| minvar_k20_w252 | 9.77% | 0.714 | 1.117 | 0.246 | -39.71% | 1.73x | 0.88% | 0.853 |
| minvar_k10_w126 | 12.81% | 0.908 | 1.523 | 0.343 | -37.39% | 1.02x | 0.47% | 0.9604 |
| minvar_k10_w504 | 10.87% | 0.806 | 1.283 | 0.306 | -35.54% | 0.63x | 0.35% | 0.9164 |
| riskparity_k10_w252 | 12.5% | 0.884 | 1.513 | 0.357 | -35.0% | 0.1x | 0.11% | 0.9574 |
| invvol_k10_w252 | 12.1% | 0.861 | 1.468 | 0.344 | -35.2% | 0.09x | 0.11% | 0.9511 |
| minvar_shrunk_k10_w252 | 10.82% | 0.805 | 1.286 | 0.302 | -35.84% | 0.52x | 0.32% | 0.9135 |

- Variants beating EW Sharpe: 4/8 · median DSR 0.9337 · reference DSR 0.9591
- Spec-robust: False · Deflated-significant (reference): True
- **Family label: KILLED**
