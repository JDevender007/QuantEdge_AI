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
| H7_market_confirmation | 0 | None | None | None bps | None | None | None% | None |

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

## Limitations

- One month of 5m bars (Yahoo's intraday window); no 15m history was available.
- Slippage/spread is a fixed assumption, not estimated from these bars.
- Long-only except H5; no shorting infrastructure exists for Indian delivery.
- Regime labels come from the production rule (attribution only, not a filter).
