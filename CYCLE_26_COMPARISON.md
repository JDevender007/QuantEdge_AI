# Cycle 26 Comparison - Meta-Labeling vs Intraday Events vs Long-Horizon Portfolios

Cycle 26 tested three remaining research directions sequentially (Phases 1-3), each
pre-registered and recorded in `CYCLE_26_EXPERIMENT_REGISTER.md`. This document ranks
them on the Phase 5 criteria. **No direction produced a statistically established,
net-of-cost advantage.**

## Headline results

| Direction | Best measured result | Statistical status | Verdict |
|---|---|---|---|
| P5 meta-labeling | LR: val +138 bps/trade (CI 22..257) but test −22 bps (CI −42..−1.5); LGBM/CatBoost test CIs include 0 on 23-77 trades | not corroborated | STOP |
| P2 intraday events | All 7 hypotheses net −18.7..−23.4 bps/trade, CIs entirely below 0; entry-edge diagnostic negative at every horizon | reliably NEGATIVE | STOP |
| P3 long-horizon factors | Combined 6m inverse-vol: +1.77%/6mo excess, t 2.006 (Bonferroni t* 2.87), one negative period; momentum 3m: +1.20%, t 1.96, 3/3 periods positive | borderline, not significant after adjustment | KILL (needs a new pre-registered confirmation if pursued) |

## Ranking on the seven criteria

1. **Economic significance** - P3: +1.2-1.8% per quarter/half-year excess on NIFTY-50
   names, plausible magnitude for factor investing. P5: large val means but they do not
   survive test. P2: none (all negative).
2. **Statistical reliability** - P2 is the most reliable (reliably negative); P3 is
   borderline (t ~2 before multiple testing); P5 is the weakest (fat-tailed labels, tiny
   retained sets, val/test divergence).
3. **Walk-forward stability** - P3: momentum positive in 3/3 independent periods
   (combined 6m: 2/3, with a negative middle period). P5: val-to-test unstable.
   P2: consistently negative.
4. **Transaction-cost sensitivity** - P2 is cost-dominated (friction exceeds any drift);
   P5 and P3 each pay ~38 bps per round trip, P3 the least often (quarterly/annual).
5. **Drawdown** - P2: drawdowns of 100-300% of per-trade sum (pathological);
   P5: modest; P3: portfolio-level, not compounded here (per-cohort means).
6. **Capital requirements** - All fit Rs 100k; P3 needs only 10 positions and infrequent
   rebalancing (lowest operational load).
7. **Operational feasibility** - P3 simplest (monthly/quarterly rebalance, no intraday
   infrastructure); P5 needs the primary+secondary model stack; P2 needs intraday fills.

## Overall ranking

1. **P3 long-horizon factor portfolios** - the only direction with a positive,
   economically plausible, period-consistent pattern; still not significant after
   multiple testing. Any follow-up must be a new pre-registered confirmation
   (e.g. momentum-led, 3-6 month holds), not a promotion.
2. **P5 meta-labeling** - no repeatable improvement; stop.
3. **P2 intraday events** - reliably negative after costs; stop.

## Honest bottom line

Cycle 26 found no repeatable trading advantage. The infrastructure (purged
cross-fitting, next-bar execution, factor tooling, robustness statistics) is reusable,
and every failed experiment is preserved with its reason for rejection. The paper-trading
session continues independently; nothing here changes strategy selection, risk controls
or live-trading permissions.

## Follow-up (2026-12-19): momentum validation battery

A pre-registered battery (`experiments/cycle_26/configs/p3_validation.yaml`) on the two
borderline leads changed one row of the picture: **momentum 12-1, 3-month hold, EW top-10**
has a bootstrap CI excluding zero, **DSR 0.957** at n_trials = 16, PBO 0.271 and 7/7
specification variants positive - the first configuration in this campaign to survive a
full deflation battery. The combined 6-month lead failed (DSR 0.870). Survivorship bias
and a barely-over-threshold DSR keep this at "invite deeper validation", not a profitable
strategy: the next step would be a broader-universe, portfolio-level walk-forward.

**Portfolio walk-forward (same day): KILL.** Compounded overlapping books (3 and 6 tranches)
over 176 months returned CAGR 8.9-9.1% with Sharpe 0.59-0.60 vs NIFTY 50's 11.4% / 0.76;
max drawdowns −31%; DSR 0.61; monthly excess CI includes zero and all three period thirds are
negative. The cohort-level result did not survive compounding, per-name DP costs and
volatility drag. Momentum is closed at the portfolio level.

