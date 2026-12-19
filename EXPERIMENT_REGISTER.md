# EXPERIMENT_REGISTER — QuantEdge AI

Living registry of research experiments (successful / failed / inconclusive). **Failed experiments
are never removed** (non-negotiable rule 8). Maintained from 2.0 Phase 1 onward; cycles 1–34
entries synthesized from `docs/improvement_cycle_*.md` and saved artifacts.
Status key: **KILL** = failed pre-registered gates · **REFINE** = mixed/inconclusive ·
**ADOPTED** = in use · **BLOCKED** = data/tooling-limited · **INFRA** = infrastructure result.

## Era: development phases 1–13 + cycles 1–24 (baseline, prompt `b8d8c02`)

| ID | Hypothesis / experiment | Status | Key measured result | Artifacts |
|---|---|---|---|---|
| B1 | ML direction_5: LogReg/RF/XGB/LGBM/CatBoost vs majority | KILL | val bacc 0.30–0.39 vs 0.333 baseline; test net −0.01%…−0.12%; only LR gate-approved (val) yet test −0.006% | `experiments/results/20261211T155140/results.json` |
| B2 | Deep: LSTM/GRU/TCN/Transformer (RTX 3050) | KILL | test sim ≈ chance; GRU +5.9%→−10.0% sign flip 1y→5y; regime-fragile | `experiments/results/deep_*` |
| B3 | Triple-barrier target (TP+5/SL−3/20 bars) | REFINE→KILL | best classification (val BA 0.405), gross PF 1.14 → **net 0.87** at 25 bps; thresholds degrade | `reports/research/barrier_event_{0,25}bps.json` |
| B4 | Ensemble (weighted/stacking/regime-aware/calibrated) | KILL | equal-weight test +0.077% but val −0.059% → gate rejected; weighted val PF 0.96 | `experiments/results/ensemble_20261213T095528/results.json` |
| B5 | Uncertainty/confidence rejection | REFINE | does not generalize (margin ≥0.25 val PF 0.684) | `experiments/cycle25/uncertainty.json` |
| B6 | Optuna HPO (train/val only) | REFINE | gains did not transfer to walk-forward | cycle 3 docs |
| B7 | Horizon diagnostic 1/3/5/10/20 | KILL | val PF < 1.0 at every horizon | cycle 12 docs |
| B8 | PIT factor portfolios: momentum / low-vol / value | KILL | momentum excess −0.22%/mo t=−0.74; value t=0.08; low-vol ties Sharpe; EW bench +210.2% dominates | `reports/research/{momentum,lowvol,value}_portfolio_{0,25}bps.json` |
| B9 | News sentiment incremental value | INCONCLUSIVE | only 106 scored articles; E5 not run | cycle 25 README |
| B10 | Intraday 5m ORB rule | BLOCKED | deep panel is daily; no 15m data; family needs intraday bars | cycle 30 docs |
| B11 | Futures execution scoping | BLOCKED | Yahoo exposes no Indian futures tickers (404s) | cycle 20 docs |
| B12 | Scalping | BLOCKED (by design) | needs licensed tick/depth data | final acceptance |
| B13 | Paper clock + journal machinery | ADOPTED (infra) | continuous hourly clock since 2026-12-13, 0 feed errors | `reports/paper_trading/` |

## Era: cycles 25–34 (deep-panel walk-forward era, current `main`)

