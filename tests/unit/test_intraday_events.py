"""Cycle 26 Phase 2: intraday event harness - execution invariants on synthetic bars."""

from __future__ import annotations

from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from quantedge.backtesting.cost_model import CostConfig
from quantedge.research.intraday_events import (
    FORCED_EXIT,
    session_features,
    simulate_entries,
)

IST = ZoneInfo("Asia/Kolkata")


def _day_bars(day: str = "2026-12-01", n: int = 75, base: float = 100.0) -> pd.DataFrame:
    start = pd.Timestamp(f"{day} 09:15", tz=IST)
    ts = pd.date_range(start, periods=n, freq="5min").tz_convert("UTC")
    close = base + np.arange(n) * 0.01
    return pd.DataFrame(
        {
            "timestamp": ts,
            "symbol": "TEST",
            "open": close,
            "high": close + 0.10,
            "low": close - 0.10,
            "close": close,
            "volume": np.linspace(10_000, 20_000, n),
        }
    )


def _features(bars: pd.DataFrame) -> pd.DataFrame:
    feats = session_features(bars)
    feats["symbol"] = "TEST"
    return feats


def _entry(feats: pd.DataFrame, idx: int, side: int = 1) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "timestamp": feats.iloc[idx]["timestamp"],
                "symbol": "TEST",
                "side": side,
                "reason": "test",
            }
        ]
    )


def test_entry_executes_on_the_next_bar_open():
    bars = _day_bars()
    feats = _features(bars)
    cfg = CostConfig()
    trades = simulate_entries(_entry(feats, 20), {"TEST": bars}, {"TEST": feats}, cfg)
    assert len(trades) == 1
    trade = trades.iloc[0]
    assert trade["entry_ts"] == feats.iloc[21]["timestamp"]
    assert trade["signal_ts"] == feats.iloc[20]["timestamp"]
    # filled at next open plus the adverse slippage/spread adjustment
    expected = float(feats.iloc[21]["open"]) * (
        1 + (cfg.slippage_bps_per_side + cfg.half_spread_bps) / 1e4
    )
    assert trade["entry_price"] == pytest.approx(expected)


def test_stop_wins_over_target_within_one_bar():
    bars = _day_bars()
    feats = _features(bars)
    idx = 20
    entry_idx = idx + 1
    # one bar that spans both levels: low below stop, high above target
    bars.loc[entry_idx + 2, "low"] = 1.0
    bars.loc[entry_idx + 2, "high"] = 10_000.0
    feats = _features(bars)
    trades = simulate_entries(_entry(feats, idx), {"TEST": bars}, {"TEST": feats}, CostConfig())
    assert trades.iloc[0]["exit_reason"] == "STOP"


def test_forced_exit_at_session_time():
    bars = _day_bars()
    feats = _features(bars)
    trades = simulate_entries(_entry(feats, 20), {"TEST": bars}, {"TEST": feats}, CostConfig())
    trade = trades.iloc[0]
    assert trade["exit_reason"] == "FORCED"
    assert feats.loc[feats["timestamp"] == trade["exit_ts"], "ist_time"].iloc[0] >= FORCED_EXIT


def test_no_entry_across_sessions():
    bars = _day_bars()
    feats = _features(bars)
    trades = simulate_entries(
        _entry(feats, len(feats) - 1), {"TEST": bars}, {"TEST": feats}, CostConfig()
    )
    assert trades.empty


def test_costs_are_positive_and_reduce_pnl():
    bars = _day_bars()
    feats = _features(bars)
    trades = simulate_entries(_entry(feats, 20), {"TEST": bars}, {"TEST": feats}, CostConfig())
    trade = trades.iloc[0]
    assert trade["costs_inr"] > 0
    assert trade["net_inr"] == pytest.approx(trade["gross_inr"] - trade["costs_inr"])
    assert trade["net_bps"] < trade["gross_inr"] / (trade["qty"] * trade["entry_price"]) * 1e4
