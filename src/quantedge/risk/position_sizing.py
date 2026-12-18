"""Position sizing (Phase 10): risk-based, cash- and exposure-capped."""

from __future__ import annotations

import math
from dataclasses import dataclass, field


@dataclass(frozen=True)
class PositionSizing:
    quantity: int
    risk_amount_inr: float
    notional_inr: float
    limiting_factor: str
    all_factors: dict = field(default_factory=dict)


def compute_position_size(
    *,
    equity_inr: float,
    cash_inr: float,
    entry_price: float,
    stop_price: float,
    risk_fraction: float,
    max_risk_fraction: float,
    estimated_cost_per_share: float = 0.0,
    max_notional_fraction_of_equity: float = 1.0,
    lot_size: int = 1,
    max_bar_volume: float | None = None,
    max_participation_pct: float = 0.05,
) -> PositionSizing:
    per_share_risk = abs(entry_price - stop_price)
    if per_share_risk <= 0 or entry_price <= 0 or equity_inr <= 0:
        return PositionSizing(0, 0.0, 0.0, "invalid_inputs", {})
    risk_fraction_used = min(risk_fraction, max_risk_fraction)
    risk_amount = equity_inr * risk_fraction_used
    qty_by_risk = math.floor(risk_amount / per_share_risk)
    cash_per_share = entry_price + estimated_cost_per_share
    qty_by_cash = math.floor(cash_inr / cash_per_share) if cash_per_share > 0 else 0
    qty_by_notional = math.floor((equity_inr * max_notional_fraction_of_equity) / entry_price)
    candidates = {
        "risk": qty_by_risk,
        "cash": qty_by_cash,
        "notional_cap": qty_by_notional,
    }
    if max_bar_volume is not None:
        # Liquidity cap (2.0 P4): never exceed a share of one bar's volume.
        # The caller supplies the bar volume matching the holding horizon
        # (daily bar for swing, the relevant session volume for intraday).
        candidates["liquidity"] = math.floor(
            max(0.0, float(max_bar_volume)) * max_participation_pct
        )
    limiting = min(candidates, key=candidates.get)
    qty = candidates[limiting]
    if lot_size > 1:
        qty = (qty // lot_size) * lot_size
    return PositionSizing(
        quantity=int(qty),
        risk_amount_inr=float(qty * per_share_risk),
        notional_inr=float(qty * entry_price),
        limiting_factor=limiting if qty > 0 else limiting,
        all_factors={k: int(v) for k, v in candidates.items()},
    )
