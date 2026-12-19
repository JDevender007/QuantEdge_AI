# CYCLE_26_EXPERIMENT_REGISTER

Cycle 26 of QUANTEDGE AI 2.0 on branch `research/cycle-26` (from `de7be82`).
Every experiment is pre-registered under `experiments/cycle_26/configs/` and kept
here whatever its outcome - failed experiments are never removed.

Status key: **PASS** · **KILL** (failed pre-registered gates) · **STOPPED** (branch closed
by its own pre-registered logic) · **INFRA** (tooling result) · **PENDING** (not run yet).

## Phase 0 - repository inspection (2026-12-19)

| ID | Check | Status | Result |
|---|---|---|---|
| C26-P0 | Repo state, register/report review, module inventory, tests | PASS (INFRA) | Clean tree at `de7be82`; CatBoost 1.2.10 available; reusable: models (dataset/runner/classifiers/walkforward), research (calibration, cross_section, validation_stats), backtesting (engine, cost_model, execution_simulator), strategies; suite 247 passed + 1 skipped. Branch `research/cycle-26` created; `main` untouched |

## Phase 1 - P5 meta-labeling

Pre-registration: `experiments/cycle_26/configs/p5_meta_labeling.yaml`.
Primary: LR direction_5 classifier (non-flat candidates). Secondary: LR / LightGBM /
CatBoost on purged cross-fitted primary scores (4 folds, 35-day embargo), calibrated
(sigmoid, cv=3). Thresholds 0.30–0.90, selected on validation only, min 100 retained.

| ID | Hypothesis | Status | Key measured result | Artifacts |
|---|---|---|---|---|
| C26-P5-1 | Meta-labeling improves the primary's net economics | **STOPPED** (mechanical USEFUL ×3, not usable) | Primary only: val mean −2.1 bps (PF 0.987), test −27.6 bps (PF 0.815). Val AUC 0.548/0.555/0.561. Val-selected thresholds 0.50/0.60/0.55. Retained: LR val +138 bps (CI 22–257) but test **−22 bps** (CI −42..−1.5); LGBM val +563, test +132 on **23 trades** (CI −26..272); CatBoost val +338, test +92 on 77 trades (CI −67..308, median −37.8). Val gains not corroborated; fat-tailed labels make the mean screen fragile | `experiments/cycle_26/results/p5_meta_labeling.json`, `p5_meta_labeling_robustness.json`, `experiments/cycle_26/predictions/`, `experiments/cycle_26/models/` (local), `P5_META_LABELING.md` |

**Why the branch stops:** the primary signal has no edge (PF < 1 on val and test; AUC
barely above 0.5), and no meta-labeled variant shows repeatable net-of-cost improvement -
the retained test expectancy is negative (LR) or statistically indistinguishable from
zero on 23–77 trades (LGBM/CatBoost). This matches the pre-registration's stop rationale
even though AUC was marginally above the 0.5 trigger.

**Findings worth keeping:**
- Purged cross-fitting is essential: in-sample primary scores would inflate the
  secondary labels (implemented and unit-tested).
- `future_return_5` is fat-tailed (std 4.7%, extremes ±50–66%), so mean-based trade
  metrics must always be paired with median/winsorized statistics.
- Threshold selection on 800–1,500 val trades does not transfer to 23–1,500 test trades.

## Phase 2 - intraday event-driven research

Pre-registration: `experiments/cycle_26/configs/p2_intraday_events.yaml` (written after an
exploratory run; the exploratory results are preserved separately and never merged).
Data: Yahoo 5m bars, 75 symbols, 21 sessions (2026-11-19..12-18); no 15m history.
Execution: next-bar open, stop-before-target, forced flat 15:15 IST, verified intraday
statutory charges + 7 bps/side slippage.

| ID | Hypothesis | Status | Key measured result | Artifacts |
|---|---|---|---|---|
| C26-P2-H1 | Opening-range breakout (baseline rule) | KILL | 682 trades, mean −22.1 bps (CI −28.1..−17.2), PF 0.421 | `experiments/cycle_26/results/p2_intraday_events.json` |
| C26-P2-H2 | VWAP trend continuation | KILL | 1,324 trades, −22.7 bps (−29.1..−16.6), PF 0.400 | same |
| C26-P2-H3 | Volume-confirmed breakout | KILL | 546 trades, −18.7 bps (−26.1..−12.0), PF 0.467 | same |
| C26-P2-H4 | Intraday volatility expansion | KILL | 735 trades, −23.4 bps (−29.8..−17.9), PF 0.409 | same |
| C26-P2-H5 | Failed-breakout reversal (short) | KILL | 820 trades, −21.3 bps (−29.6..−10.9), PF 0.446 | same |
| C26-P2-H6 | Time-of-day conditional | KILL | 277 trades, −21.0 bps (−29.9..−12.9), PF 0.499 | same |
| C26-P2-H7 | Market confirmation (NIFTY EMA trend) | KILL | 614 trades, −18.9 bps (−24.5..−14.1), PF 0.470 | same |

Entry-edge diagnostic (net bps at 1..24 bars, statutory costs, no slippage): negative at
every horizon for every hypothesis (−1.1 to −12.3 bps) - there is no gross entry edge to
harvest. Regime splits are all negative (BULL_TREND −20..−23 bps; HIGH_VOLATILITY −20..−32).
No hypothesis passed; nothing is promoted. Report: `INTRADAY_EVENT_RESEARCH.md`.

