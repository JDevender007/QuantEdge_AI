# ROOT_CAUSE_ANALYSIS — QuantEdge AI 2.0, Phase 1

Date: 2026-12-18 · Companion to `BASELINE_AUDIT.md`.
This document answers the prompt's Phase-1 investigation questions with measured evidence.
RC1–RC5 refine the analysis already started in `docs/improvement_cycle_25.md` (credited where
used); RC6 is new from this audit. Every number below is traceable to a saved artifact path.

## RC1 — Edge-per-trade < cost-per-trade (primary cause of gross→net decay)

The prompt asks: *why does gross PF 1.14 become net PF 0.87?* The arithmetic is exact:

- Triple-barrier economics: TP +5% / SL −3% ⇒ gross breakeven precision
  p\* = 3/(5+3) = **37.5%**; with 50 bps round-trip delivery costs
  (25 bps/side ≈ brokerage 5 + STT 10 + stamp/exchange 1.5 + slippage/spread 7, cycle 13 tariff)
  the net breakeven precision rises to **~50%**.
- Observed signal precision ≈ **40%** ⇒ **gross +24/+25 bps per trade, net −26/−25 bps**
  (`reports/research/barrier_event_0bps.json` vs `_25bps.json`). Costs are ~2× the gross edge.
- Same structure everywhere: swing expectancy −0.17%/trade net at ₹100k; PEAD pays ₹1,043 costs
  on ₹100k/79 trades and dies (PF@2× 0.469); positional survives recorded costs (PF 1.106) but
  PF@2× = 1.007 — a rounding error from negative. **No family has an edge large enough that
  doubling costs flips it positive.**

Sensitivity (cycle 13): at 0 bps momentum CAGR 11.84% vs bench 13.47% — even gross, selection
loses to beta; costs explain only ~1.6%/yr of the gap. The problem is not only costs — see RC4.

## RC2 — Probability miscalibration

- Prompt question: *are model probabilities calibrated?* Measured: raw ECE (prob. of TP) 0.142 val /
  0.070 test; sigmoid/isotonic calibration cut ECE to **0.032/0.061** but event PF stayed < 1
  (test sigmoid PF 0.659, 63 trades) — `experiments/cycle26/calibration.json`.
- Confidence thresholds *degraded* outcomes at every level (cycle 16): high-probability predictions
  concentrate in regimes/stocks with worse barrier payoffs. Ranking quality (balanced accuracy)
  does not imply sized-position-grade probabilities.

## RC3 — Regime dependence is real but not yet harvestable

- Barrier trades pooled by causal regime (`experiments/cycle25/baseline.json`):
  HIGH_VOLATILITY PF **1.349** (+1.02% net), BEAR_TREND 0.981, LOW_VOLATILITY 0.743,
  BULL_TREND 0.715. Signal quality is strongly regime-uniform-invalid.
- Attempted harvests all failed honestly: E1 exclude-HIGH_VOL → val PF 0.777 (worse);
  cycle 32 H1 SIDEWAYS-entry block under causal expanding-window labels → **KILL**
  (t 1.257, PF 1.194, PF@2× 1.086 — pre-registered gates); cycle 31 shadow gate reads
  `regime_rule` only for exposure context, not entry selection.
- Conclusion: regime *attribution* works; regime *selection* has not produced a promotable delta.

## RC4 — Beta masquerading as skill

- Test windows are bull windows: majority always-long +5.86%/test (cycle 25), PIT equal-weight
  benchmark +210.2% total / 13.40% CAGR / Sharpe 0.80 (`docs/improvement_cycle_13.md`).
- Test positives (equal-weight ensemble +0.077%, LGBM daily-sim +5.7%) were validation-negative —
  validation-gated rejection of all of them was correct process.
- Momentum premium in the PIT large-cap universe: excess −0.22%/mo, t = −0.74 (not distinguishable
  from zero); value excess t = 0.08; low-vol ties Sharpe with no excess. **Diversified large-cap
  beta was the return; every selection signal subtracted value after costs.**

## RC5 — Label/economics mismatch

