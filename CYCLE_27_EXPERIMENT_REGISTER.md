# CYCLE_27_EXPERIMENT_REGISTER

Cycle 27 of QuantEdge AI on branch `research/cycle-27` (from `a14358c`, `main` at `5e4c3f6`).
Pre-registrations live under `experiments/cycle_27/configs/`; artifacts under
`experiments/cycle_27/`. Failed experiments are never removed.

Status key: **PASS** · **KILL** · **PROMISING** (passed its pre-registered screen) ·
**INFRA** · **PENDING**.

## Phase 0 - baseline audit (2026-12-19)

| ID | Item | Status | Result |
|---|---|---|---|
| C27-P0 | Repo inspection, branch creation, baseline report | PASS (INFRA) | Clean tree at `a14358c`; `main` untouched; suite 264 passed + 1 skipped; `CYCLE_27_BASELINE.md`; branch `research/cycle-27` |

## Phase 1 - portfolio allocation intelligence

Pre-registration: `experiments/cycle_27/configs/p1_portfolio_allocation.yaml`
(22-config matrix: 8 weighting, 5 factors, 4 frequencies, 5 adaptive/tier variants;
DSR at n_trials = 22; PROMISING requires CAGR + Sharpe > NIFTY, DSR >= 0.95 and
>= 2/3 positive period thirds).

| ID | Hypothesis | Status | Key measured result | Artifacts |
|---|---|---|---|---|
| C27-P1 | Better allocation beats better prediction | **KILL** (all 22) | Risk-based weighting helps materially but not decisively: min-variance Sharpe **0.960** / CAGR 12.82% / DD −28.7% vs EW 0.810 / 11.67% / −40.1% and NIFTY Sharpe 0.761 / CAGR 11.53%. Best DSR was `r_quarterly` at **0.9267** (Sharpe 0.857); all others below 0.92. Factor `quality`/`earnings_growth` are poor (CAGR 4.4-5.3%). Adaptive overlays and capital tiers changed little (₹20k DSR 0.823 vs ₹500k 0.842). No config reached DSR 0.95. | `experiments/cycle_27/results/portfolio_allocation.json`, `portfolio_allocation_equity.parquet`, `PORTFOLIO_ALLOCATION_RESEARCH.md`, `scripts/cycle27_portfolio_allocation.py` |

Process notes (recorded, not hidden):
- Two bugs were caught before the final run: weekly rebalance dates were grouped by ISO
  week NUMBER across years, and `min_variance` silently reused the shrinkage covariance
  (making it identical to `min_variance_shrunk`). Both fixed; the numbers above are from
  the corrected run.
- `value` factor is NOT tested: the project has no PIT valuation data. `NIFTY 500` is not
  available; NIFTY 50 is the benchmark. Survivorship caveat inherited.

## Phase 2 - volatility forecasting

Pre-registration: `experiments/cycle_27/configs/p2_volatility.yaml`.
50 symbols, target RV_5 (variance units), baselines hist20/hist60/EWMA-94, GARCH(1,1)/EGARCH/GJR
(fit on train, fixed parameters, causal recursion), RF/LightGBM regressors, quantile LGBM (10%),
split-conformal 90% intervals. Selection on validation; test reported.

| ID | Hypothesis | Status | Key measured result | Artifacts |
|---|---|---|---|---|
| C27-P2 | Better volatility forecasts than a simple baseline (by >2% QLIKE, CI excluding 0) and better allocation | **KILL** (no model meets the improvement rule; allocation killed) | Best val baseline EWMA-94 QLIKE −5.2815 vs GJR-GARCH −5.2942 (diff −0.0073, CI [−0.0393, 0.0227]); test EGARCH −5.6402 vs EWMA −5.6016 (diff −0.0387, CI [−0.0717, −0.0090] excludes 0 but is only 0.69% < 2%). GARCH beats hist20 on QLIKE at 1-day and 20-day horizons. Portfolio 5-day vol MAE 0.00778 (GARCH) vs 0.00799 (trailing). Allocation with GARCH 5-day vol: CAGR 5.80%, Sharpe 0.662 vs trailing-20-day vol 14.95%, Sharpe 1.025 -> GARCH vol HURTS. Conformal 90% coverage 0.904 (val) / 0.898 (test); 10% quantile coverage 0.108/0.121. 150/150 GARCH fits converged | `experiments/cycle_27/results/volatility_forecasting.json`, `VOLATILITY_FORECASTING_RESEARCH.md`, `src/quantedge/research/volatility.py`, `tests/unit/test_volatility.py`, `scripts/cycle27_volatility.py` |

Process notes (recorded, not hidden):
- Fixed before the final run: a NaN-weight guard in the rebalanced simulator (NaN passes a
  `<= 0` check), and the 2%-improvement flag (QLIKE is negative here, so the relative check
  must use absolute values).
- Side observation worth keeping: inverse-vol weighting on TRAILING 20-DAY vol (Sharpe 1.025,
  CAGR 14.95%) beat the Phase 1 inverse-vol variant on 252-day covariance vol (Sharpe 0.858).
  That is a post-hoc observation from a killed test, not a promoted result.

