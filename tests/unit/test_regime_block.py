"""H1 regime-block tests: causal labels + entry-signal filter (cycle 32).

Kill criteria for H1 live in docs/regime_diagnostic_20261217.md §5; these
tests pin the mechanism: labels must be fit on strictly-past data, and the
filter must block only on positive evidence (unlabeled days are never
blocked).
"""

from __future__ import annotations

import pandas as pd
import pytest

from quantedge.backtesting.runner import block_signals_by_regime
from quantedge.regimes.causal import DEFAULT_MIN_HISTORY, causal_rule_labels, validate_block
from quantedge.strategies.base import Signal


def _frame(vols, trends):
    n = len(vols)
    return pd.DataFrame(
        {
            "timestamp": pd.date_range("2020-01-01", periods=n, freq="D", tz="UTC"),
            "realized_vol_20": vols,
            "trend_dist_sma50": trends,
        }
    )


def _sig(ts) -> Signal:
    return Signal(
        strategy_id="positional",
        symbol="TEST",
        timestamp=ts,
        direction=1,
        entry_ref=100.0,
        stop_ref=96.0,
        target_ref=108.0,
        expected_holding_bars=20,
        estimated_risk_pct=0.02,
        expected_return_pct=0.06,
        confidence=0.7,
        bar_index=0,
    )


def test_min_history_yields_no_label():
    df = _frame([0.01] * 10, [0.0] * 10)
    labels = causal_rule_labels(df, min_history=5)
    assert labels.iloc[:5].isna().all(), "days without enough past data must be unlabeled"
    assert labels.iloc[5:].notna().all()


def test_default_min_history_is_one_year():
    assert DEFAULT_MIN_HISTORY == 252


def test_labels_are_point_in_time():
    """Changing the FUTURE must never change the past labels."""
    n = 120
    base_vol = [0.01 + 0.005 * ((i % 4) - 1.5) / 1.5 for i in range(n)]
    base_trend = [0.01 * ((i % 6) - 3) for i in range(n)]
    calm_future = base_vol + [0.01] * 30
    storm_future = base_vol + [0.08] * 30
    trends = base_trend + [0.0] * 30

    a = causal_rule_labels(_frame(calm_future, trends), min_history=20)
    b = causal_rule_labels(_frame(storm_future, trends), min_history=20)
    pd.testing.assert_series_equal(a.iloc[:n], b.iloc[:n])


def test_rule_branches():
    """Mid-vol + flat trend => SIDEWAYS; strong trend => BULL/BEAR."""
    vols = [0.01, 0.02, 0.03, 0.04] + [0.025] * 4
    trends = [0.0, 0.0, 0.0, 0.0] + [0.05, -0.05, 0.0, 0.0]
    labels = causal_rule_labels(_frame(vols, trends), min_history=4).tolist()
    assert labels[:4] == [None] * 4
    assert labels[4] == "BULL_TREND"
    assert labels[5] == "BEAR_TREND"
    assert labels[6] == "SIDEWAYS"
    assert labels[7] == "SIDEWAYS"


def test_nan_vol_gets_no_label():
    vols = [0.01, 0.02, 0.03, 0.04, float("nan")]
    labels = causal_rule_labels(_frame(vols, [0.0] * 5), min_history=4)
    assert labels.iloc[4] is None, "missing data must not become a blockable label"


def test_validate_block_rejects_typo():
    validate_block(["SIDEWAYS"])
    with pytest.raises(ValueError, match="unknown regime label"):
        validate_block(["SIDEWAY"])


def _label_map(sessions: dict[str, str]) -> dict[pd.Timestamp, str]:
    return {pd.Timestamp(d): lab for d, lab in sessions.items()}


def test_blocker_drops_only_blocked_sessions():
    m = _label_map(
        {
            "2026-01-05": "SIDEWAYS",
            "2026-01-06": "BULL_TREND",
            "2026-01-07": "LOW_VOLATILITY",
        }
    )
    signals = [
        _sig(pd.Timestamp("2026-01-05 04:00:00+00:00")),  # blocked session
        _sig(pd.Timestamp("2026-01-06 04:00:00+00:00")),  # allowed session
        _sig(pd.Timestamp("2026-01-07 04:00:00+00:00")),  # not in block list
        _sig(pd.Timestamp("2026-01-08 04:00:00+00:00")),  # session absent -> kept
    ]
    kept, dropped = block_signals_by_regime(signals, m, ["SIDEWAYS"])
    assert dropped == 1
    assert len(kept) == 3
    assert kept[0].timestamp == pd.Timestamp("2026-01-06 04:00:00+00:00")


def test_blocker_keeps_unlabeled_sessions():
    """A filter blocks only on positive evidence: None labels never block."""
    m = _label_map({"2026-01-05": "SIDEWAYS"})
    signals = [_sig(pd.Timestamp("2020-06-01 04:00:00+00:00"))]  # no label
    kept, dropped = block_signals_by_regime(signals, m, ["SIDEWAYS"])
    assert dropped == 0 and len(kept) == 1


def test_blocker_accepts_ist_intraday_stamps():
    """Session-date keying resolves IST intraday stamps to the same day."""
    m = _label_map({"2026-01-05": "SIDEWAYS"})
    ist = pd.Timestamp("2026-01-05 09:45:00+05:30")
    kept, dropped = block_signals_by_regime([_sig(ist)], m, ["SIDEWAYS"])
    assert dropped == 1 and kept == []
