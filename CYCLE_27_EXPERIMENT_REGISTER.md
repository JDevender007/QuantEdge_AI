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

## Phase 2+ - PENDING

Volatility forecasting, portfolio risk intelligence, derivatives data audit, regime-aware
allocation and final validation are not started (execution control: one phase at a time).
