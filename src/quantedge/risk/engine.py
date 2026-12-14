"""Central risk engine (Phase 10). Every candidate order must pass
evaluate() before execution simulation. Fail-closed: any failed check
rejects with explicit reasons; no partial approvals."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from quantedge.core.config import RiskConfig
from quantedge.risk.daily_limits import check_loss_limits
from quantedge.risk.exposure_limits import SECTOR_MAP, check_exposure
from quantedge.risk.kill_switch import KillSwitch
from quantedge.risk.position_sizing import PositionSizing, compute_position_size
from quantedge.risk.risk_checks import data_is_fresh, market_is_open, price_within_band
from quantedge.risk.stop_loss import validate_stop


@dataclass(frozen=True)
class RiskEngineConfig:
    max_gross_exposure_pct: float = 1.0
    max_sector_exposure_pct: float = 0.7
    max_stop_distance_pct: float = 0.10
    min_confidence: float = 0.0
    require_model_approval: bool = True
    allow_duplicate_same_symbol: bool = False
    max_data_age_minutes: float | None = None
    max_price_band_move_pct: float = 0.10


@dataclass
class RiskContext:
    timestamp: datetime
    equity_inr: float
    cash_inr: float
    open_positions: dict = field(default_factory=dict)  # symbol -> {quantity, entry_price}
    pending_symbols: frozenset = frozenset()
    daily_pnl_inr: float = 0.0
    day_start_equity_inr: float | None = None
    weekly_pnl_inr: float = 0.0
    week_start_equity_inr: float | None = None
    gross_exposure_inr: float = 0.0
    last_bar_timestamp: datetime | None = None
    now_timestamp: datetime | None = None
    market_open: bool | None = None
    data_fresh: bool | None = None
    data_valid: bool = True
    broker_connected: bool = True
    environment: str = "research"
    model_approved: bool = True
    instrument_type: str = "equity"
    restricted_symbols: frozenset = frozenset()
    allowed_symbols: frozenset | None = None
    prev_close: float | None = None
    mode: str = "daily"
    research_override: bool = False
    estimated_cost_per_share: float = 0.0


@dataclass(frozen=True)
class RiskDecision:
    approved: bool
    quantity: int
    reasons: tuple[str, ...]
    sizing: PositionSizing | None
    kill_switch_active: bool


class RiskEngine:
    def __init__(
        self, risk_config: RiskConfig | None = None, config: RiskEngineConfig | None = None
    ):
        self.risk = risk_config or RiskConfig()
        self.config = config or RiskEngineConfig()
        self.kill_switch = KillSwitch()
        self.peak_equity_inr: float | None = None
        self.audit_log: list[dict] = []

    # -------- state updates --------
    def record_equity(self, equity_inr: float) -> list[str]:
        if self.peak_equity_inr is None or equity_inr > self.peak_equity_inr:
            self.peak_equity_inr = float(equity_inr)
        reasons: list[str] = []
        if self.peak_equity_inr and equity_inr <= self.peak_equity_inr * (
            1.0 - self.risk.risk.max_drawdown
        ):
            reasons.append("max_drawdown_reached")
            self.kill_switch.trip("max_drawdown_reached")
        return reasons

    def trip_kill_switch(self, reason: str) -> None:
        self.kill_switch.trip(reason)

    def reset_kill_switch(self, authorization: str) -> bool:
        return self.kill_switch.reset(authorization)

    # -------- main gate --------
    def evaluate(self, signal, context: RiskContext) -> RiskDecision:
        reasons: list[str] = []
        limits = self.risk.risk
        trading = self.risk.trading
        strategies = self.risk.strategies

        self.record_equity(context.equity_inr)
        if self.kill_switch.active:
            reasons.append("kill_switch_active")

        # environment / hard gates
        if context.environment == "live" or trading.live_trading_enabled:
            reasons.append("live_trading_not_enabled")
        if signal.strategy_id == "scalping":
            reasons.append("scalping_hard_disabled")
        enabled_map = {
            "swing": strategies.swing_enabled,
            "intraday": strategies.intraday_enabled,
            "positional": strategies.positional_enabled,
            "ensemble": True,  # approved-model path (still requires model_approved)
            "scalping": False,
        }
        if not context.research_override and not enabled_map.get(signal.strategy_id, False):
            reasons.append("strategy_disabled")
        if self.config.require_model_approval and not context.model_approved:
            reasons.append("model_not_approved")
        if not context.broker_connected:
            reasons.append("broker_disconnected")
        if not context.data_valid:
            reasons.append("market_data_invalid")

        is_open = (
            context.market_open
            if context.market_open is not None
            else market_is_open(context.timestamp, context.mode)
        )
        if not is_open:
            reasons.append("market_closed")
        fresh = context.data_fresh
        if fresh is None:
            fresh = data_is_fresh(
                context.last_bar_timestamp,
                context.now_timestamp or context.timestamp,
                self.config.max_data_age_minutes,
            )
            # Daily bars are dated at session start; only enforce age when configured.
            if self.config.max_data_age_minutes is None:
                fresh = True
        if not fresh:
            reasons.append("market_data_stale")

        if context.allowed_symbols is not None and signal.symbol not in context.allowed_symbols:
            reasons.append("instrument_not_permitted")
        if signal.symbol in context.restricted_symbols:
            reasons.append("instrument_restricted")
        if context.instrument_type == "derivative" and not trading.derivatives_enabled:
            reasons.append("derivatives_disabled")
        if trading.leverage_enabled is False and context.instrument_type == "margin":
            reasons.append("leverage_disabled")

        # confidence / price band / stop
        if signal.confidence < self.config.min_confidence:
            reasons.append("confidence_below_minimum")
        if not price_within_band(
            signal.entry_ref, context.prev_close, self.config.max_price_band_move_pct
        ):
            reasons.append("entry_outside_price_band")
        reasons.extend(
            validate_stop(
                signal.direction,
                signal.entry_ref,
                signal.stop_ref,
                self.config.max_stop_distance_pct,
            )
        )

        # duplicates / position count
        # A pending order on a symbol with NO filled position is a pending ENTRY
        # (pending orders on held symbols are exits) and must occupy a slot:
        # otherwise every signal in a same-cycle batch sees an empty book and the
        # cap is silently exceeded (observed: cap 2, opened 10 in paper).
        pending_entries = context.pending_symbols - context.open_positions.keys()
        if not self.config.allow_duplicate_same_symbol and signal.symbol in context.open_positions:
            reasons.append("duplicate_open_position")
        if signal.symbol in context.pending_symbols:
            reasons.append("duplicate_pending_order")
        if len(context.open_positions) + len(pending_entries) >= limits.max_open_positions:
            reasons.append("max_open_positions_reached")

        # loss limits (also trip kill switch)
        day_start = context.day_start_equity_inr or context.equity_inr
        week_start = context.week_start_equity_inr or context.equity_inr
        peak = self.peak_equity_inr or context.equity_inr
        limit_reasons = check_loss_limits(
            daily_pnl_inr=context.daily_pnl_inr,
            day_start_equity_inr=day_start,
            weekly_pnl_inr=context.weekly_pnl_inr,
            week_start_equity_inr=week_start,
            equity_inr=context.equity_inr,
            peak_equity_inr=peak,
            max_daily_loss=limits.max_daily_loss,
            max_weekly_loss=limits.max_weekly_loss,
            max_drawdown=limits.max_drawdown,
        )
        for r in limit_reasons:
            reasons.append(r)
            self.kill_switch.trip(r)

        # sizing (always computed for audit, even when other checks failed)
        sizing = compute_position_size(
            equity_inr=context.equity_inr,
            cash_inr=context.cash_inr,
            entry_price=signal.entry_ref,
            stop_price=signal.stop_ref,
            risk_fraction=limits.risk_per_trade,
            max_risk_fraction=limits.max_risk_per_trade,
            estimated_cost_per_share=context.estimated_cost_per_share,
            max_notional_fraction_of_equity=self.config.max_gross_exposure_pct,
        )
        if sizing.quantity <= 0:
            reasons.append(f"position_size_zero:{sizing.limiting_factor}")

        # exposure
        sector = SECTOR_MAP.get(signal.symbol, "Unknown")
        sector_exposure = sum(
            float(v.get("quantity", 0)) * float(v.get("entry_price", 0.0))
            for sym, v in context.open_positions.items()
            if SECTOR_MAP.get(sym, "Unknown") == sector
        )
        reasons.extend(
            check_exposure(
                equity_inr=context.equity_inr,
                current_gross_exposure_inr=context.gross_exposure_inr,
                new_notional_inr=sizing.notional_inr,
                max_gross_exposure_pct=self.config.max_gross_exposure_pct,
                symbol=signal.symbol,
                current_sector_exposure_inr=sector_exposure,
                max_sector_exposure_pct=self.config.max_sector_exposure_pct,
            )
        )

        approved = len(reasons) == 0
        decision = RiskDecision(
            approved=approved,
            quantity=int(sizing.quantity) if approved else 0,
            reasons=tuple(reasons),
            sizing=sizing,
            kill_switch_active=self.kill_switch.active,
        )
        self.audit_log.append(
            {
                "timestamp": context.timestamp.isoformat()
                if hasattr(context.timestamp, "isoformat")
                else str(context.timestamp),
                "strategy_id": signal.strategy_id,
                "symbol": signal.symbol,
                "approved": approved,
                "quantity": decision.quantity,
                "reasons": list(reasons),
                "limiting_factor": sizing.limiting_factor,
            }
        )
        return decision
