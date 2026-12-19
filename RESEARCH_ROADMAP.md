# RESEARCH_ROADMAP — QuantEdge AI 2.0, Phase 1

Date: 2026-12-18 · Ordered per the prompt's §17 priority (one phase at a time; approval gates
between phases). Ground rules inherited: costs in every backtest, validation-only promotion,
pre-registration before each experiment, no parameter shopping, artifacts frozen under
`experiments/2.0_phase1/`.

**Standing constraint from Phase 1:** no strategy family passes promotion gates today
(cycles 28–34). The roadmap's job is to find a *larger* edge or a *cheaper* way to trade the
existing one — not to re-tune what already failed.

## Phase status map

| Prompt phase | State at 2.0 start | Gap / next action |
|---|---|---|
| **P1 Baseline forensic audit** | ✅ **done this phase** | `BASELINE_AUDIT.md`, `ROOT_CAUSE_ANALYSIS.md`, this roadmap, `EXPERIMENT_REGISTER.md` |
| **P2 Transaction cost attribution** | ✅ **done this phase** (report: `experiments/2.0_phase1/reports/cost_attribution.md`; correction proposed, awaiting approval) | Verified rates against the live broker page; full per-component attribution at ₹20k/50k/100k/500k; breakeven edge; sensitivity grid; realized costs parsed from recorded backtests. Configured model overstates delivery all-in friction by 5.1 bps @ ₹100k. |
| **P3 Market regime & breadth features** | ✅ **done this phase** (ablation + WF confirmation: KILL, no adoption) | Market features built causally (`research/market_features.py`) and wired into the loader/runner with provenance. LR `regime` passed val but failed test (veto); the LGBM `all` candidate passed the single split but was KILLED in walk-forward (pooled bacc 0.3601 vs 0.3610; both arms OOS-negative). Regime-aware *selection* stays deferred until RC3 dispersion evidence. |
| **P4 Liquidity-aware prediction & execution** | ✅ **done this phase** (features KILL, sizing cap added, capacity not binding at paper scale) | Amihud/turnover/VWAP-deviation features are causal but added no predictive value (LR and LGBM both KILL); optional liquidity cap added to position sizing with tests; ₹500k–₹1M tickets are 0.003–0.005 bars of median NIFTY-50 volume at 5% participation, so liquidity is not the constraint at this capital. Delivery-volume item unavailable from the free feed. |
| **P5 Meta-labeling & uncertainty** | Inconclusive documented (cycle 25 E6 margin≥0.25 val PF 0.684; rejection doesn't generalize) | One careful re-test *only* if a primary signal with gross PF > 1.1 exists to meta-label — currently it does not; hold |
| **P6 Cross-sectional stock ranking** | ✅ **done this phase** (LGBM CONFIRMED statistically then FRAGILE under P9; economics KILL) | Pre-registered top-vs-bottom tercile classifier. LGBM rank IC 0.035 val / 0.029 test (t > 5; non-overlap t 2.2–2.4), top-quintile excess 15.5 / 12.5 bps per 5-day hold. P9: DSR 0.90/0.87 < 0.95, val PBO 0.58 → FRAGILE. P6b economics: 9 configs (H 5/10/20 × K 5/10/20) all fail; H=5 net −28 to −31 bps. Statistically real, economically below costs. |
| **P7 News & event-driven features** | ✅ corpus unblocked; incremental-value KILL across 3 variants | NSE historical backfill (2019–2026) + symbol-attribution fix → 66,715 articles across all 50 symbols (was 106). Sentiment features rebuilt (41.6% of bars have 7d news). LR protocol: lexicon LOWERS val bacc (0.3708 vs 0.3750) and PF (1.063 vs 1.137); FinBERT also negative (0.3703, PF 1.006); event-window (earnings/guidance) bacc +0.0005 but PF 1.095 vs 1.137 → KILL. No sentiment variant adds value in this protocol. |
| **P8 Ensemble & portfolio improvements** | ✅ revisited with the P6 ranking signal: KILL | 2 pre-registered variants: ensemble of LR/LGBM percentile ranks (val net −29.1 bps, t −2.81) and inverse-vol top-10 (−36.1 bps, t −3.81) vs the −30.9 bps reference. No construction clears the 37.8 bps cost. |
| **P9 Statistical validation** | ✅ **done this phase** (P6 signal downgraded to FRAGILE; positional trades show no evidence) | Block-bootstrap CIs, Deflated Sharpe (30-trial ledger) and PBO/CSCV implemented and tested. LGBM P6: CIs exclude zero (val IC [0.014, 0.057]) but DSR 0.903/0.867 < 0.95 and val PBO 0.583. Positional 233 trades: mean PnL CI [−21, 59] includes 0, PF CI [0.83, 1.66] includes 1. |
| **P10 Paper-trading comparison** | ✅ deviation report built this phase; session continues (5 sessions) | Paper equity ₹99,967.72 (−0.032%) vs NIFTY −1.05% over the window (paper only ~33% invested). Deviations tracked: cost-schedule lag (D1), noisy fill proxy (D2), exposure 33% vs backtest ~7% (D3), 5 sessions = no inference (D4). Continue 8–12 weeks. |

## Infrastructure backlog (prerequisite for trustworthy P2–P9)

- **S1 (from F1–F5):** ✅ done in Phase 2. True `features_version` recorded from the loader;
  `--features-version/--labels-version` on train/evaluate; real-data integration test added;
  input sha256 manifest recorded in every run's meta; `models evaluate` reproduces from the
  recorded run and reports drift.
- **S2:** version or copy dataset inputs per run (or record content hashes) so frozen baselines
  stay re-executable (F2/F5). Partially addressed: hashes are now recorded for new runs, but the
  frozen baseline's inputs were already overwritten and cannot be recovered.
- **S3 (from F3):** ✅ done in Phase 2 (`tests/integration/test_real_data_pipeline.py`, skips
  when local research data is absent).
- **R1 (repo integrity, found in Phase 2):** `.gitignore` `models/` had excluded
  `src/quantedge/models/` from every commit since inception. Fixed (`/models/` root-anchored),
  17 files committed, 40 pre-existing lint errors fixed. Lesson: verify `git ls-files` coverage
  of `src/` after any `.gitignore` change.

## Decision rules for starting each phase

1. Phases run **sequentially**; each ends with a report (§19 format) and user approval.
2. P2 and S1 are the recommended immediate next step: cost attribution is high-priority per the
   prompt, and S1 must land before any experiment whose reproduction depends on dataset state.
3. Every new experiment gets a pre-registered config under
   `experiments/2.0_phase1/configs/` (hypothesis, gates, seeds, cost config) *before* running;
   results (pass/fail/inconclusive) go to the register — failed experiments are never removed.
4. Live trading stays disabled; paper is the only forward evidence channel.

## Acceptance gates (unchanged, from prompt §18)

Net-positive across multiple walk-forward periods · survives realistic Indian costs · not
concentrated in one stock/period · drawdown within documented limits · beats or defends vs
benchmark · uncertainty reported · reproducible from saved artifacts · no leakage · survives cost
sensitivity · passes independent code & risk review. **Research gates, never promises.**
