"""PEAD strategy unit tests (cycle 28): event mapping, filters, risk gating.

Synthetic bars: a linear uptrend with one earnings announcement. The event bar
gets an explicit gap-up so every filter can be exercised in isolation.
"""

from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd
import pytest

from quantedge.core.config import default_config_dir
from quantedge.risk.engine import RiskContext, RiskEngine
from quantedge.strategies.config import load_strategy_config
from quantedge.strategies.pead import PeadStrategy

N = 260
EVENT_IDX = 210  # >= 200 so sma_200 is warm
TS = pd.date_range("2020-01-01", periods=N, freq="B", tz="UTC") + pd.Timedelta(hours=3, minutes=45)


def _announcements(announced_at) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "symbol": ["TEST"],
            "period_end": ["2020-06-30"],
            "announced_at": [pd.Timestamp(announced_at)],
        }
    )


def _bars(gap: float = 0.05, fade: bool = False, event_volume_mult: float = 3.0) -> pd.DataFrame:
    close = 100.0 + 0.5 * np.arange(N)
    op = np.concatenate([[close[0]], close[:-1]])
    high = close.copy()
    low = close - 1.0
    volume = np.full(N, 1_000_000.0)
    # event bar: gap up at the open, close above the prior bar's high (gap held)
    op[EVENT_IDX] = close[EVENT_IDX - 1] * (1.0 + gap)
    if fade:
        # gap and dump: close back below the prior bar's close/high
        close[EVENT_IDX] = close[EVENT_IDX - 1] * 0.99
        high[EVENT_IDX] = op[EVENT_IDX]
        low[EVENT_IDX] = close[EVENT_IDX] - 1.0
    else:
        close[EVENT_IDX] = op[EVENT_IDX] * 1.02
        high[EVENT_IDX] = close[EVENT_IDX]
        low[EVENT_IDX] = min(op[EVENT_IDX], close[EVENT_IDX]) - 1.0
    volume[EVENT_IDX] = 1_000_000.0 * event_volume_mult
    return pd.DataFrame(
        {
            "timestamp": TS,
            "symbol": "TEST",
            "open": op,
            "high": high,
            "low": low,
            "close": close,
            "volume": volume,
        }
    )


def _strategy(announced_at) -> PeadStrategy:
    # pre-open announcement (01:00 UTC < bar open 03:45 UTC) -> same-session event
    return PeadStrategy({"gap_up_min_pct": 0.02}, announcements=_announcements(announced_at))


def test_pead_config_disabled_by_default():
    cfg = load_strategy_config(default_config_dir(), "pead")
    assert cfg["enabled"] is False
    strat = PeadStrategy(cfg, announcements=None)
    assert strat.enabled is False
    assert strat.get_strategy_status()["enabled"] is False


def test_pead_generates_signal_on_held_gap():
    strat = _strategy(TS[EVENT_IDX] - pd.Timedelta(hours=6))
    feats = strat.generate_features(_bars())
    assert bool(feats.loc[EVENT_IDX, "pead_event"]) is True
    assert feats.loc[EVENT_IDX, "pead_gap"] == pytest.approx(0.05, abs=1e-6)
    assert feats.loc[EVENT_IDX, "pead_prior_high"] == pytest.approx(
        _bars()["close"][EVENT_IDX - 1]
    )

    signals, rejected = strat.generate_signal(feats)
    assert len(signals) == 1, [r.reason for r in rejected]
    sig = signals[0]
    assert sig.strategy_id == "pead"
    assert sig.direction == 1
    assert sig.bar_index == EVENT_IDX
    assert sig.stop_ref < sig.entry_ref < sig.target_ref
    assert sig.stop_ref == pytest.approx(sig.entry_ref * 0.94)
    assert sig.target_ref == pytest.approx(sig.entry_ref * (1 + 2.5 * 0.06))
    assert sig.expected_holding_bars == 7


def test_pead_announcement_during_session_moves_event_to_next_bar():
    # announced mid-session on bar D: the news cannot be in bar D's open/close
    strat = _strategy(TS[EVENT_IDX] + pd.Timedelta(hours=1))
    feats = strat.generate_features(_bars())
    assert not bool(feats.loc[EVENT_IDX, "pead_event"])  # no lookahead into bar D
    assert bool(feats.loc[EVENT_IDX + 1, "pead_event"])  # reflected in D+1


def test_pead_rejects_small_gap():
    strat = _strategy(TS[EVENT_IDX] - pd.Timedelta(hours=6))
    feats = strat.generate_features(_bars(gap=0.01))
    signals, rejected = strat.generate_signal(feats)
    assert signals == []
    assert any(r.reason == "gap_too_small" for r in rejected)


def test_pead_rejects_gap_that_fills_same_session():
    strat = _strategy(TS[EVENT_IDX] - pd.Timedelta(hours=6))
    feats = strat.generate_features(_bars(fade=True))
    signals, rejected = strat.generate_signal(feats)
    assert signals == []
    assert any(r.reason == "gap_not_held" for r in rejected)


def test_pead_rejects_low_volume():
    strat = _strategy(TS[EVENT_IDX] - pd.Timedelta(hours=6))
    feats = strat.generate_features(_bars(event_volume_mult=1.5))
    signals, rejected = strat.generate_signal(feats)
    assert signals == []
    assert any(r.reason == "volume_below_threshold" for r in rejected)


def test_pead_rejects_downtrend_filter():
    strat = _strategy(TS[EVENT_IDX] - pd.Timedelta(hours=6))
    feats = strat.generate_features(_bars())
    feats.loc[EVENT_IDX, "sma_200"] = feats.loc[EVENT_IDX, "close"] + 10.0
    signals, rejected = strat.generate_signal(feats)
    assert signals == []
    assert any(r.reason == "trend_filter_failed" for r in rejected)


def test_pead_blocked_by_risk_engine_without_research_override():
    strat = _strategy(TS[EVENT_IDX] - pd.Timedelta(hours=6))
    feats = strat.generate_features(_bars())
    signals, _ = strat.generate_signal(feats)
    assert len(signals) == 1
    ctx = RiskContext(
        timestamp=signals[0].timestamp,
        equity_inr=500_000.0,
        cash_inr=500_000.0,
        day_start_equity_inr=500_000.0,
        week_start_equity_inr=500_000.0,
        prev_close=float(feats["close"].iloc[EVENT_IDX - 1]),
    )
    engine = RiskEngine()
    blocked = engine.evaluate(signals[0], ctx)
    assert not blocked.approved and "strategy_disabled" in blocked.reasons
    # offline research override lifts only the enablement gate
    allowed = engine.evaluate(signals[0], dataclasses.replace(ctx, research_override=True))
    assert "strategy_disabled" not in allowed.reasons