| ID | Hypothesis / experiment | Status | Key measured result | Artifacts |
|---|---|---|---|---|
| C25-E1 | Exclude HIGH_VOLATILITY regime from barrier fires | KILL | val PF 0.777 < baseline 0.870 | `experiments/cycle25/regime.json` |
| C25-E2 | Breadth ≥ 0.50 filter | REFINE | val PF 0.902, test 0.801 — val up, test down | `experiments/cycle25/breadth.json` |
| C25-E3 | Top-half turnover (liquidity) filter | KILL | val PF 0.807 | `experiments/cycle25/liquidity.json` |
| C25-E4 | Cost-aware EV gate | VACUOUS | identical to baseline (no trades filtered) | `experiments/cycle25/cost_ev.json` |
| C26 | Probability calibration (sigmoid/isotonic) | REFINE→KILL | ECE 0.142→0.032 fixed; event PF still <1 (test 0.659) | `experiments/cycle26/calibration.json` |
| C28 | Corrected fold-slicing engine + full re-runs | INFRA | every prior backtest had truncated folds; verdicts superseded | `docs/improvement_cycle_28.md` |
| C29 | Yahoo data fix (explicit period1/period2, 1d) | INFRA | 10y daily, 2010→2026 panel established | `docs/improvement_cycle_29.md` |
| C30 | Deep-panel WF5 (75 syms): positional & swing | KILL | positional 229 trades t 0.80 PF 1.106 PF@2× 1.007; swing 532 trades PF 1.006 PF@2× 0.875 | `reports/backtests/{positional,swing}_event_20261217*.json` |
| C31 | Paper-clock automation + regime attribution diag | INFRA (read-only) | 7 slots/day, shadow gate reads `regime_rule` | cycle 31 docs |
| C32 | H1 SIDEWAYS-entry block (causal regime labels) | KILL | t 1.257 ✗, PF 1.194 ✗ (gate 1.2), PF@2× 1.086 ✓ — all-gates pre-registration honored | `docs/improvement_cycle_32.md` |
| C33 | Post-close review + weekly automation | INFRA | 15:30 run processes full bar; weekly review bot scheduled Sat 10:00 IST | `reports/paper_trading/paper_review_*.md` |
| C34 | PEAD earnings-data unblock: merge-refresh + first real WF5 | KILL | 75-sym: 79 trades t −1.04 PF 0.724 PF@2× 0.469; 0/79 targets hit; 50-sym also fails; block claim was stale | `docs/improvement_cycle_34.md`, `reports/backtests/pead_event_20261218T*.json` |

## Era: 2.0 Phase 1 (this phase)

| ID | Hypothesis / experiment | Status | Key measured result | Artifacts |
|---|---|---|---|---|
| 2.0-P1-A | Reproduce all five prompt baseline findings from artifacts | PASS | 5/5 exact (audit §2); 7/7 model sha256 intact | `BASELINE_AUDIT.md` §2 |
| 2.0-P1-B | Current-pipeline health check (v4, 50 syms, LR) | PASS (infra) / KILL (edge) | trains cleanly, splits healthy (83k/38k/39k); gate rejected (val PF 1.011, test net −0.135%) | `experiments/results/20261218T131659/` |
| 2.0-P1-C | Re-execute frozen baseline run (saved config) | FAIL (documented) | 3 blockers: v4→v1 feature mismatch, v1/label window mismatch → empty train/val, inputs overwritten (F1–F5) | `BASELINE_AUDIT.md` §5 |
| 2.0-P1-D | Full test suite + ruff on research branch | PASS | 219 passed, 1 skipped; ruff clean | this phase's run log |

## Era: 2.0 Phase 2 (S1 reproducibility + P2 cost attribution)

