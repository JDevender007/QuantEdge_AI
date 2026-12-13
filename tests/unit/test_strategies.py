"""Phase 9 strategy tests on synthetic frames (rule/simulator logic)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from quantedge.core.exceptions import DataQualityError
from quantedge.strategies.base import Signal
from quantedge.strategies.config import load_strategy_config
from quantedge.strategies.evaluation import simulate_daily_trades, simulate_intraday_trades
from quantedge.strategies.intraday import IntradayStrategy
from quantedge.strategies.positional import PositionalStrategy
from quantedge.strategies.scalping import DISABLED_REASON, ScalpingStrategy
from quantedge.strategies.selector import select_strategy
from quantedge.strategies.swing import SwingStrategy

IST = ZoneInfo("Asia/Kolkata")


def _swing_row(**over):
    row = {
        "timestamp": datetime(2026, 1, 5, tzinfo=UTC),
        "symbol": "TEST",
        "close": 110.0,
        "low": 105.0,
        "ema_50": 100.0,
        "ema_20": 106.0,
        "momentum_20": 0.05,
        "rsi_14": 60.0,
        "atr_14": 2.0,
        "atr_pct_14": 0.018,
    }
    row.update(over)
    return row


def test_swing_signal_accept_and_reject():
    strat = SwingStrategy({"enabled": True, "atr_stop_mult": 2.0, "reward_risk": 2.0})
    df = pd.DataFrame(
        [_swing_row(), _swing_row(momentum_20=-0.05, timestamp=datetime(2026, 1, 6, tzinfo=UTC))]
    )
    signals, rejected = strat.generate_signal(df)
    assert len(signals) == 1
    s = signals[0]
    assert (
        s.direction == 1
        and s.stop_ref == pytest.approx(106.0)
        and s.target_ref == pytest.approx(118.0)
    )
    assert s.estimated_risk_pct == pytest.approx(4 / 110)
    assert len(rejected) == 1 and "momentum_20_below_min" in rejected[0].reason
    # sizing helper: floor(20000*0.0025 / 4) = 12
    assert strat.calculate_position_size(s, equity=20_000, risk_fraction=0.0025) == 12


def test_signal_ordering_validation():
    with pytest.raises(DataQualityError):
        Signal(
            strategy_id="x",
            symbol="T",
            timestamp=datetime.now(UTC),
            direction=1,
            entry_ref=100.0,
            stop_ref=110.0,
            target_ref=120.0,
            expected_holding_bars=5,
            estimated_risk_pct=0.1,
            expected_return_pct=0.2,
            confidence=0.5,
        )


def _daily_bars(prices):
    rows = []
    for i, c in enumerate(prices):
        rows.append(
            {
                "timestamp": datetime(2026, 1, 5, tzinfo=UTC) + timedelta(days=i),
                "open": c,
                "high": c + 1,
                "low": c - 1,
                "close": c,
                "atr_14": 2.0,
            }
        )
    return pd.DataFrame(rows)


def _sig(entry_idx, entry, stop, target, max_hold=10):
    return Signal(
        strategy_id="swing",
        symbol="TEST",
        timestamp=datetime(2026, 1, 5, tzinfo=UTC),
        direction=1,
        entry_ref=entry,
        stop_ref=stop,
        target_ref=target,
        expected_holding_bars=max_hold,
        estimated_risk_pct=0.04,
        expected_return_pct=0.08,
        confidence=0.6,
        bar_index=entry_idx,
    )


def test_simulate_daily_take_profit_and_stop_first():
    # signal at idx0 (close 100) -> entry idx1 open 100; rises to target 108
    bars = _daily_bars([100, 100, 104, 109, 100])
    trades = simulate_daily_trades(
        bars, [_sig(0, 100, 96, 108)], cost_per_side=0.001, trailing_start_r=None
    )
    assert len(trades) == 1
    assert trades[0]["exit_reason"] == "TAKE_PROFIT"
    assert trades[0]["entry_price"] == 100
    assert trades[0]["net_return_pct"] == pytest.approx(0.08 - 0.002)
    # ambiguous bar: low breaks stop and high breaks target same bar -> stop first
    bars2 = _daily_bars([100, 100, 100, 100])
    bars2.loc[2, "high"] = 120
    bars2.loc[2, "low"] = 90
    trades2 = simulate_daily_trades(
        bars2, [_sig(0, 100, 96, 108)], cost_per_side=0.0, trailing_start_r=None
    )
    assert trades2[0]["exit_reason"] == "STOP_LOSS"
    assert trades2[0]["exit_price"] == 96


def test_intraday_orb_signal_and_forced_exit():
    rows = []
    day = datetime(2026, 1, 5, 9, 15, tzinfo=IST)
    # OR bars 09:15-09:40, then breakout bars
    # bars 0..5 = opening range 09:15-09:45 (OR high 103); bar 6 breaks out
    prices = [
        (100, 101, 99, 100, 1000),
        (100, 102, 100, 101, 1000),
        (101, 102, 100, 101, 1200),
        (101, 103, 101, 102, 1500),
        (102, 103, 101, 102, 2000),
        (102, 102, 100, 101, 1200),
        (102, 105, 102, 104, 2500),  # first post-OR bar: close 104 > OR high 103
        (104, 104, 103, 103, 1000),
    ]
    # 20 warmup bars on the prior session so 20-bar rolling features exist
    prev_day = datetime(2026, 1, 2, 9, 15, tzinfo=IST)
    for i in range(20):
        rows.append(
            {
                "timestamp": (prev_day + timedelta(minutes=5 * i)).astimezone(UTC),
                "symbol": "TEST",
                "exchange": "NSE",
                "data_frequency": "5m",
                "open": 99,
                "high": 100,
                "low": 98,
                "close": 99,
                "volume": 1000,
                "adj_close": 99,
                "turnover": None,
                "vwap": None,
                "instrument_token": None,
                "data_source": "fixture",
                "ingestion_timestamp": datetime(2026, 1, 6, tzinfo=UTC),
            }
        )
    for i, (o, h, lo, c, v) in enumerate(prices):
        rows.append(
            {
                "timestamp": (day + timedelta(minutes=5 * i)).astimezone(UTC),
                "symbol": "TEST",
                "exchange": "NSE",
                "data_frequency": "5m",
                "open": o,
                "high": h,
                "low": lo,
                "close": c,
                "volume": v,
                "adj_close": c,
                "turnover": None,
                "vwap": None,
                "instrument_token": None,
                "data_source": "fixture",
                "ingestion_timestamp": datetime(2026, 1, 6, tzinfo=UTC),
            }
        )
    bars = pd.DataFrame(rows)
    strat = IntradayStrategy(
        {
            "enabled": True,
            "opening_range_minutes": 30,
            "entry_cutoff": "14:30",
            "relative_volume_min": 0.5,
        }
    )
    feats = strat.generate_features(bars)
    signals, _rej = strat.generate_signal(feats)
    assert len(signals) == 1
    assert signals[0].bar_index == 26  # 20 warmup + first completed post-OR bar (offset 6)
    trades = simulate_intraday_trades(feats, signals, cost_per_side=0.0, forced_exit="15:15")
    assert trades and trades[0]["entry_price"] == 104  # next bar open


def test_prototype_trailing_stop_uses_raw_scale_atr():
    # adj_close = 2x raw; atr_14=4 (adjusted scale) -> raw ATR 2.0.
    # After bar1 close 105 (>= entry100 + 1R on risk 4), stop trails to
    # max(96, 105 - 2*2.0) = 101; bar2 low 100 triggers it.
    bars = _daily_bars([100, 100, 102, 100])
    bars["close"].iloc[1] = 105
    bars["high"].iloc[1] = 106
    bars["adj_close"] = bars["close"] * 2
    bars["atr_14"] = 4.0
    trades = simulate_daily_trades(
        bars,
        [_sig(0, 100, 96, 120)],
        cost_per_side=0.0,
        trailing_start_r=1.0,
        trailing_atr_mult=2.0,
    )
    assert trades[0]["exit_reason"] == "STOP_LOSS"
    assert trades[0]["exit_price"] == pytest.approx(101.0)


def test_positional_disabled_by_default_config():
    from quantedge.core.config import default_config_dir

    cfg = load_strategy_config(default_config_dir(), "positional")
    strat = PositionalStrategy(cfg)
    assert strat.enabled is False
    assert strat.get_strategy_status()["enabled"] is False


def test_scalping_hard_disabled():
    strat = ScalpingStrategy({"enabled": True})
    assert strat.enabled is False
    df = pd.DataFrame([{"timestamp": datetime.now(UTC), "symbol": "TEST"}])
    signals, rejected = strat.generate_signal(df)
    assert signals == []
    assert rejected[0].reason == DISABLED_REASON
    strat.initialize({"enabled": True})
    assert strat.enabled is False


def test_selector_rules():
    bear = select_strategy(
        regime="BEAR_TREND",
        realized_vol_20=0.008,
        data_fresh=True,
        enabled={"swing": True, "intraday": True, "positional": False},
        intraday_session_open=False,
    )
    assert bear.strategy_id is None
    stale = select_strategy(
        regime="BULL_TREND", realized_vol_20=0.008, data_fresh=False, enabled={"swing": True}
    )
    assert stale.strategy_id is None and "stale" in stale.reason
    bull = select_strategy(
        regime="BULL_TREND", realized_vol_20=0.008, data_fresh=True, enabled={"swing": True}
    )
    assert bull.strategy_id == "swing" and bull.allocation_factor == 1.0
    hivol = select_strategy(
        regime="SIDEWAYS",
        realized_vol_20=0.05,
        data_fresh=True,
        enabled={"swing": True, "intraday": True},
        intraday_session_open=True,
    )
    assert hivol.strategy_id == "swing" and hivol.allocation_factor == 0.5
