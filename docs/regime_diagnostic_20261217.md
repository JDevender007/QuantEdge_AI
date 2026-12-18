# Regime trade-attribution diagnostic (cycle 30 follow-up)

Date: 2026-12-17 · Status: **read-only study — no strategy, config or risk
setting was changed.** Reproduce with `py -3.12 scripts/regime_trade_attribution.py`.

## 1. Question and method

Cycle 30 showed no family passes promotion gates on the deep 2010 panel
(positional t=0.80, swing collapsed, both losing in 2026). This study asks
*where* the money is lost, by attributing every deep-panel backtest trade to
the market regime of its entry session.

- Panels: `positional_event_20261217T163105.json` (229 trades),
  `swing_event_20261217T163245.json` (532 trades), 2010-01-04 → 2026-12-17.
- Regimes: `data/regimes/benchmark_regimes_v1.parquet` (4,165 sessions) under
  **both** detectors — `regime_rule` (5 labels; the one the live shadow
  barrier checks) and `regime_hmm` (3 labels).
- Matching: entry normalized to the session date, both keys tz-aware UTC,
  `merge_asof` backward (exact same-session regime).
- **Caveats:** labels are fit on the whole sample (rule thresholds from the
  train split; HMM via full-sequence Viterbi) → this is attribution, not a
  tradable gate. Cells are often n < 10. Five regimes were sliced
  post-hoc, so nominal significance deserves a multiple-comparison discount.

## 2. Positional: the bleed is SIDEWAYS

By `regime_rule` (n=229):

| Regime at entry | n | win | total INR | PF |
|---|---|---|---|---|
| BEAR_TREND | 31 | 0.484 | +1,999 | 1.627 |
| BULL_TREND | 33 | 0.576 | +1,538 | 1.599 |
| LOW_VOLATILITY | 72 | 0.569 | +2,711 | 1.411 |
| HIGH_VOLATILITY | 47 | 0.362 | −115 | 0.980 |
| **SIDEWAYS** | **46** | **0.326** | **−3,522** | **0.459** |

- SIDEWAYS vs rest: win rate z = **−2.15**, expectancy t = **−2.74**
  (nominally significant; discount for 5-way slicing → suggestive, not
  conclusive). Ex-SIDEWAYS the family is n=183, +6,132, PF 1.341.
- By `regime_hmm` (3 states) the separation is weaker: HIGH_VOLATILITY n=89,
  −504, PF 0.953; BULL +1,780; LOW +1,334.
- **2013–15 hole:** under the rule detector 2013 concentrates in
  HIGH_VOLATILITY (−952) + BULL (−681) and 2015 is broad-based (all five
  labels negative); under HMM the turbulent-era losses sit mainly in
  HIGH_VOLATILITY (2013 −1,074 n=16, 2015 −1,024 n=10). Turbulent/choppy
  entries, not one clean regime, produced those years.
- **2026:** −1,123 by entry year (−1,582 by exit year) — SIDEWAYS −1,105
  (n=4) and HIGH_VOLATILITY −711 (n=4) against BEAR_TREND +667.
- Fold composition does **not** show a deterministic relation (fold 3, the
  best fold +2,289, has the *highest* HIGH_VOLATILITY share at 41%), so a
  naive regime filter would not have cleanly separated the folds.

## 3. Swing: all profits live in HIGH_VOLATILITY

By `regime_rule` (n=532):

| Regime at entry | n | win | total INR | PF |
|---|---|---|---|---|
| **HIGH_VOLATILITY** | **99** | **0.515** | **+21,092** | **1.389** |
| BULL_TREND | 82 | 0.512 | +7,071 | 1.149 |
| LOW_VOLATILITY | 184 | 0.457 | +4,960 | 1.041 |
| SIDEWAYS | 103 | 0.379 | −16,865 | 0.778 |
| BEAR_TREND | 64 | 0.422 | −14,087 | 0.702 |

- The family's entire net (+2,171) = HIGH_VOLATILITY +21,092 vs **rest
  −18,921 (PF 0.935)**. But HIGH_VOLATILITY vs rest is **not significant**
  (z = +1.29, t = +1.56), and the HMM view is much weaker (HV +6,882).
- Consistent in direction with the cycle-27 shadow-barrier premise (HV pooled
  PF 1.35), but swing still dies at 2× recorded costs (PF 0.875), so this
  changes nothing: shadow stays shadow.
- 2026 (entry year, −13,287): every populated regime is negative
  (BEAR −3,654, LOW −6,404, SIDEWAYS −2,134, HV −1,095).

## 4. Operational correction: the shadow barrier is NOT currently armed

The last-10-session check shows the two detectors **disagreeing**:

| Date | regime_rule (live gate) | regime_hmm |
|---|---|---|
| 2026-12-04 | HIGH_VOLATILITY | HIGH_VOLATILITY |
| 2026-12-07 → 12-17 (9 sessions) | **BULL_TREND** | HIGH_VOLATILITY |

- The paper clock's shadow gate checks `regime_rule == HIGH_VOLATILITY`
  (`paper_clock.py`), so **it is not armed today** — the cycle-30 note that
  "the barrier's regime is finally active" came from HMM probabilities and is
  wrong for the gate that actually runs. Last 60 sessions by rule: BULL 26,
  BEAR 15, LOW 10, **HV 5**, SIDEWAYS 4.
- The lookup mechanism itself is sound: regime and feature timestamps are
  identical (03:45 UTC daily bar stamp); 30/30 recent feature timestamps are
  present in the clock's regime map.
- 2026 by rule is **chop-heavy — SIDEWAYS 73 sessions is the most common
  label** (LOW 66, HV 39, BULL 31, BEAR 27): exactly the regime where
  positional bleeds (§2) and swing bleeds (§3).

## 5. Hypotheses recorded — explicitly NOT implemented

- **H1 (positional, avoid SIDEWAYS entries):** tempting (ex-SIDEWAYS PF 1.341
  vs 0.459) but not promoted: 5-way post-hoc slicing, in-sample labels, n
  drops 229 → 183, and the family already fails |t| ≥ 2 and PF > 1.2. Kill
  criteria before it can become a rule change: re-derived thresholds fixed on
  the validation folds only, walk-forward with validation-only promotion,
  |t| ≥ 2 and PF @2× costs > 1.0 on the full panel.
  **Tested in cycle 32 (2026-12-18) with point-in-time expanding thresholds
  → KILL:** t 1.257 < 2, PF 1.194 < 1.2, PF@2× 1.086 > 1.0 (directionally
  better on every metric, but two of three gates fail). Details:
  `docs/improvement_cycle_32.md`.
- **H2 (swing, HV concentration):** directionally supports the shadow
  barrier; not significant (t = 1.56) and irrelevant to promotion while
  swing fails the friction gate. No change to the shadow design.

## 6. Files

- `scripts/regime_trade_attribution.py` — reproducible attribution script
- Source reports: `reports/backtests/{positional_event_20261217T163105,swing_event_20261217T163245}.json`
- Regime inputs (git-ignored): `data/regimes/benchmark_regimes_v1.{parquet,meta.json}`

Corrigendum: `docs/improvement_cycle_30.md` §1 regime sentence superseded by §4 here.