| ID | Hypothesis / experiment | Status | Key measured result | Artifacts |
|---|---|---|---|---|
| 2.0-R1 | Repo integrity: `.gitignore` pattern `models/` unintentionally excluded `src/quantedge/models/` | FIXED (INFRA) | 17 source files had NEVER been committed — a fresh clone could not import the package, and ruff never linted them; anchored patterns to repo root (`/models/`, `/logs/`), un-ignored files committed, 40 pre-existing lint errors fixed | `.gitignore`, `src/quantedge/models/` |
| 2.0-S1 | Reproducibility: record true provenance in run meta; reproduce from artifact | PASS (INFRA) | `features_version`/`label_version`/`symbols_effective`/`pit_mode`/`split_config`/`input_files` (sha256) now recorded from what was actually loaded (F1 fixed); `--features-version/--labels-version` flags; `models evaluate` resolves the run by artifact sha256, aligns to the recorded feature set, and reports drift; empty train split raises | `src/quantedge/models/{runner,dataset,registry}.py`, `src/quantedge/main.py`, `tests/unit/test_experiment_meta.py`, `tests/integration/test_real_data_pipeline.py` |
| 2.0-S1-E2E | Evaluate the frozen baseline artifact with the new reproduction path | CONDITIONAL (documented) | sha256 identified; pre-2.0 meta's `features_version: v1` is known-wrong (F1) → v4 fallback; aligned to 59 recorded features, 18 drifted columns dropped, split rows differ (recorded 540/120/200 vs 12,355/4,060/4,140) → drift, not reproduction; drifted-data test sim net −2.30%, PF 0.997 | `experiments/results/20261211T155140/results.json`, audit §5 |
| 2.0-P2 | Cost attribution vs verified broker schedule | MEASURED (H1–H5 confirmed) | Configured overstated delivery all-in friction by 5.1 bps @ ₹100k (42.9 vs 37.8 bps); SEBI 100× (2.0 vs 0.02 bps), delivery brokerage 4 bps vs 0, DP ₹15.34 missing (7.67 bps @ ₹20k), STT+slippage = 90% of friction @ ₹100k, realized 36.04 bps matches configured 36.00 @ ₹20k | `experiments/2.0_phase1/configs/p2_cost_attribution.yaml`, `experiments/2.0_phase1/reports/cost_attribution.md`, `scripts/cost_attribution.py` |
| 2.0-P2b | Apply verified cost schedule + keep conservative preset | APPLIED (user-approved 2026-12-18) | `costs.yaml` now the verified Zerodha/NSE schedule (delivery brokerage 0, intraday 0.03%, SEBI ₹10/cr, exchange 0.00307%, sell-side DP ₹15.34, GST base incl. SEBI); pre-2.0 values preserved verbatim in `costs_conservative.yaml` (`QUANTEDGE_COST_PRESET=conservative`) for promotion gates; verified schedule now equals the reference at all tiers (delta 0.00 bps, `cost_attribution_after_correction.md`); suite 225 passed + 1 skipped, ruff clean | `config/costs.yaml`, `config/costs_conservative.yaml`, `src/quantedge/backtesting/cost_model.py`, `experiments/2.0_phase1/reports/cost_attribution_{after_correction,conservative_recheck}.{md,json}` |

Note: the correction was applied only after explicit user approval; the pre-correction measurement
report (`cost_attribution.md`) is kept unchanged as the research record. Promotion decisions use the
conservative preset (pre-2.0 assumptions), so the correction cannot make a strategy look promotable.

## Era: 2.0 Phase 3 (market regime & breadth features)

| ID | Hypothesis / experiment | Status | Key measured result | Artifacts |
|---|---|---|---|---|
| 2.0-P3-A | Market-context features (breadth/VIX/causal regime) are causal and leak-free | PASS (INFRA) | Regime labels from the causal expanding-window rule (never production `regime_rule`); breadth from PIT members; truncation test proves breadth identical on overlapping history. Unit tests added | `src/quantedge/research/market_features.py`, `tests/unit/test_market_features.py` |
| 2.0-P3-B | Feature ablation: do market features add value? (pre-registered 7 runs, 50 symbols, LR + LGBM) | REFINE (no adoption) | LR: only `regime` passes the val screen (bacc 0.3709 vs 0.3700, PF 1.0722 vs 1.0430) but test vetoes (PF 0.9591 vs 1.0011); `vix` val PF 1.1257 but test 0.9636 and bacc lower -> KILL; `breadth`/`all` KILL. LGBM `all` passes val (0.3732/1.1369 vs 0.3718/1.1264) and test agrees (1.1184 vs 1.0578) -> invited to walk-forward confirmation only. No run gate-approved | `experiments/2.0_phase1/configs/p3_market_features.yaml`, `experiments/2.0_phase1/reports/p3_market_features.{md,json}`, `scripts/p3_market_features.py` |
| 2.0-P3-C | WF confirmation of LGBM market features (pre-registered, frozen params, 5 expanding folds) | KILL | Pooled OOF: baseline bacc 0.3610 / PF 0.929 / net −26.89% vs all bacc 0.3601 / PF 0.948 / net −23.20%. PF better and 3/5 folds better, but balanced accuracy is worse -> not confirmed by the pre-registered rule. Both arms lose OOS: the single-split gain did not generalize | `experiments/2.0_phase1/configs/p3b_wf_market_features.yaml`, `experiments/2.0_phase1/reports/p3b_wf_market_features.{md,json}`, `scripts/p3b_wf_market_features.py` |

## Era: 2.0 Phase 4 (liquidity-aware prediction & execution)

