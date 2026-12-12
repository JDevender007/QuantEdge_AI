"""Strategy selection engine (Phase 9).

Decides which strategy may operate under current conditions. It must
never select by recent returns alone; inputs here are regime, volatility,
data freshness, and manual enablement. NO_TRADE is a first-class answer.
Capital allocation is a factor (0..1) applied later by portfolio/risk.
"""

from __future__ import annotations

from dataclasses import dataclass

from quantedge.strategies.scalping import DISABLED_REASON


@dataclass(frozen=True)
class StrategySelection:
    strategy_id: str | None  # None => NO_TRADE
    reason: str
    allocation_factor: float = 0.0
    confidence: float = 0.0


def select_strategy(
    *,
    regime: str,
    realized_vol_20: float | None,
    data_fresh: bool,
    enabled: dict[str, bool],
    intraday_session_open: bool = False,
    vol_high_threshold: float = 0.0118,
) -> StrategySelection:
    """enabled: manual/config enablement per strategy id."""
    if not data_fresh:
        return StrategySelection(None, "stale_or_invalid_market_data", 0.0, 0.0)
    if enabled.get("scalping", False):
        # scalping is hard-disabled in code regardless of config
        pass
    high_vol = realized_vol_20 is not None and realized_vol_20 >= vol_high_threshold

    if regime == "HIGH_VOLATILITY" or high_vol:
        if enabled.get("swing", False):
            return StrategySelection("swing", "high_volatility_swing_only_reduced", 0.5, 0.4)
        return StrategySelection(None, "high_volatility_no_eligible_strategy", 0.0, 0.0)

    if regime == "BEAR_TREND":
        # long-only swing/positional stand aside; intraday only in-session
        if intraday_session_open and enabled.get("intraday", False):
            return StrategySelection("intraday", "bear_trend_intraday_session_only", 0.5, 0.4)
        return StrategySelection(None, "bear_trend_long_strategies_stand_aside", 0.0, 0.0)

    if regime == "LOW_VOLATILITY" or regime == "SIDEWAYS":
        if intraday_session_open and enabled.get("intraday", False):
            return StrategySelection("intraday", "range_intraday_preferred", 1.0, 0.55)
        if enabled.get("swing", False):
            return StrategySelection("swing", "range_swing_standby", 0.5, 0.4)
        return StrategySelection(None, "range_no_eligible_strategy", 0.0, 0.0)

    # BULL_TREND or UNKNOWN with calm vol
    if enabled.get("swing", False):
        return StrategySelection("swing", "bull_trend_swing_eligible", 1.0, 0.6)
    if enabled.get("positional", False):
        return StrategySelection("positional", "bull_trend_positional_eligible", 1.0, 0.5)
    return StrategySelection(None, "no_enabled_strategy_for_regime", 0.0, 0.0)


def scalping_status() -> dict:
    return {"strategy_id": "scalping", "enabled": False, "disabled_reason": DISABLED_REASON}
