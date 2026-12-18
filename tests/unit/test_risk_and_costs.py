"""Phase 10 risk engine + cost model tests (hand-checked arithmetic)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from quantedge.backtesting.cost_model import CostConfig, ModeCosts, calculate_costs
from quantedge.backtesting.slippage_model import fill_price
from quantedge.risk.engine import RiskContext, RiskEngine
from quantedge.risk.position_sizing import compute_position_size
from quantedge.risk.stop_loss import validate_stop
from quantedge.strategies.base import Signal

TS = datetime(2026, 1, 5, 10, 0, tzinfo=UTC)  # Monday


def _sig(**kw):
    base = dict(
        strategy_id="swing",
        symbol="RELIANCE",
        timestamp=TS,
        direction=1,
        entry_ref=1300.0,
        stop_ref=1240.0,
        target_ref=1420.0,
        expected_holding_bars=20,
        estimated_risk_pct=0.046,
        expected_return_pct=0.092,
        confidence=0.7,
    )
    base.update(kw)
    return Signal(**base)


def _ctx(**kw):
    base = dict(
        timestamp=TS,
        equity_inr=500_000.0,
        cash_inr=500_000.0,
        day_start_equity_inr=500_000.0,
        week_start_equity_inr=500_000.0,
    )
    base.update(kw)
    return RiskContext(**base)


def test_position_sizing_risk_limiting():
    s = compute_position_size(
        equity_inr=20_000,
        cash_inr=20_000,
        entry_price=1300.0,
        stop_price=1240.0,
        risk_fraction=0.0025,
        max_risk_fraction=0.005,
    )
    # risk budget 50 / 60 per share -> 0 shares (stop too far for tiny capital)
    assert s.quantity == 0 and s.limiting_factor == "risk"
    s2 = compute_position_size(
        equity_inr=500_000,
        cash_inr=500_000,
        entry_price=1300.0,
        stop_price=1240.0,
        risk_fraction=0.0025,
        max_risk_fraction=0.005,
    )
    assert s2.quantity == int(500_000 * 0.0025 // 60)
    assert s2.risk_amount_inr <= 500_000 * 0.0025 + 60


def test_stop_validation():
    assert validate_stop(1, 100.0, 95.0) == []
    assert "long_stop_not_below_entry" in validate_stop(1, 100.0, 105.0)
    assert "stop_distance_exceeds_max_pct" in validate_stop(1, 100.0, 80.0, 0.10)


def test_cost_model_hand_calculation():
    # Verified defaults (2.0 Phase 2): delivery brokerage 0, STT .1%/side,
    # NSE exchange .00307%, SEBI Rs10/crore, stamp .015% buy, DP Rs15.34 sell.
    cfg = CostConfig()
    costs = calculate_costs("buy", 10, 1000.0, "delivery", cfg)
    # notional 10000: brokerage 0, STT 10, exchange .307, sebi .01, stamp 1.5,
    # GST 18%*(0 + .307 + .01)
    assert costs.brokerage_inr == pytest.approx(0.0)
    assert costs.stt_inr == pytest.approx(10.0)
    assert costs.exchange_inr == pytest.approx(0.307)
    assert costs.sebi_inr == pytest.approx(0.01)
    assert costs.stamp_inr == pytest.approx(1.5)
    assert costs.gst_inr == pytest.approx(0.18 * (0.307 + 0.01))
    assert costs.dp_inr == 0.0
    total = 10 + 0.307 + 0.01 + 1.5 + 0.18 * (0.307 + 0.01)
    assert costs.total_inr == pytest.approx(total)
    # DP charge applies on the sell side only, per scrip.
    sell = calculate_costs("sell", 10, 1000.0, "delivery", cfg)
    assert sell.dp_inr == pytest.approx(15.34)
    # brokerage cap still enforced for a non-zero brokerage schedule
    capped_cfg = CostConfig(delivery=ModeCosts(brokerage_pct=0.0005))
    capped = calculate_costs("buy", 100_000, 1000.0, "delivery", capped_cfg)
    assert capped.brokerage_inr == pytest.approx(20.0)
    # intraday STT only on sell, no stamp on sell, no DP
    intra_sell = calculate_costs("sell", 10, 1000.0, "intraday", cfg)
    assert intra_sell.stt_inr == pytest.approx(2.5)
    assert intra_sell.stamp_inr == 0.0
    assert intra_sell.dp_inr == 0.0


def test_slippage_direction():
    cfg = CostConfig()  # 5 + 2 bps
    assert fill_price(1000.0, "buy", cfg) == pytest.approx(1000.7)
    assert fill_price(1000.0, "sell", cfg) == pytest.approx(999.3)


def test_engine_valid_and_each_gate():
    engine = RiskEngine()
    d = engine.evaluate(_sig(), _ctx())
    assert d.approved and d.quantity > 0

    assert "market_data_stale" in RiskEngine().evaluate(_sig(), _ctx(data_fresh=False)).reasons
    dup = RiskEngine().evaluate(
        _sig(), _ctx(open_positions={"RELIANCE": {"quantity": 5, "entry_price": 1300.0}})
    )
    assert "duplicate_open_position" in dup.reasons
    assert "model_not_approved" in RiskEngine().evaluate(_sig(), _ctx(model_approved=False)).reasons
    assert (
        "scalping_hard_disabled"
        in RiskEngine().evaluate(_sig(strategy_id="scalping"), _ctx()).reasons
    )
    # positional disabled by default risk config, research override allows
    pos_sig = _sig(strategy_id="positional")
    assert "strategy_disabled" in RiskEngine().evaluate(pos_sig, _ctx()).reasons
    assert RiskEngine().evaluate(pos_sig, _ctx(research_override=True)).approved
    # max open positions = 2 default
    two = {
        "TCS": {"quantity": 1, "entry_price": 3000.0},
        "INFY": {"quantity": 1, "entry_price": 1500.0},
    }
    assert (
        "max_open_positions_reached"
        in RiskEngine().evaluate(_sig(), _ctx(open_positions=two)).reasons
    )
    # a PENDING ENTRY occupies a slot: 1 filled + 1 pending entry == cap 2 -> block
    # (regression: same-cycle batches each saw an empty book and opened 10 on a cap of 2)
    blocked = RiskEngine().evaluate(
        _sig(),
        _ctx(
            open_positions={"TCS": {"quantity": 1, "entry_price": 3000.0}},
            pending_symbols=frozenset({"INFY"}),
        ),
    )
    assert not blocked.approved and "max_open_positions_reached" in blocked.reasons
    # a pending EXIT on an already-held symbol does NOT consume a slot
    ok = RiskEngine().evaluate(
        _sig(),
        _ctx(
            open_positions={"TCS": {"quantity": 1, "entry_price": 3000.0}},
            pending_symbols=frozenset({"TCS"}),
        ),
    )
    assert ok.approved, ok.reasons
    # tiny capital -> zero size
    tiny = RiskEngine().evaluate(
        _sig(),
        _ctx(
            equity_inr=20_000.0,
            cash_inr=20_000.0,
            day_start_equity_inr=20_000.0,
            week_start_equity_inr=20_000.0,
        ),
    )
    assert not tiny.approved and any(r.startswith("position_size_zero") for r in tiny.reasons)
    # Sunday closed
    sun = TS + timedelta(
        days=5
    )  # 2026-01-05 is Monday -> +5 = Saturday... use +6 Sunday? Jan11 2026 Sunday
    sun = TS + timedelta(days=6)
    assert (
        "market_closed" in RiskEngine().evaluate(_sig(timestamp=sun), _ctx(timestamp=sun)).reasons
    )
    # live environment always rejected in this build
    assert (
        "live_trading_not_enabled"
        in RiskEngine().evaluate(_sig(), _ctx(environment="live")).reasons
    )


def test_daily_loss_trips_kill_switch_and_reset_requires_auth():
    engine = RiskEngine()
    d = engine.evaluate(_sig(), _ctx(daily_pnl_inr=-6000.0))  # -1.2% of 500k > 1% limit
    assert "daily_loss_limit_reached" in d.reasons
    assert engine.kill_switch.active
    d2 = engine.evaluate(_sig(), _ctx())
    assert "kill_switch_active" in d2.reasons
    assert engine.reset_kill_switch("") is False
    assert engine.kill_switch.active
    assert engine.reset_kill_switch("operator-authorization-123") is True
    assert not engine.kill_switch.active


def test_drawdown_record_equity_trips_kill():
    engine = RiskEngine()
    engine.record_equity(500_000.0)
    reasons = engine.record_equity(500_000.0 * 0.94)  # -6% > 5% drawdown limit
    assert "max_drawdown_reached" in reasons
    assert engine.kill_switch.active


def test_weekly_loss_limit():
    d = RiskEngine().evaluate(_sig(), _ctx(weekly_pnl_inr=-11_000.0))  # -2.2% of 500k
    assert "weekly_loss_limit_reached" in d.reasons
