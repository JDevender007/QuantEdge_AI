# Improvement Cycle 20 (2026-12-13): futures-execution scoping probe for the barrier signal

## Question

Cycle 15 left the barrier signal cost-bound in cash delivery
(gross +24 bps/trade vs ~50 bps round-trip costs). Futures execution
has materially lower statutory costs (STT 0.02% sell-side only,
brokerage capped ₹20/order): at ₹2L notional, all-in futures costs
are roughly 6–10 bps/side, i.e. 12–20 bps round trip — potentially
below the gross expectancy. Is this executable with available data?

## Probe (Yahoo chart endpoint, 1y daily)

| Ticker | Result |
|---|---|
| ^NSEI (index control) | 247 rows ✓ (already the benchmark) |
| ES=F (CME S&P futures control) | 250 rows ✓ |
| NSEI=F, NIF=F, CN_NIFTY=F | HTTP 404 — no data |
| CN=F | HTTP 404 |
| RELIANCE=F (single-stock futures) | HTTP 404 — no data |

The current provider exposes US futures but **no Indian futures**
(index or single-stock). Validating a futures variant would require a
licensed/vendor futures feed with continuous-contract construction
(roll adjustment across monthly expiries — the barrier's ≤20-bar
holds also interact with the monthly contract cycle), plus lot-size
and margin handling that the equity-delivery risk engine does not
model. An index-futures variant would additionally need retraining on
index features; single-stock signals do not transfer automatically.

## Decision

Deferred, now on concrete evidence rather than speculation: the
futures path is data-blocked in this stack. The barrier signal remains
a documented gross edge (~24 bps/trade, PF ~1.14 gross) that is
unmonetizable in cash delivery (net PF 0.87), and no futures claim is
made. Revisit only with a licensed futures data source and a
futures-specific risk/cost model.
