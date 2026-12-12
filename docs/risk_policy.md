# Risk Policy (Phase 10)

Source of truth: `config/risk.yaml` (validated fail-closed since Phase 1)
plus `RiskEngineConfig` defaults in `quantedge.risk.engine`.
These are conservative **research** limits, not safety guarantees.

## Limits (initial research configuration)

| Limit | Value | ₹ on ₹20,000 |
|---|---|---|
| Risk per trade | 0.25% (max 0.50%) | ₹50 (max ₹100) |
| Daily loss limit | 1% | ₹200 |
| Weekly loss limit | 2% | ₹400 |
| Max drawdown shutdown | 5% | ₹1,000 |
| Max open positions | 2 | — |
| Gross exposure cap | 100% of equity | — |
| Sector exposure cap | 70% of equity | — |
| Max stop distance | 10% of entry | — |
| Leverage / derivatives / live | **disabled** (config-rejected) | — |
| Scalping | **hard-disabled in code** | — |

## Position sizing

`qty = floor(min(risk_budget / |entry−stop|, cash / (entry+cost/share),
notional_cap / entry))`, lot-rounded. The limiting factor is recorded
in every audit event. Reality check: at ₹20,000 with median RELIANCE
2×ATR risk ≈ ₹55/share, the risk budget buys **0 shares** for most swing
signals — the ₹20k scenario produced only 7 trades in a year. Capital
feasibility is a first-order constraint, stated plainly rather than
sized around silently.

## Pre-trade checks (all must pass; reasons are audited)

Kill switch inactive · environment not live · strategy enabled ·
model approved · broker connected · data valid & fresh · market open ·
instrument permitted/restricted/derivatives · confidence ≥ minimum ·
price-band ≤ 10% vs prev close · stop geometry/distance · no duplicate
position or pending order · ≤2 open positions · daily/weekly/drawdown
limits · size > 0 · gross/sector exposure caps.

## Kill switch

Trips on: daily-loss, weekly-loss, or max-drawdown breach (also manual
`trip_kill_switch`). Effect: all new entries rejected (`kill_switch_active`);
existing positions continue to be managed to their stops (no forced
liquidation in this build — an explicit emergency-liquidation policy
would need its own design + tests). Reactivation requires a non-empty
authorization string via `reset_kill_switch()` — never automatic.

## Emergency procedures (current state)

1. Trip kill switch / disable strategy in config → new signals rejected.
2. Open positions retain stop/target exits in simulation/paper; in live
   (not enabled) broker-side stops would be required before any use.
3. Audit log (`RiskEngine.audit_log`, engine events) records every
   decision with reasons, quantity, and limiting factor.
