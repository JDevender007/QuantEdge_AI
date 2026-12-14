"""Event-driven engine tests on synthetic bars (deterministic fills)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pandas as pd
import pytest

from quantedge.backtesting.cost_model import CostConfig, calculate_costs
from quantedge.backtesting.engine import EventDrivenBacktester
from quantedge.backtesting.portfolio_simulator import Portfolio
from quantedge.backtesting.reports import compute_metrics
from quantedge.backtesting.runner import build_global_calendar, slice_fold_by_calendar
from quantedge.risk.engine import RiskEngine
from quantedge.strategies.base import Signal

TS0 = datetime(2026, 1, 5, tzinfo=UTC)


def _bars(rows):
    return pd.DataFrame(
        [
            {
                "timestamp": TS0 + timedelta(days=i),
                "open": o,
                "high": h,
                "low": lo,
                "close": c,
                "volume": v,
            }
            for i, (o, h, lo, c, v) in enumerate(rows)
        ]
    )


def _sig(bar_index=0, entry=100.0, stop=96.0, target=108.0):
    return Signal(
        strategy_id="swing",
        symbol="TEST",
        timestamp=TS0,
        direction=1,
        entry_ref=entry,
        stop_ref=stop,
        target_ref=target,
        expected_holding_bars=10,
        estimated_risk_pct=0.04,
        expected_return_pct=0.08,
        confidence=0.7,
        bar_index=bar_index,
    )


def _run(bars, signals, capital=100_000.0, costs=None):
    bt = EventDrivenBacktester(
        bars_by_symbol={"TEST": bars},
        signals_by_symbol={"TEST": signals},
        risk_engine=RiskEngine(),
        portfolio=Portfolio(capital),
        cost_config=costs or CostConfig(),
        mode="delivery",
        trailing_start_r=None,
    )
    return bt.run()


def test_engine_take_profit_with_costs_and_slippage():
    bars = _bars(
        [
            (100, 101, 99, 100, 100_000),
            (100, 102, 98, 101, 100_000),
            (101, 109, 100, 108, 100_000),
            (108, 109, 107, 108, 100_000),
        ]
    )
    out = _run(bars, [_sig()])
    trades = out["trades"]
    assert len(trades) == 1
    t = trades[0]
    assert t["exit_reason"] == "TAKE_PROFIT"
    # buy fill = open 100 * (1 + 7bps) = 100.07
    assert t["entry_price"] == pytest.approx(100.07)
    assert t["exit_price"] == 108.0
    qty = t["quantity"]
    expected_costs = (
        calculate_costs("buy", qty, 100.07, "delivery", CostConfig()).total_inr
        + calculate_costs("sell", qty, 108.0, "delivery", CostConfig()).total_inr
    )
    assert t["pnl_inr"] == pytest.approx(qty * (108 - 100.07) - expected_costs)
    order = next(iter(out["orders"].values()))
    assert order["status"] == "FILLED"
    types = [e["type"] for e in out["events"]]
    assert "SIGNAL" in types and "ORDER_PENDING" in types and "FILL" in types and "EXIT" in types


def test_engine_gap_stop_exit_at_open():
    bars = _bars(
        [
            (100, 101, 99, 100, 100_000),
            (100, 102, 98, 100, 100_000),
            (90, 92, 85, 90, 100_000),
            (90, 91, 89, 90, 100_000),
        ]
    )
    out = _run(bars, [_sig()])
    assert out["trades"][0]["exit_reason"] == "STOP_LOSS_GAP"
    assert out["trades"][0]["exit_price"] == 90.0  # worse than the 96 stop: gap honored


def test_engine_no_fill_at_signal_bar_and_none_after_last():
    bars = _bars([(100, 101, 99, 100, 100_000), (100, 102, 98, 101, 100_000)])
    # signal on the LAST bar: no next bar exists -> no trade
    out = _run(bars, [_sig(bar_index=1)])
    assert out["trades"] == []


def test_engine_partial_fill_liquidity():
    # participation cap 5% of bar volume: bar1 vol 100 -> max 5 shares
    bars = _bars(
        [
            (100, 101, 99, 100, 100_000),
            (100, 102, 98, 101, 100),
            (101, 109, 100, 108, 100_000),
            (108, 109, 107, 108, 100_000),
        ]
    )
    out = _run(bars, [_sig()])
    order = next(iter(out["orders"].values()))
    assert order["quantity_filled"] == order["quantity_total"]
    assert len(order["fills"]) == 2  # partial then remainder next bar
    assert order["fills"][0]["quantity"] == 5


def test_pit_signal_gating():
    from datetime import date

    from quantedge.backtesting.runner import filter_signals_point_in_time

    index = {"TEST": [(date(2026, 1, 5), date(2026, 1, 8))]}
    sigs = [
        _sig(bar_index=0),
        Signal(
            strategy_id="swing",
            symbol="TEST",
            timestamp=TS0 + timedelta(days=10),
            direction=1,
            entry_ref=100.0,
            stop_ref=96.0,
            target_ref=108.0,
            expected_holding_bars=10,
            estimated_risk_pct=0.04,
            expected_return_pct=0.08,
            confidence=0.7,
            bar_index=10,
        ),
    ]
    kept, dropped = filter_signals_point_in_time(sigs, "TEST", index)
    assert len(kept) == 1 and dropped == 1
    assert kept[0].bar_index == 0


def test_engine_trailing_stop_uses_raw_scale_atr():
    # adj_close = 2x raw close (adjustment factor 0.5); atr_14 is on the
    # adjusted scale (4.0) -> raw ATR = 2.0. Trailing stop must be
    # close - 2*2.0 = 101 (not 105 - 2*4.0 = 97).
    bars = _bars(
        [
            (100, 101, 99, 100, 100_000),
            (100, 106, 99, 105, 100_000),
            (104, 105, 100, 102, 100_000),
            (102, 103, 101, 102, 100_000),
        ]
    )
    bars["adj_close"] = bars["close"] * 2
    bars["atr_14"] = 4.0
    bt = EventDrivenBacktester(
        bars_by_symbol={"TEST": bars},
        signals_by_symbol={"TEST": [_sig()]},
        risk_engine=RiskEngine(),
        portfolio=Portfolio(100_000.0),
        cost_config=CostConfig(),
        mode="delivery",
        trailing_start_r=1.0,
        trailing_atr_mult=2.0,
    )
    out = bt.run()
    assert out["trades"][0]["exit_reason"] == "STOP_LOSS"
    assert out["trades"][0]["exit_price"] == pytest.approx(101.0)


def test_metrics_on_simple_curve():
    eq = pd.DataFrame(
        {
            "timestamp": [TS0 + timedelta(days=i) for i in range(4)],
            "equity_inr": [100_000.0, 101_000.0, 99_000.0, 102_000.0],
            "cash_inr": [100_000.0] * 4,
            "gross_exposure_inr": [0.0] * 4,
            "gross_exposure_pct": [0.0] * 4,
            "open_positions": [0] * 4,
            "daily_pnl_inr": [0.0] * 4,
        }
    )
    m = compute_metrics(eq, [], 100_000.0)
    assert m["total_return_pct"] == pytest.approx(0.02)
    assert m["max_drawdown_pct"] == pytest.approx(99_000 / 101_000 - 1)
    assert m["trades"] == 0


# --- cycle 28: fold slicing must be calendar-based, not row-count-based -----


def _fold_frame(start_day: int, n: int, symbol: str) -> pd.DataFrame:
    base = pd.Timestamp("2020-01-01", tz="UTC")
    return pd.DataFrame(
        {
            "timestamp": [base + pd.Timedelta(days=start_day + i) for i in range(n)],
            "symbol": symbol,
            "close": [100.0 + i for i in range(n)],
        }
    )


def _fold_signal(symbol: str, bar_index: int, ts) -> Signal:
    return Signal(
        strategy_id="swing",
        symbol=symbol,
        timestamp=ts,
        direction=1,
        entry_ref=100.0,
        stop_ref=96.0,
        target_ref=108.0,
        expected_holding_bars=5,
        estimated_risk_pct=0.04,
        expected_return_pct=0.08,
        confidence=0.5,
        bar_index=bar_index,
    )


def test_fold_slice_full_range_keeps_symbols_of_unequal_length():
    """Regression (cycle 28): min-row slicing cut every symbol at a different
    DATE (A: 2020-01-01..2020-04-09, B: 2020-03-01..2020-04-09) and dropped
    most signals. The full fold must keep every symbol's full history."""
    feats = {"A": _fold_frame(0, 100, "A"), "B": _fold_frame(60, 40, "B")}
    a_sig = _fold_signal("A", 99, feats["A"]["timestamp"].iloc[99])
    sigs = {"A": [a_sig], "B": []}
    cal = build_global_calendar(feats)
    assert len(cal) == 100  # union: days 0..99

    bars, kept = slice_fold_by_calendar(feats, sigs, cal, 0, len(cal))
    assert len(bars["A"]) == 100  # NOT min(100, 40) = 40
    assert len(bars["B"]) == 40
    assert len(kept["A"]) == 1 and kept["A"][0].bar_index == 99


def test_fold_slice_date_window_remaps_and_drops_signals():
    feats = {"A": _fold_frame(0, 100, "A"), "B": _fold_frame(60, 40, "B")}
    a_ts = feats["A"]["timestamp"]
    sigs = {
        "A": [
            _fold_signal("A", 10, a_ts.iloc[10]),  # day 10: outside window
            _fold_signal("A", 70, a_ts.iloc[70]),  # day 70: inside window
        ],
        "B": [],
    }
    cal = build_global_calendar(feats)
    bars, kept = slice_fold_by_calendar(feats, sigs, cal, 60, len(cal))
    # window = calendar days 60..99 -> A keeps only its last 40 rows
    assert len(bars["A"]) == 40
    assert len(kept["A"]) == 1
    assert kept["A"][0].bar_index == 10  # 70 remapped into the sliced frame
    assert bars["A"]["timestamp"].iloc[10] == a_ts.iloc[70]


def test_fold_slice_empty_window_returns_nothing():
    feats = {"A": _fold_frame(0, 10, "A")}
    cal = build_global_calendar(feats)
    bars, kept = slice_fold_by_calendar(feats, {"A": []}, cal, 5, 5)
    assert bars == {} and kept == {}