| ID | Hypothesis / experiment | Status | Key measured result | Artifacts |
|---|---|---|---|---|
| 2.0-P4-A | Liquidity features + optional sizing cap | PASS (INFRA) | 4 causal per-symbol features (Amihud-20, log turnover-20, turnover z-60, VWAP deviation) with truncation-causality tests; `compute_position_size` gains an OPTIONAL `max_bar_volume`/`max_participation_pct` cap (defaults unchanged; new `liquidity` limiting factor, unit-tested). Delivery-volume features out of scope (no delivery data in the free feed) | `src/quantedge/research/liquidity_features.py`, `src/quantedge/risk/position_sizing.py`, `tests/unit/test_liquidity.py` |
| 2.0-P4-B | Liquidity feature ablation (LR + LGBM, pre-registered) | KILL | LR: val PF 1.0254 vs 1.0430 (bacc +0.0002), test PF 0.9592 vs 1.0011. LGBM: val PF 1.0483 vs 1.1264, bacc 0.3687 vs 0.3718, test 0.9346 vs 1.0578. No gate approval; no adoption | `experiments/2.0_phase1/configs/p4_liquidity.yaml`, `experiments/2.0_phase1/reports/p4_liquidity.{md,json}`, `scripts/p4_liquidity.py` |
| 2.0-P4-C | Capacity scaling at ₹100k/₹500k/₹1M (descriptive) | NOT BINDING at paper scale | At 5% of trailing median bar volume: median days-to-fill 0.001/0.003/0.005 bars; 0% of the 50 symbols need more than one bar even at ₹1M. Liquidity is not the constraint for NIFTY-50 names at this capital; it matters only for much larger AUM or illiquid names | `experiments/2.0_phase1/reports/p4_liquidity.md` §2 |

## Era: 2.0 Phase 6 (cross-sectional ranking)

| ID | Hypothesis / experiment | Status | Key measured result | Artifacts |
|---|---|---|---|---|
| 2.0-P6-A | Cross-sectional metric toolkit (rank IC, quantile spreads, overlap guard) | PASS (INFRA) | Per-date Spearman IC, top/bottom quintile means, top excess vs EW universe, naive + non-overlapping t. Unit-tested on synthetic rankers (perfect → IC ≈ 1, reversed → ≈ −1, thin dates skipped, empty spreads handled) | `src/quantedge/research/cross_section.py`, `tests/unit/test_cross_section.py` |
| 2.0-P6-B | Rank stocks by 5-day forward return: top-vs-bottom tercile classifier, 50 symbols | **CONFIRMED (LGBM)** / KILL (LR) | LR: val IC 0.0216 (t 3.44) but top-excess t 0.21 -> KILL. LGBM: val IC 0.0351 (t 5.61, non-overlap t 2.18), top-excess 15.5 bps (t 3.16), LS 28.6 bps (t 3.40); TEST agrees: IC 0.0293 (t 5.46), top-excess 12.5 bps (t 3.41), LS 29.8 bps (t 5.30) | `experiments/2.0_phase1/configs/p6_cross_section.yaml`, `experiments/2.0_phase1/reports/p6_cross_section.{md,json}`, `scripts/p6_cross_section.py` |

Note on 2.0-P6-B: statistically confirmed relative edge (the first val+test positive result),
but economically BELOW costs - top-quintile excess is 12.5–15.5 bps per 5-day hold vs ~38 bps
round-trip friction at Rs 100k, and the long-short needs two round trips. Not promotable; it
justifies further work on holding period / conviction / portfolio construction.

## Era: 2.0 Phase 9 (statistical validation)

| ID | Hypothesis / experiment | Status | Key measured result | Artifacts |
|---|---|---|---|---|
| 2.0-P9-A | Validation toolkit: block bootstrap, Deflated Sharpe, PBO (CSCV) | PASS (INFRA) | Circular moving-block bootstrap (preserves autocorrelation; CI widens >1.5x on AR(0.8) data vs iid), Deflated Sharpe Ratio with the N-trial expectation, PBO via CSCV over T×N return matrices. Unit-tested on synthetic ground truth | `src/quantedge/research/validation_stats.py`, `tests/unit/test_validation_stats.py` |
| 2.0-P9-B | Apply P9 stats to the confirmed P6 signal (30-trial ledger) | **FRAGILE** (downgraded from CONFIRMED) | LGBM: val IC 0.0351 CI [0.0140, 0.0567], top-excess CI [0.0001, 0.0030], LS CI [0.0001, 0.0057]; but DSR at N=30 is 0.903 (LS) / 0.867 (top-excess) < 0.95, and PBO(val) = 0.583 >= 0.5. Test: DSR 1.000/0.923, PBO 0.393. CIs exclude zero, multiple-testing adjustment does not clear the bar | `experiments/2.0_phase1/configs/p9_statistical_validation.yaml`, `experiments/2.0_phase1/reports/p9_statistical_validation.{md,json}`, `scripts/p9_statistical_validation.py` |
| 2.0-P9-C | Bootstrap of the latest positional backtest trades | NO EVIDENCE | 233 trades: mean PnL 20.33 INR CI [−21.05, 58.99] (includes 0), PF 1.194 CI [0.831, 1.660] (includes 1) | `experiments/2.0_phase1/reports/p9_statistical_validation.{md,json}` §3 |

