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

PENDING (execution control: not started until Phase 1 is reported and approved).

## Phase 3 - long-horizon portfolio construction

PENDING (execution control: not started until Phase 2 is reported and approved).
