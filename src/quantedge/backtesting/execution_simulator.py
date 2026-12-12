"""Fill simulation primitives (Phase 10): price adjustment + liquidity caps."""

from __future__ import annotations

import math

from quantedge.backtesting.cost_model import CostConfig
from quantedge.backtesting.slippage_model import fill_price


def max_fill_quantity(requested: int, bar_volume, config: CostConfig) -> int:
    """Participation cap for one bar. Missing/zero volume => no fill (0) on
    that bar; the remainder stays pending for the next bar (daily) - the
    engine cancels stale intraday remainders at day end."""
    if requested <= 0:
        return 0
    if bar_volume is None:
        return 0
    try:
        vol = float(bar_volume)
    except (TypeError, ValueError):
        return 0
    if vol <= 0:
        return 0
    cap = math.floor(config.max_participation_pct_of_bar_volume * vol)
    return int(min(requested, cap))


def simulated_fill_price(reference_price: float, side: str, config: CostConfig) -> float:
    return fill_price(reference_price, side, config)
