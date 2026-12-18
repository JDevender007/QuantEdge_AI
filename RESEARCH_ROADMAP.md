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
| **P2 Transaction cost attribution** | Partial (RC1 arithmetic; cycle-13 tariff; 0 vs 25 bps sensitivities exist) | Build the full per-component cost attribution report (brokerage/STT/exchange/GST/SEBI/stamp/DP/spread/impact by strategy & turnover), verify rates against current official sources, run the multi-cost sensitivity grid incl. ₹20k/50k/100k/500k capital tiers |
| **P3 Market regime & breadth features** | Partial (causal rule/HMM/KMeans labels; breadth computed in cycle 25 E2; regime attribution diagnostic) | Promote breadth/advance-decline/VIX from *filters* to *model features*; feature ablation §5 of prompt; test regime-aware strategy selection only where RC3 shows dispersion (pre-registered) |
| **P4 Liquidity-aware prediction & execution** | Partial (turnover top-half filter E3 val PF 0.807 — no gain; participation cost in model) | Amihud/turnover/delivery-volume features (bars carry turnover/vwap), liquidity-aware entry sizing, impact scaling at ₹500k |
| **P5 Meta-labeling & uncertainty** | Inconclusive documented (cycle 25 E6 margin≥0.25 val PF 0.684; rejection doesn't generalize) | One careful re-test *only* if a primary signal with gross PF > 1.1 exists to meta-label — currently it does not; hold |
| **P6 Cross-sectional stock ranking** | Not run | Rank-based (top-quantile vs PIT EW) daily/weekly cross-sectional model — directly attacks RC4 by construction (long-short or ranking vs equal-weight, not vs cash) |
| **P7 News & event-driven features** | Blocked: 106 scored articles only (cycle 25 E5); announcement dates ✓ (4,577 PIT rows) | News corpus is the binding limit — either scale free collection (NSE/RSS already in `news collect`) to a usable archive or scope event features to announcements already on hand (PEAD killed in cycle 34; next: guidance/other event types) |
| **P8 Ensemble & portfolio improvements** | Exhausted honestly (5 candidates, all rejected; portfolio: equal/vol-weight/risk-parity research exists) | Only revisit with a new primary signal (see P5/P6) |
| **P9 Statistical validation** | Partial (walk-forward + purge/embargo + gates + t-stats ✓; missing: block bootstrap CIs, deflated Sharpe, PBO, multiple-testing ledger) | Implement the missing statistics *before* the next promotion attempt, so a borderline PF (e.g. 1.1–1.3) can be judged honestly |
| **P10 Paper-trading comparison** | Running: session since 2026-12-14, ₹99,967.72, 7 positions; weekly review automation (Sat 10:00 IST); hourly clock healthy | Continue 8–12 weeks; build the backtest-vs-paper deviation report the prompt requires (deviations investigated, never waved through) |

## Infrastructure backlog (prerequisite for trustworthy P2–P9)

- **S1 (from F1–F5):** record true `features_version` from the loader; add `--features-version`
  to `train/evaluate`; add a real-data integration test (train smoke on actual parquets) so window
  mismatches fail CI; snapshot input hashes into each run's `experiments/` dir.
- **S2:** version or copy dataset inputs per run (or record content hashes) so frozen baselines
  stay re-executable (F2/F5).
- **S3 (from F3):** keep synthetic unit tests, add one cheap end-to-end data-path test per release.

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
