"""Slippage + spread fill adjustment (Phase 10)."""

from __future__ import annotations

from quantedge.backtesting.cost_model import CostConfig


def fill_price(reference_price: float, side: str, config: CostConfig) -> float:
    """Adverse adjustment: buys fill higher, sells fill lower by
    (slippage_bps + half_spread_bps). Deterministic (no randomness)."""
    adj = (config.slippage_bps_per_side + config.half_spread_bps) / 10_000.0
    if side == "buy":
        return reference_price * (1.0 + adj)
    if side == "sell":
        return reference_price * (1.0 - adj)
    raise ValueError(f"Unknown side {side!r}")
