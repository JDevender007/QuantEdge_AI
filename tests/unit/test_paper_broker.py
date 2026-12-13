"""PaperBroker + OrderManager + reconciliation tests (Phase 11)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from quantedge.backtesting.cost_model import CostConfig, calculate_costs
from quantedge.core.exceptions import BrokerError
from quantedge.execution.order_manager import OrderManager
from quantedge.execution.paper_broker import PaperBroker
from quantedge.execution.reconciliation import reconcile
from quantedge.risk.engine import RiskContext, RiskEngine
from quantedge.strategies.base import Signal

TS = datetime(2026, 1, 5, 10, 0, tzinfo=UTC)


def _bar(day, o=100.0, h=102.0, lo=99.0, c=101.0, v=100_000):
    return {
        "timestamp": TS + timedelta(days=day),
        "open": o,
        "high": h,
        "low": lo,
        "close": c,
        "volume": v,
    }


def _broker(cash=500_000.0):
    return PaperBroker(cash, CostConfig(), mode="delivery")


def test_market_buy_fills_next_bar_with_slippage_and_costs():
    broker = _broker()
    order = broker.place_order("c1", "TEST", "buy", 10, "MARKET", timestamp=TS)
    assert order.status == "PENDING"
    events = broker.on_bar("TEST", _bar(0, o=100.0))
    assert order.status == "FILLED" and order.filled_quantity == 10
    # fill = 100 * (1+7bps) = 100.07
    assert order.avg_fill_price == pytest.approx(100.07)
    costs = calculate_costs("buy", 10, 100.07, "delivery", CostConfig())
    assert broker.cash_inr == pytest.approx(500_000 - 10 * 100.07 - costs.total_inr)
    assert broker.positions["TEST"].quantity == 10
    assert events and events[0]["type"] == "FILL"


def test_duplicate_client_order_id_prevented():
    broker = _broker()
    first = broker.place_order("dup", "TEST", "buy", 5, "MARKET", timestamp=TS)
    second = broker.place_order("dup", "TEST", "buy", 5, "MARKET", timestamp=TS)
    assert second.order_id == first.order_id
    assert len(broker.get_orders()) == 1
    assert broker.duplicate_prevented_count == 1


def test_limit_buy_triggers_only_in_range():
    broker = _broker()
    order = broker.place_order("lim", "TEST", "buy", 5, "LIMIT", limit_price=95.0, timestamp=TS)
    broker.on_bar("TEST", _bar(0, o=100.0, h=101.0, lo=99.0))
    assert order.status == "PENDING"
    broker.on_bar("TEST", _bar(1, o=98.0, h=99.0, lo=94.0))
    assert order.status == "FILLED"
    assert order.avg_fill_price == pytest.approx(95.0 * 1.0007)


def test_insufficient_cash_and_holdings_rejected():
    broker = _broker(cash=100.0)
    broker.set_last_price("TEST", 100.0)  # placement-time cash check needs a reference price
    order = broker.place_order("poor", "TEST", "buy", 100, "MARKET", timestamp=TS)
    assert order.status == "REJECTED" and order.reject_reason == "insufficient_cash_at_placement"
    broker2 = _broker()
    sell = broker2.place_order("naked", "TEST", "sell", 5, "MARKET", timestamp=TS)
    assert sell.status == "REJECTED" and sell.reject_reason == "insufficient_holdings"


def test_disconnected_broker_fills_nothing_and_rejects():
    broker = _broker()
    order = broker.place_order("c1", "TEST", "buy", 5, "MARKET", timestamp=TS)
    broker.set_connected(False)
    assert broker.on_bar("TEST", _bar(0)) == []
    with pytest.raises(BrokerError, match="disconnected"):
        broker.place_order("c2", "TEST", "buy", 5, "MARKET", timestamp=TS)
    assert order.filled_quantity == 0
    broker.set_connected(True)
    broker.authenticate()
    broker.on_bar("TEST", _bar(1))
    assert order.status == "FILLED"


def test_cancel_and_modify():
    broker = _broker()
    broker.place_order("b1", "TEST", "buy", 10, "MARKET", timestamp=TS)
    broker.on_bar("TEST", _bar(0))
    stop = broker.place_order("s1", "TEST", "sell", 10, "STOP_LOSS", stop_price=95.0, timestamp=TS)
    modified = broker.modify_order(stop.order_id, stop_price=97.0)
    assert modified.stop_price == 97.0
    cancelled = broker.cancel_order(stop.order_id)
    assert cancelled.status == "CANCELLED"


def _signal(max_hold=10):
    return Signal(
        strategy_id="swing",
        symbol="TEST",
        timestamp=TS,
        direction=1,
        entry_ref=100.0,
        stop_ref=96.0,
        target_ref=108.0,
        expected_holding_bars=max_hold,
        estimated_risk_pct=0.04,
        expected_return_pct=0.08,
        confidence=0.7,
    )


def _ctx(broker):
    bal = broker.get_balance({})
    return RiskContext(
        timestamp=TS,
        equity_inr=bal["equity_inr"],
        cash_inr=broker.cash_inr,
        open_positions={
            s: {"quantity": abs(p.quantity), "entry_price": p.avg_price}
            for s, p in broker.positions.items()
        },
        pending_symbols=frozenset(
            o.symbol for o in broker.get_orders() if o.status in ("PENDING", "PARTIALLY_FILLED")
        ),
        day_start_equity_inr=broker.initial_cash_inr,
        week_start_equity_inr=broker.initial_cash_inr,
    )


def test_bracket_target_exit_cancels_stop():
    broker = _broker()
    manager = OrderManager(broker, RiskEngine(), trailing_start_r=None)
    result = manager.submit_signal(_signal(), _ctx(broker))
    assert result["submitted"]
    broker.on_bar("TEST", _bar(0, o=100.0, h=101.0, lo=99.0, c=100.0))
    manager.on_bar("TEST", _bar(0, o=100.0, h=101.0, lo=99.0, c=100.0))
    assert broker.positions["TEST"].quantity > 0
    # next bar rallies through target
    broker.on_bar("TEST", _bar(1, o=105.0, h=109.0, lo=104.0, c=108.0))
    manager.on_bar("TEST", _bar(1, o=105.0, h=109.0, lo=104.0, c=108.0))
    assert "TEST" not in broker.positions
    assert len(broker.closed_trades) == 1
    bracket = next(iter(manager.brackets.values()))
    assert bracket.status == "CLOSED"
    stop_order = broker.get_order_status(bracket.stop_order_id)
    assert stop_order.status == "CANCELLED"


def test_bracket_timeout_force_exit():
    broker = _broker()
    manager = OrderManager(broker, RiskEngine(), trailing_start_r=None)
    manager.submit_signal(_signal(max_hold=2), _ctx(broker))
    broker.on_bar("TEST", _bar(0, o=100.0, h=101.0, lo=99.0, c=100.0))
    manager.on_bar("TEST", _bar(0, o=100.0, h=101.0, lo=99.0, c=100.0))
    assert "TEST" in broker.positions
    broker.on_bar("TEST", _bar(1, o=101.0, h=102.0, lo=100.0, c=101.0))
    manager.on_bar("TEST", _bar(1, o=101.0, h=102.0, lo=100.0, c=101.0))
    # holding_bars reaches 2 on second bar -> timeout force exit at close
    assert "TEST" not in broker.positions
    assert broker.closed_trades and broker.closed_trades[0]["pnl_inr"] is not None


def test_manager_survives_externally_cancelled_stop():
    # Regression (live paper-clock crash 2026-12-13): kill switch cancelled
    # protective orders; trailing-stop modify on a CANCELLED order raised.
    broker = _broker()
    manager = OrderManager(broker, RiskEngine(), trailing_start_r=1.0, trailing_atr_mult=2.0)
    manager.submit_signal(_signal(), _ctx(broker))
    broker.on_bar("TEST", _bar(0, o=100.0, h=101.0, lo=99.0, c=100.0))
    manager.on_bar("TEST", _bar(0, o=100.0, h=101.0, lo=99.0, c=100.0))
    bracket = next(iter(manager.brackets.values()))
    assert bracket.status == "OPEN"
    broker.cancel_order(bracket.stop_order_id)  # e.g. kill-switch cancellation
    # next bar: trailing logic must not touch the cancelled order
    broker.on_bar("TEST", _bar(1, o=104.0, h=105.0, lo=103.0, c=104.0))
    events = manager.on_bar(
        "TEST",
        _bar(1, o=104.0, h=105.0, lo=103.0, c=104.0),
        feature_row={"atr_14": 2.0},
    )
    assert bracket.status == "CANCELLED"
    assert any(e["type"] == "BRACKET_CANCELLED" for e in events)


def test_reconciliation_ok_and_tamper_detected():
    broker = _broker()
    broker.place_order("c1", "TEST", "buy", 10, "MARKET", timestamp=TS)
    broker.on_bar("TEST", _bar(0))
    assert reconcile(broker)["status"] == "ok"
    broker.positions["TEST"].quantity = 7  # tamper with the ledger
    report = reconcile(broker)
    assert report["status"] == "mismatch"
    assert report["mismatches"][0]["expected_quantity"] == 10