Note: P9 cannot promote anything. The P6 candidate keeps its recorded CONFIRMED screen but is
now explicitly FRAGILE under multiple-testing adjustment; no strategy or paper decision changes.

| 2.0-P6-C | Ranking economics: can the edge clear costs at longer holds / higher conviction? (pre-registered 9 configs: H 5/10/20 × K 5/10/20, Bonferroni t* 2.77) | KILL | Every config is net-negative on validation except H=20/K=5 (+13.8 bps, t 0.25 - noise, and test −41.7 bps). At H=5 the gross excess is only 6.9–9.5 bps vs 37.8 bps cost (net −28 to −31 bps, t −2.4 to −4.5). The P6 statistical IC does not translate into economic excess | `experiments/2.0_phase1/configs/p6b_ranking_economics.yaml`, `experiments/2.0_phase1/reports/p6b_ranking_economics.{md,json}`, `scripts/p6b_ranking_economics.py` |

## Era: 2.0 Phase 10 (paper trading vs backtest deviations)

| ID | Hypothesis / experiment | Status | Key measured result | Artifacts |
|---|---|---|---|---|
| 2.0-P10-A | Paper session vs backtest expectation: audit every deviation | TRACKED (no verdict possible) | 5 sessions: equity INR 99,967.72 (−0.032%), cash 67,019.22, 7 positions, 30 orders (13 filled, 14 pending exits, 3 cancelled, 0 rejected). Equity change reconciled exactly (realized+unrealized 29.23 − open entry costs 61.51 = −32.28). D1 MEDIUM: fills costed with the pre-2.0 schedule (buys 18.75 vs verified 11.87 bps; sells 17.25 vs 36.5 bps once DP is included). D2 LOW: fill-vs-close proxy noisy (+15.8 bps mean, 13 fills). D3 HIGH: paper ~33% invested vs backtest ~7% (3–9% by fold). D4 HIGH: 5 sessions cannot say anything about edge | `experiments/2.0_phase1/reports/p10_paper_deviation.{md,json}`, `scripts/p10_paper_deviation.py`, `reports/paper_trading/clock_state.json` |

## Era: 2.0 Phase 7 (news corpus unblock)

| ID | Hypothesis / experiment | Status | Key measured result | Artifacts |
|---|---|---|---|---|
| 2.0-P7-A | Unblock the news corpus (was 106 articles) | PASS (INFRA) | NSE announcements API supports date ranges: backfilled 2019-01..2026-12 filtered to the 50 universe symbols -> **66,715 articles**, all 50 symbols attributed. Root cause of the tiny corpus: `match_entities` silently dropped provider symbols outside the 5-entry alias map (fixed + tested). Forward collection scheduled weekdays 08:00/18:00 IST | `scripts/p7_news_backfill.py`, `scripts/news_collect.ps1`, `src/quantedge/news/schemas.py`, `tests/unit/test_news.py`, `experiments/2.0_phase1/reports/p7_news_backfill.json` |
| 2.0-P7-B | Incremental value of sentiment features (existing protocol) | KILL | Now EVALUATED with real coverage (val 26,502/38,511 rows with news): sentiment LOWERS val balanced accuracy 0.3708 vs 0.3750 (−0.0042) and PF 1.063 vs 1.137; test also worse (0.3682 vs 0.3711, PF 0.848 vs 0.898). Corpus limit removed, signal absent | `experiments/2.0_phase1/reports/p7_news_corpus.md`, `experiments/2.0_phase1/reports/p7_incremental_value.json` |
| 2.0-P7-C | FinBERT re-score variant (all 66,715 articles) | KILL | FinBERT re-scored corpus saved to a NEW file (original untouched); protocol re-run in memory: val bacc 0.3703 vs 0.3750 (−0.0047), val PF 1.006 vs 1.137; test 0.3680 / PF 0.844. Worse than the lexicon on PF - the scorer is not the limiter | `scripts/p7b_finbert_rescore.py`, `experiments/2.0_phase1/reports/p7b_finbert_incremental.json` |
| 2.0-P7-D | Event-window sentiment variant (earnings/guidance only) | KILL | 4,998 earnings + 25 guidance articles; val coverage 4,914 rows. val bacc 0.3755 vs 0.3750 (+0.0005) but val PF 1.095 vs 1.137 (−0.042); test bacc 0.3724 vs 0.3711, PF 0.895 vs 0.898. Accuracy ticks up, PF falls - the pre-registered rule requires both | `experiments/2.0_phase1/configs/p7c_event_sentiment.yaml`, `experiments/2.0_phase1/reports/p7c_event_sentiment.json`, `scripts/p7c_event_sentiment.py` |