## Phase 3 - portfolio risk intelligence

Pre-registration: `experiments/cycle_27/configs/p3_portfolio_risk.yaml`. Existing risk controls
unchanged; descriptive/stress measurement only.

| ID | Hypothesis | Status | Key measured result | Artifacts |
|---|---|---|---|---|
| C27-P3-A | Tail metrics of the allocation equity curves | DESCRIPTIVE (INFER) | Monthly, 176/203 periods: min-variance vol 13.3% / worst −16.3% / CVaR95 7.9% / max DD −29.8% vs EW 15.0% / −18.4% / 8.7% / −40.1% and NIFTY 16.6% / −23.3% / 9.3% / −29.3%. Historical VaR95 is below the normal approximation everywhere (excess kurtosis 2.1-3.1): fat tails are real | `experiments/cycle_27/results/portfolio_risk.json`, `PORTFOLIO_RISK_RESEARCH.md` |
| C27-P3-B | Volatility targeting improves the risk-weighted config | **KILL** | Baseline Sharpe 0.913. Targets 10/12/15%: Sharpe 0.805/0.830/0.868 (all lower), max DD −28.0%/−29.8%/−29.8% vs −29.8%. DSR high but the Sharpe rule fails -> vol targeting does NOT help here | same |
| C27-P3-C | Stress scenarios on the paper book (existing limits) | BOUNDED MEASUREMENT | Gross 32.96%. Gap crash: −5% → −1.65%, −10% → −3.30%, −20% → **−6.59% (breaches the 5% shutdown)**, −30% → −9.89%. At max risk (₹100/trade on ₹20k): daily limit after 2 losses, weekly after 4, drawdown shutdown after 10. Correlation spike 1.56× portfolio vol (mean pairwise 0.32). ATR ×3 shrinks exposure 33%→11%. Liquidity not binding even at 1/10 volume. Sector concentration NOT TESTABLE (no sector mapping); largest name 16.1% | same |

## Phase 4 - derivatives data feasibility audit

Read-only audit (no purchases, no fabrication, no equity-price substitution): full table in
`DERIVATIVES_DATA_AUDIT.md`.

| ID | Item | Status | Key result |
|---|---|---|---|
| C27-P4 | NSE/index futures, OI, basis, rollover, expiry, options IV/OI, bid-ask, depth | AVAILABLE (daily) / BLOCKED (tick) | NSE UDiFF F&O bhavcopy verified live (HTTP 200) for 2024-01-01 and 2026-12-01; a 2026-12-01 sample has 38,004 contracts with OHLC, settlement, underlying price, OI, expiry, strike, option type (index + stock futures/options). Continuous futures, basis, rollover, expiry calendar and IV are constructible from it for free. Bid-ask/depth need a paid live feed or broker API -> BLOCKED. Pre-UDiFF history unverified (legacy archive paths 503/404). |

## Phase 5 - regime-aware portfolio allocation

Pre-registration: `experiments/cycle_27/configs/p5_regime_allocation.yaml`.
Uses the CAUSAL expanding-window regime labels (93.1% of sessions labeled), never the
production `regime_rule` (look-ahead thresholds). 6 fixed configs, DSR at n_trials = 6.

| ID | Hypothesis | Status | Key measured result | Artifacts |
|---|---|---|---|---|
| C27-P5 | Regime-aware exposure/cash/weighting beats static allocation | **KILL** (all 6) | R0 static: CAGR 11.58%, Sharpe 0.802, DD −40.8%, DSR 0.9446. R1 trend exposure: 11.54%, 0.822, DD −33.6%, DSR 0.9295. R2 defensive cash: 11.16%, 0.788, −40.7%, 0.9348. R3 regime weight switch: 11.21%, 0.828, −37.7%, 0.9375. R4 transition cut: 11.63%, **0.836**, −35.0%, **0.9463**. R5 low-vol boost: 10.02%, 0.787, −30.9%, 0.9246. Every config beat NIFTY Sharpe (0.761) but none reached DSR 0.95. Regime overlays cut drawdowns (best −30.9% vs −40.8% static) without adding enough risk-adjusted return | `experiments/cycle_27/results/regime_allocation.json`, `scripts/cycle27_regime_allocation.py` |

Side observation: the transition cut (R4) and regime weighting (R3) had the best Sharpe,
while the simple defensive mapping (R2) was the worst - consistent with "reduce exposure
around regime changes" rather than "hold cash in bad regimes".

## Phase 6 - statistical validation / comparison

| ID | Item | Status | Result |
|---|---|---|---|
| C27-P6 | Apply the validation toolkit to the cycle matrix | DONE - no survivor | PBO over the 23-config Phase 1 matrix (monthly portfolio returns) = **0.371** (< 0.5, selection not overfit). Cost sensitivity of min-variance: Sharpe 0.940/0.913/0.886 at 0x/1x/2x costs. DSR per config at each phase's trial count (22/3/6): none >= 0.95. No config had all three period thirds positive. Nothing to re-validate because nothing passed. |

