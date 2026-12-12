"""Daily/weekly/drawdown limit arithmetic (pure functions, Phase 10)."""

from __future__ import annotations


def check_loss_limits(
    *,
    daily_pnl_inr: float,
    day_start_equity_inr: float,
    weekly_pnl_inr: float,
    week_start_equity_inr: float,
    equity_inr: float,
    peak_equity_inr: float,
    max_daily_loss: float,
    max_weekly_loss: float,
    max_drawdown: float,
) -> list[str]:
    reasons: list[str] = []
    if day_start_equity_inr > 0 and daily_pnl_inr <= -max_daily_loss * day_start_equity_inr:
        reasons.append("daily_loss_limit_reached")
    if week_start_equity_inr > 0 and weekly_pnl_inr <= -max_weekly_loss * week_start_equity_inr:
        reasons.append("weekly_loss_limit_reached")
    if peak_equity_inr > 0 and equity_inr <= peak_equity_inr * (1.0 - max_drawdown):
        reasons.append("max_drawdown_reached")
    return reasons
