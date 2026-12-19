# Intraday Event Research (Cycle 26, Phase 2)

5m bars: 75 symbols, 21 sessions, 2026-11-19 03:45:00+00:00 .. 2026-12-18 10:00:00+00:00. Market confirmation (NIFTY 5m): available.
Execution: signal on bar t -> entry at bar t+1 OPEN; stop assumed hit before target within a bar; forced flat at 15:15 IST; verified intraday statutory charges + 5 bps slippage + 2 bps half-spread. Bar-level evidence only - not tick-level execution quality.

| Hypothesis | Trades | Win rate | PF | Mean net | Median | 95% CI | Max DD | Sharpe/date |
|---|---|---|---|---|---|---|---|---|
| H1_orb_baseline | 682 | 0.2918 | 0.421 | -22.1 bps | -46.66 | [-28.1, -17.2] | -150.67% | -40.302 |
| H2_vwap_continuation | 1324 | 0.2855 | 0.4 | -22.7 bps | -46.22 | [-29.1, -16.6] | -301.9% | -29.272 |
| H3_volume_confirmed_breakout | 546 | 0.3077 | 0.467 | -18.73 bps | -44.25 | [-26.1, -12.0] | -102.24% | -19.636 |
| H4_volatility_expansion | 735 | 0.283 | 0.409 | -23.41 bps | -48.02 | [-29.8, -17.9] | -172.12% | -32.275 |
| H5_failed_breakout_reversal | 820 | 0.2988 | 0.446 | -21.3 bps | -48.33 | [-29.6, -10.9] | -175.03% | -14.571 |
| H6_time_of_day | 277 | 0.3141 | 0.499 | -21.0 bps | -53.15 | [-29.9, -12.9] | -58.17% | -20.435 |
| H7_market_confirmation | 614 | 0.3208 | 0.47 | -18.94 bps | -45.1 | [-24.5, -14.1] | -116.28% | -25.525 |

## Regime dependence (production regime_rule at trade date)

| Hypothesis | Regime | Trades | Mean net | PF |
|---|---|---|---|---|
| H1_orb_baseline | BULL_TREND | 509 | -22.33 bps | 0.421 |
| H1_orb_baseline | HIGH_VOLATILITY | 126 | -28.37 bps | 0.307 |
| H2_vwap_continuation | BULL_TREND | 954 | -20.44 bps | 0.446 |
| H2_vwap_continuation | HIGH_VOLATILITY | 299 | -32.49 bps | 0.234 |
| H3_volume_confirmed_breakout | BULL_TREND | 401 | -18.99 bps | 0.465 |
| H3_volume_confirmed_breakout | HIGH_VOLATILITY | 107 | -27.25 bps | 0.302 |
| H4_volatility_expansion | BULL_TREND | 549 | -23.1 bps | 0.416 |
| H4_volatility_expansion | HIGH_VOLATILITY | 136 | -30.99 bps | 0.285 |
| H5_failed_breakout_reversal | BULL_TREND | 614 | -20.06 bps | 0.472 |
| H5_failed_breakout_reversal | HIGH_VOLATILITY | 165 | -21.12 bps | 0.446 |
| H6_time_of_day | BULL_TREND | 206 | -22.04 bps | 0.482 |
| H6_time_of_day | HIGH_VOLATILITY | 46 | -30.02 bps | 0.388 |
| H7_market_confirmation | BULL_TREND | 449 | -20.51 bps | 0.445 |
| H7_market_confirmation | HIGH_VOLATILITY | 118 | -20.61 bps | 0.419 |

## Limitations

- One month of 5m bars (Yahoo's intraday window); no 15m history was available.
- Slippage/spread is a fixed assumption, not estimated from these bars.
- Long-only except H5; no shorting infrastructure exists for Indian delivery.
- Regime labels come from the production rule (attribution only, not a filter).

## Run status: exploratory vs confirmation

An **exploratory** run preceded the pre-registration file (H7 was defined on
NIFTY VWAP; the index has no reliable volume, so H7 had zero entries). It is
preserved separately: `experiments/cycle_26/results/p2_intraday_events_exploratory.json`
and `INTRADAY_EVENT_RESEARCH_exploratory.md`. The table above is the
**confirmation** run under `experiments/cycle_26/configs/p2_intraday_events.yaml`
(H7 = NIFTY close > session EMA-20). The two are never merged.

## Entry-edge diagnostic (net bps at 1/3/6/12/24 bars after entry)

Statutory intraday costs for one round trip are included; the assumed slippage
is NOT (so add ~14 bps for full friction). This isolates the entry signal from
the stop/target/forced-exit rules.

| Hypothesis | 1 | 3 | 6 | 12 | 24 |
|---|---|---|---|---|---|
| H1 ORB baseline | −9.9 | −9.2 | −8.3 | −5.9 | −9.4 |
| H2 VWAP continuation | −11.1 | −10.6 | −7.6 | −8.2 | −8.2 |
| H3 volume-confirmed | −8.6 | −7.2 | −5.9 | −3.3 | −2.0 |
| H4 volatility expansion | −11.0 | −10.4 | −9.4 | −7.4 | −12.3 |
| H5 failed-breakout reversal | −9.3 | −8.5 | −10.8 | −11.2 | −9.5 |
| H6 time-of-day | −8.2 | −6.8 | −3.0 | −1.1 | −6.4 |
| H7 market confirmation | −9.3 | −9.2 | −7.2 | −3.3 | −6.4 |

Every hypothesis is negative at every horizon: the entries carry no gross edge
that the exit rules could harvest - the friction alone exceeds any drift.

## Verdict (pre-registered rule)

**All 7 hypotheses KILL**: mean net bps < 0 and the 95% CI upper bound < 0 for
every one of them. No regime rescues them (BULL_TREND −20 to −23 bps;
HIGH_VOLATILITY −20 to −32 bps). The H1 result is consistent with the recorded
engine baseline (`intraday_event_20261214T115239`: 5 symbols, 34 trades, 17.3
bps median explicit cost under the pre-2.0 schedule): the rule family is
cost-dominated on this data. This is bar-level evidence, not tick-level
execution quality.