Final deliverables: `CYCLE_27_BASELINE.md`, `PORTFOLIO_ALLOCATION_RESEARCH.md`,
`VOLATILITY_FORECASTING_RESEARCH.md`, `PORTFOLIO_RISK_RESEARCH.md`,
`DERIVATIVES_DATA_AUDIT.md`, `CYCLE_27_COMPARISON.md`, this register; artifacts under
`experiments/cycle_27/`.

## Follow-up - allocation robustness battery

Pre-registration: `experiments/cycle_27/configs/p1b_allocation_robustness.yaml` (8 fixed
variants, DSR at n_trials = 8, EW baseline Sharpe 0.810).

| ID | Hypothesis | Status | Key measured result | Artifacts |
|---|---|---|---|---|
| C27-F1 | The risk-based allocation family is specification-robust | **KILLED** (family) | Only **4/8** variants beat the EW Sharpe: minvar w252 0.903, w126 0.908, risk parity 0.884, invvol 0.861 vs minvar K5 0.782, K20 0.714, w504 0.806, shrunk 0.805. Median DSR 0.9337. Reference DSR (n=8) 0.9591 >= 0.95, but spec-robustness fails -> family label KILLED. K is the sensitive choice | `experiments/cycle_27/results/allocation_robustness.json`, `scripts/cycle27_allocation_robustness.py`, appended to `CYCLE_27_COMPARISON.md` |

Deviation (recorded, not hidden): the reference variant used a 60-row minimum for the
covariance history instead of Phase 1's 126, so it reproduces the family rather than the
exact Phase 1 config (Sharpe 0.903 vs 0.960). The family conclusion is driven by the K
sensitivity, which is independent of that guard.

**Cycle 27 is now closed:** no direction passed its pre-registered rule, and the strongest
one (risk-based allocation) is not specification-robust.

## Follow-up - NIFTY derivatives daily study

Pre-registration: `experiments/cycle_27/configs/p4b_derivatives_study.yaml`. NSE UDiFF F&O
bhavcopy ingested for 2025-12-01..2026-12-19 (259 trading days; raw files not kept), near-month
NIFTY futures + nearest-expiry option OI, descriptive predictive check only.

| ID | Hypothesis | Status | Key measured result | Artifacts |
|---|---|---|---|---|
| C27-F2 | Basis / OI change / PCR predict NIFTY returns | NO SIGNAL | basis: IC 1d −0.084 (t −1.34), IC 5d −0.184 (t −2.97), non-overlap 5d −0.198 (t −1.42); OI change: −0.109 / −0.191 / −0.047 (t −0.33); basis change and PCR ≈ 0. None meets the rule (\|t\|>2 on both horizons, same sign, non-overlap t>2). The negative 5-day IC of basis/OI is directionally interesting but not robust | `experiments/cycle_27/datasets/nifty_derivatives_daily.parquet`, `experiments/cycle_27/results/derivatives_study.json`, `experiments/cycle_27/reports/derivatives_study.md`, `scripts/cycle27_derivatives_study.py` |

Note: 259 days is a short sample for a 5-day target; the non-overlapping check (52 points) is
what kills the two marginal signals. Re-testing would need a longer archive (pre-UDiFF
history remains unverified).

## Follow-up - pre-UDiFF archive probe

| ID | Item | Status | Result |
|---|---|---|---|
| C27-F3 | Retrieve pre-2024 derivatives bhavcopy | **BLOCKED** | UDiFF-pattern archive exists from 2024-01-01 (HTTP 200) but not 2023-01-02 or earlier (404). Legacy paths on `archives.nseindia.com` / `nsearchives.nseindia.com` return 503 even with browser-like User-Agent/Referer (WAF-style block, 8 date probes). Feasible extension: 2024-01 onward (~3x the original sample) from the verified archive. |
| C27-F4 | Extend the derivatives study to 2024-01..2026-12 (731 days) | **ONE SIGNAL PASSES** (descriptive) | OI change: IC 1d −0.077 (t −2.08), 5d −0.152 (t −4.14), non-overlap 5d −0.198 (t −2.41), Q5-Q1 −0.70% -> worth_studying TRUE (rising near-month OI predicts LOWER NIFTY returns over 1-5 days). Basis: −0.075/−0.146 (t −3.97) but non-overlap t −1.58 -> no. Basis change and PCR: no. This is a descriptive signal, not a strategy: at ~70 bps per 5 days it would be roughly cost-neutral for a long-short even before further validation | `experiments/cycle_27/results/derivatives_study_extended.json`, `experiments/cycle_27/reports/derivatives_study_extended.md`, `experiments/cycle_27/datasets/nifty_derivatives_daily.parquet` (731 days) |

Volatility forecasting, portfolio risk intelligence, derivatives data audit, regime-aware
allocation and final validation are not started (execution control: one phase at a time).