## Phase 3 - long-horizon portfolio construction

Pre-registration: `experiments/cycle_26/configs/p3_factor_portfolio.yaml`.
PIT NIFTY-50 membership + announced fundamentals; factors momentum_12_1, low_vol_252,
quality_margin, earnings_growth; equal-weight combined ranks; top-10 EW and inverse-vol;
holdings 1/3/6/12 months; benchmark NIFTY 50; 37.8 bps round trip per cohort; 3 independent
periods. Not available (documented): NIFTY 500, sector mapping, PIT valuation, delisted names.

| ID | Hypothesis | Status | Key measured result | Artifacts |
|---|---|---|---|---|
| C26-P3-1 | Combined factor ranking beats NIFTY 50 | KILL | 12 configs. Only `h6_invvol` passes the mechanical rule: +1.77%/6mo excess, t 2.006, but one period is negative and Bonferroni t* for 16 tests is 2.87. `h1` is negative (−0.24..−0.26%/mo). | `experiments/cycle_26/results/p3_factor_portfolio.json`, `LONG_HORIZON_PORTFOLIO.md` |
| C26-P3-2 | Single-factor rankings (3-month hold) | KILL | Momentum +1.20% excess (t 1.958, 3/3 periods positive - most consistent); low-vol +0.08% (t 0.16); quality −0.07% (t −0.09); earnings growth +0.49% (t 0.54) | same |

**Verdict:** nothing survives multiple testing; survivorship bias favors these numbers.
P3 is the only direction with a plausible positive pattern, so any follow-up must be a
new pre-registered confirmation, not a promotion.

## Phase 4/5/6 - validation, selection, deliverables

| ID | Item | Status | Result |
|---|---|---|---|
| C26-VAL | Statistical validation of survivors | NONE SURVIVED | No hypothesis in Cycle 26 met its pre-registered bar, so DSR/PBO/multiple-testing apply only as the Bonferroni checks already reported (P5: CIs; P3: t* 2.87). |
| C26-SEL | Phase 5 ranking | DONE | See `CYCLE_26_COMPARISON.md`: P3 first (borderline), P5 second (no repeatable gain), P2 third (reliably negative). |
| C26-DEL | Final deliverables | DONE | `P5_META_LABELING.md`, `INTRADAY_EVENT_RESEARCH.md`, `LONG_HORIZON_PORTFOLIO.md`, `CYCLE_26_COMPARISON.md`, this register; artifacts under `experiments/cycle_26/` |

## Follow-up - P3 validation battery

Pre-registration: `experiments/cycle_26/configs/p3_validation.yaml`. Block-bootstrap
CIs, Deflated Sharpe with n_trials = 16, PBO (CSCV, 8 blocks) over the H=3 matrix and a
7-variant specification curve for momentum.

| ID | Hypothesis | Status | Key measured result | Artifacts |
|---|---|---|---|---|
| C26-F1 | Do the two borderline P3 leads survive deflation? | **L1 PASSES** / L2 KILL | L1 momentum h3: mean excess +1.20%/quarter, bootstrap CI [+0.07%, +2.40%] excludes 0, **DSR 0.957** (>= 0.95), PBO 0.271, specification curve 7/7 variants positive (median t 1.60) -> INVITE_DEEPER_VALIDATION. L2 combined h6 invvol: CI excludes 0 but DSR 0.870 -> KILL | `experiments/cycle_26/results/p3_validation.json`, `p3_cohorts.parquet`, section appended to `LONG_HORIZON_PORTFOLIO.md` |

**Caveats for C26-F1 (do not over-read):** DSR 0.957 is just above the bar; the universe has
survivorship bias (current constituents applied historically), which can inflate momentum;
n = 54 quarterly cohorts; PBO used fillna(0) for configs without a valid cohort that date
(documenting a deviation from the literal pre-registration, which could not know the shape).
"Invite deeper validation" means a broader-universe, portfolio-level walk-forward - NOT paper
trading and NOT a profitable-strategy claim.

| C26-F2 | Portfolio-level walk-forward of the momentum signal (compounded, overlapping 3- and 6-tranche books, verified per-trade costs incl. DP) | KILL | 176 months (2012-2026). 3 tranches: CAGR 8.90% vs NIFTY 11.43%, Sharpe 0.59 vs 0.76, max DD −31.3%, DSR 0.607, cost drag 1.49%/yr, turnover 7.7×/yr; monthly excess CI [−0.62%, +0.29%], all 3 period thirds negative. 6 tranches: CAGR 9.09%, Sharpe 0.60, DSR 0.612, cost drag 0.78%/yr, thirds also negative. The validated cohort signal does NOT survive portfolio construction against NIFTY 50 | `experiments/cycle_26/configs/p3_momentum_portfolio.yaml`, `experiments/cycle_26/results/p3_momentum_portfolio.json`, `p3_momentum_equity.parquet`, section appended to `LONG_HORIZON_PORTFOLIO.md` |

**C26-F2 conclusion:** the cohort-level DSR pass did not survive compounding, per-name DP costs
and volatility drag - the portfolio underperforms NIFTY 50 on both CAGR and Sharpe, and the
excess is indistinguishable from zero with every period third negative. The momentum direction
is now KILLED at the portfolio level; no further work is justified without a broader universe
and a fundamentally better signal.
