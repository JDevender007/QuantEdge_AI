"""Stress scenarios (Phase 10): gaps, missing bars, volatility, kill switch."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd

from quantedge.backtesting.cost_model import CostConfig
from quantedge.backtesting.engine import EventDrivenBacktester
from quantedge.backtesting.portfolio_simulator import Portfolio
from quantedge.risk.engine import RiskContext, RiskEngine
from quantedge.strategies.base import Signal

TS0 = datetime(2026, 1, 5, tzinfo=UTC)


def _sig(idx=0):
    return Signal(
        strategy_id="swing",
        symbol="TEST",
        timestamp=TS0,
        direction=1,
        entry_ref=100.0,
        stop_ref=96.0,
        target_ref=108.0,
        expected_holding_bars=10,
        estimated_risk_pct=0.04,
        expected_return_pct=0.08,
        confidence=0.7,
        bar_index=idx,
    )


def _run(bars):
    bt = EventDrivenBacktester(
        bars_by_symbol={"TEST": bars},
        signals_by_symbol={"TEST": [_sig()]},
        risk_engine=RiskEngine(),
        portfolio=Portfolio(100_000.0),
        cost_config=CostConfig(),
        mode="delivery",
        trailing_start_r=None,
    )
    return bt.run()


def test_gap_down_through_stop_fills_at_open_not_stop():
    bars = pd.DataFrame(
        [
            {
                "timestamp": TS0 + timedelta(days=i),
                "open": o,
                "high": h,
                "low": lo,
                "close": c,
                "volume": 100_000,
            }
            for i, (o, h, lo, c) in enumerate(
                [(100, 101, 99, 100), (100, 102, 98, 100), (70, 75, 65, 72), (72, 73, 71, 72)]
            )
        ]
    )
    out = _run(bars)
    assert out["trades"][0]["exit_price"] == 70.0
    assert out["trades"][0]["pnl_inr"] < 0


def test_missing_bars_do_not_crash_engine():
    # only 3 bars, with a 10-day calendar gap in the middle
    bars = pd.DataFrame(
        [
            {
                "timestamp": TS0,
                "open": 100,
                "high": 101,
                "low": 99,
                "close": 100,
                "volume": 100_000,
            },
            {
                "timestamp": TS0 + timedelta(days=10),
                "open": 100,
                "high": 102,
                "low": 99,
                "close": 101,
                "volume": 100_000,
            },
            {
                "timestamp": TS0 + timedelta(days=11),
                "open": 101,
                "high": 109,
                "low": 100,
                "close": 108,
                "volume": 100_000,
            },
        ]
    )
    out = _run(bars)
    assert len(out["trades"]) == 1
    assert np.isfinite(out["trades"][0]["pnl_inr"])


def test_extreme_volatility_sequence_completes():
    rng = np.random.default_rng(1)
    rows = []
    price = 100.0
    for i in range(60):
        price *= float(np.exp(rng.normal(0, 0.08)))
        rows.append(
            {
                "timestamp": TS0 + timedelta(days=i),
                "open": price,
                "high": price * 1.05,
                "low": price * 0.95,
                "close": price,
                "volume": 50_000,
            }
        )
    out = _run(pd.DataFrame(rows))
    eq = out["equity_curve"]
    assert np.isfinite(eq["equity_inr"]).all()
    assert eq["equity_inr"].min() > 0


def test_drawdown_kill_switch_stress():
    engine = RiskEngine()
    sig = _sig()
    ctx0 = RiskContext(
        timestamp=TS0,
        equity_inr=100_000.0,
        cash_inr=100_000.0,
        day_start_equity_inr=100_000.0,
        week_start_equity_inr=100_000.0,
    )
    assert engine.evaluate(sig, ctx0).approved
    engine.record_equity(100_000.0)
    engine.record_equity(93_000.0)  # -7% peak-to-trough
    assert engine.kill_switch.active
    ctx1 = RiskContext(
        timestamp=TS0 + timedelta(days=1),
        equity_inr=93_000.0,
        cash_inr=93_000.0,
        day_start_equity_inr=100_000.0,
        week_start_equity_inr=100_000.0,
    )
    assert not engine.evaluate(sig, ctx1).approved