- Prompt question: *are entry/exit rules inefficient?* Exit-reason evidence: barrier validation
  exits 299 STOP_LOSS / 243 TAKE_PROFIT / 19 TIMEOUT; PEAD deep run **0/79 targets hit**,
  66/79 TIMEOUT — the hypothesized drift never arrives inside the holding window (7 bars).
- Barrier BA 0.40 partly reflects volatility-regime predictability (TP/SL race correlates with vol
  state), not directional edge; precision gains don't convert linearly to expectancy because
  payoff asymmetry + timeouts dominate. Label horizons 1/3/5/10/20 all val PF < 1.0 (cycle 12).

## RC6 — Research-input decay (new from this audit)

Even a perfect analysis cannot be re-checked if inputs mutate. Measured (see `BASELINE_AUDIT.md`
F1–F5): feature-version metadata hardcoded; v1/v4 default drift breaks re-evaluation; v1 feature
window (5y) vs label window (16y) mismatch empties train/val; original baseline inputs overwritten;
no real-data integration test. **Root cause: the dataset layer treats rebuildable parquets as
stateless, while experiments treat them as immutable inputs.** Remediation is roadmap item S1
(`RESEARCH_ROADMAP.md`).

## Prompt investigation checklist — measured answers

| Question | Evidence-based answer |
|---|---|
| Why gross disappears after costs | RC1: edge ~24 bps/trade vs ~50 bps RT costs; breakeven precision 37.5%→50% |
| Are probabilities calibrated | RC2: not raw (ECE 0.14); calibration fixes ECE but not profitability |
| Does class imbalance affect balanced accuracy | Yes as a *fit* issue: train 307 down / 51 flat / 182 up; models collapse to near-majority (flat-class recall 0 everywhere). Balanced accuracy correctly exposes this — all models ≈ 0.33 baseline. Imbalance is not the binding constraint; signal is |
| Does prediction drift over time | No material drift: test-half bacc 0.339 vs 0.339 (`ensemble_20261213T095528` meta) — *stably* at chance. GRU flipped sign 1y→5y test window (deep runs) — deep models regime-fragile |
| Does signal quality differ by regime | Yes, strongly (RC3): PF 1.35 (HIGH_VOL) vs 0.71 (BULL) — but no validated way to trade the difference yet |
| Do specific stocks/sector cause losses | Per-symbol dispersion real: best HINDALCO PF 1.74 vs worst JIOFIN 0.39 (min-15-trade, cycle25 baseline). No sector metadata in-repo (sector-RS blocked, cycle 25); dispersion is not stable enough to select on |
| Is turnover too high | Yes where it matters: WF daily-sim constant flipping decays BA 0.367 → PF 0.843; momentum factor 48.5%/mo turnover vs benchmark 2.0%. Rule strategies hold longer (swing 532 trades/7y) but still fail friction gate |
| Are entry/exit rules inefficient | RC5: 0/79 PEAD targets, 66 timeouts; barrier stop-heavy exits. Exits are not the lever — expectancy at entry is |
| Is the benchmark correct | PIT equal-weight of members with identical cost treatment (cycle 13) + ^NSEI buy-hold; always-long baseline included. Benchmarks unbeaten across 34 cycles — a deliberate, conservative choice |
| Universe & corporate actions | Survivorship controls: 108-interval PIT membership (`universe_history.csv`, 98 symbols), per-signal PIT filtering in backtests (70 PEAD signals dropped as designed); split-adjusted indicators with raw passthrough execution prices (cycles 4/5, regression-tested); `adj_close` present in bar schema. Residual: current-list backfill before universe_history existed (documented) |

## Verdict

**There is no validated edge in this system yet**, and the reason is not measurement error — it is
that every tested signal's per-trade expectancy is smaller than realistic Indian delivery costs,
on top of a bull-window benchmark that is hard to beat with selection at all. The honest paths
forward are enumerated in `RESEARCH_ROADMAP.md`: shrink costs/turnover, find *larger* per-trade
edges (events, intraday with proper data), or improve signal quality where RC3 shows dispersion —
each under the existing walk-forward + cost + validation gates.