## Era: 2.0 Phase 8 revisit (ensemble & portfolio construction on the ranking signal)

| ID | Hypothesis / experiment | Status | Key measured result | Artifacts |
|---|---|---|---|---|
| 2.0-P8-A | Does ensembling or weighting turn the P6 ranking economics positive? (2 pre-registered variants, t* 2.24) | KILL | Ensemble (mean LR/LGBM percentile rank, EW top-10): val gross 8.7 bps (t 0.84), net −29.1 bps (t −2.81); test net −23.2. Inverse-vol top-10: val gross 1.7 bps (t 0.18), net −36.1 bps (t −3.81). Reference LGBM EW was −30.9 bps. Ensemble is marginally less bad, inverse-vol worse; both still far below the 37.8 bps cost | `experiments/2.0_phase1/configs/p8_ranking_ensemble.yaml`, `experiments/2.0_phase1/reports/p8_ranking_ensemble.{md,json}`, `scripts/p8_ranking_ensemble.py` |

## Era: post-roadmap research extension (R-series)

| ID | Hypothesis / experiment | Status | Key measured result | Artifacts |
|---|---|---|---|---|
| R1 | Cross-sectional reversal (5d) vs 12-1 momentum control, rule-based (pre-registered, 2 signals, t* 2.24) | KILL | Reversal: val IC 0.0285 (t 3.66) and test 0.0185 (t 2.55) - a real ranking signal - but the tradable top-10 cohort captures almost none: val gross 1.6 bps (t 0.14), net −36.2 bps (t −3.31); test gross 8.2, net −29.6. Momentum: val IC 0.0081 (t 0.80), net −36.0; test net −43.3. The IC lives in the broad cross-section, not in the long-only top cohort | `experiments/2.0_phase1/configs/r1_reversal_momentum.yaml`, `experiments/2.0_phase1/reports/r1_reversal_momentum.{md,json}`, `scripts/r1_reversal_momentum.py` |

Note R1: profitable-looking IC without economic capture repeats the P6 pattern. A long-short
implementation (where the IC actually lives) doubles costs and is left for a future pre-registered
test, not added post-hoc.

## Era: Cycle 26 (branch `research/cycle-26`)

Cycle 26 has its own detailed register: `CYCLE_26_EXPERIMENT_REGISTER.md`.

| ID | Hypothesis / experiment | Status | Key measured result | Artifacts |
|---|---|---|---|---|
| C26-P5 | Meta-labeling of the direction primary (LR/LGBM/CatBoost secondaries) | STOPPED (no repeatable improvement) | Mechanical val screen passed for all 3, but retained test expectancy is negative (LR −22 bps, CI −42..−1.5) or indistinguishable from zero on 23–77 trades (LGBM/CatBoost, CIs include 0). Primary PF 0.987 val / 0.815 test. Branch closed; see the cycle register | `CYCLE_26_EXPERIMENT_REGISTER.md`, `P5_META_LABELING.md`, `experiments/cycle_26/` |

## Open slots (pre-registered before running, per roadmap)

`2.0-P3 regime/breadth features` · `2.0-P4 liquidity` ·
`2.0-P6 cross-sectional ranking` · `2.0-P9 statistical validation` — configs to be written under
`experiments/2.0_phase1/configs/` before any run.
