"""Stop-loss validation helpers (Phase 10)."""

from __future__ import annotations


def stop_distance_pct(entry_price: float, stop_price: float) -> float:
    if entry_price <= 0:
        return float("inf")
    return abs(entry_price - stop_price) / entry_price


def validate_stop(
    direction: int, entry_price: float, stop_price: float, max_stop_distance_pct: float = 0.10
) -> list[str]:
    """Return rejection reasons (empty = valid)."""
    reasons: list[str] = []
    if entry_price <= 0 or stop_price <= 0:
        reasons.append("non_positive_entry_or_stop")
        return reasons
    if direction == 1 and not stop_price < entry_price:
        reasons.append("long_stop_not_below_entry")
    if direction == -1 and not stop_price > entry_price:
        reasons.append("short_stop_not_above_entry")
    if stop_distance_pct(entry_price, stop_price) > max_stop_distance_pct:
        reasons.append("stop_distance_exceeds_max_pct")
    if stop_distance_pct(entry_price, stop_price) <= 0:
        reasons.append("zero_stop_distance")
    return reasons
