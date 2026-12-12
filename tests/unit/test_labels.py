"""Label generation correctness (hand-computed expectations)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from quantedge.core.exceptions import DataQualityError
from quantedge.labels.config import LabelConfig, TripleBarrierConfig
from quantedge.labels.generation import generate_labels, triple_barrier_labels
from quantedge.labels.pipeline import attach_labels
from quantedge.labels.validation import overlap_report, validate_labels

IST = ZoneInfo("Asia/Kolkata")


def _bars(closes, highs=None, lows=None):
    n = len(closes)
    highs = highs or [c * 1.001 for c in closes]
    lows = lows or [c * 0.999 for c in closes]
    return pd.DataFrame(
        {
            "timestamp": [
                (datetime(2026, 1, 5, 9, 15, tzinfo=IST) + timedelta(days=i)).astimezone(UTC)
                for i in range(n)
            ],
            "exchange": "NSE",
            "symbol": "TEST",
            "data_frequency": "1d",
            "open": closes,
            "high": highs,
            "low": lows,
            "close": closes,
            "adj_close": closes,
            "volume": [1000] * n,
            "instrument_token": None,
            "turnover": None,
            "vwap": None,
            "data_source": "stub",
            "ingestion_timestamp": datetime(2026, 1, 12, tzinfo=UTC),
        }
    )


def _cfg(**kw):
    base = dict(
        horizons=[1, 2],
        base_threshold_pct=0.02,
        vol_multiplier=0.0,
        vol_lookback=2,
        vol_horizon=3,
        triple_barrier=TripleBarrierConfig(
            take_profit_pct=0.05, stop_loss_pct=0.03, max_holding_bars=3
        ),
    )
    base.update(kw)
    return LabelConfig(**base)


def test_future_returns_hand_values():
    labels = generate_labels(_bars([100.0, 110.0, 99.0, 132.0]), _cfg())
    assert labels["future_return_1"].iloc[0] == pytest.approx(0.10)
    assert labels["future_return_1"].iloc[1] == pytest.approx(-0.10)
    assert labels["future_return_2"].iloc[0] == pytest.approx(-0.01)
    assert labels["future_return_2"].iloc[1] == pytest.approx(0.20)
    # tails are NaN, never fabricated
    assert np.isnan(labels["future_return_1"].iloc[3])
    assert np.isnan(labels["future_return_2"].iloc[2])


def test_direction_with_fixed_threshold():
    labels = generate_labels(_bars([100.0, 110.0, 99.0, 132.0, 132.0]), _cfg())
    # threshold 0.02 once vol window (2) is available (index>=2)
    # idx2: future_return_1 = 132/99-1 = +33% -> long(1)
    assert labels["direction_1"].iloc[2] == 1
    # idx3: 132/132-1 = 0 -> neutral(0)
    assert labels["direction_1"].iloc[3] == 0


def test_direction_threshold_uses_volatility():
    zigzag = [100.0, 110.0, 99.0, 115.0, 95.0, 120.0, 100.0, 125.0]
    labels = generate_labels(_bars(zigzag), _cfg(base_threshold_pct=0.001, vol_multiplier=1.0))
    # threshold must exceed the tiny base once realized vol is known
    assert labels["direction_threshold"].iloc[-2] > 0.001
    assert labels["direction_threshold"].isna().iloc[:2].all()


def test_future_realized_vol_constant_returns():
    closes = [100.0 * (1.01**i) for i in range(8)]  # every log return = log(1.01)
    labels = generate_labels(_bars(closes), _cfg())
    assert labels["future_realized_vol_3"].iloc[0] == pytest.approx(0.0, abs=1e-12)


def test_triple_barrier_take_profit():
    cfg = _cfg()
    high = np.array([100.0, 102.0, 106.0, 101.0])
    low = np.array([100.0, 101.0, 101.0, 100.0])
    close = np.array([100.0, 102.0, 105.0, 101.0])
    label, bars, ret, reason = triple_barrier_labels(high, low, close, cfg)
    assert label[0] == 1 and bars[0] == 2 and ret[0] == pytest.approx(0.05)
    assert reason[0] == "TAKE_PROFIT"


def test_triple_barrier_stop_loss_and_ambiguous():
    cfg = _cfg()
    close = np.array([100.0, 101.0, 101.0, 101.0])
    # stop only
    label, _, ret, reason = triple_barrier_labels(
        np.array([100.0, 102.0, 101.0, 101.0]), np.array([100.0, 96.0, 101.0, 101.0]), close, cfg
    )
    assert label[0] == -1 and ret[0] == pytest.approx(-0.03) and reason[0] == "STOP_LOSS"
    # both barriers in same bar -> conservative stop
    label, _, _, reason = triple_barrier_labels(
        np.array([100.0, 106.0, 101.0, 101.0]), np.array([100.0, 96.0, 101.0, 101.0]), close, cfg
    )
    assert label[0] == -1 and reason[0] == "STOP_LOSS_AMBIGUOUS"


def test_triple_barrier_timeout_and_insufficient():
    cfg = _cfg()
    close = np.array([100.0, 101.0, 102.0, 103.0, 104.0, 105.0])
    label, bars, ret, reason = triple_barrier_labels(close + 0.5, close - 0.5, close, cfg)
    # t=0: window of 3 fully observed, no touch (105 not reached: high[3]=103.5<105, low>97)
    assert label[0] == 0 and bars[0] == 3 and ret[0] == pytest.approx(0.03)
    assert reason[0] == "TIMEOUT"
    # last bar and rows without full window are insufficient, not timeout
    assert np.isnan(label[-1]) and reason[-1] == "INSUFFICIENT_FUTURE"
    assert np.isnan(label[-2]) and reason[-2] == "INSUFFICIENT_FUTURE"


def test_duplicate_timestamps_rejected():
    bars = _bars([100.0, 101.0, 102.0])
    bars.loc[1, "timestamp"] = bars.loc[0, "timestamp"]
    with pytest.raises(DataQualityError, match="duplicate"):
        generate_labels(bars, _cfg())


def test_validation_catches_tampered_label():
    bars = _bars([100.0, 102.0, 101.0, 105.0, 104.0, 108.0, 107.0, 110.0])
    cfg = _cfg()
    labels = generate_labels(bars, cfg)
    assert validate_labels(bars, labels, cfg)["status"] == "pass"
    tampered = labels.copy()
    tampered.loc[2, "future_return_1"] = 9.99
    report = validate_labels(bars, tampered, cfg)
    assert report["status"] == "critical_fail"


def test_overlap_report_horizon():
    idx = np.arange(20, dtype=float)
    ends = idx + 5
    rep = overlap_report(idx, ends)
    assert rep["overlapping_pair_frac"] == pytest.approx(1.0)
    assert rep["mean_overlap_bars"] == pytest.approx(5.0)


def test_attach_labels_one_to_one():
    bars = _bars([100.0, 102.0, 101.0, 105.0, 104.0, 108.0])
    labels = generate_labels(bars, _cfg())
    features = bars[["timestamp", "symbol", "close"]].copy()
    merged = attach_labels(features, labels)
    assert len(merged) == len(bars)
    assert "entry_close" in merged.columns
    bad = features.copy()
    bad.loc[0, "timestamp"] = bad.loc[0, "timestamp"] + timedelta(days=30)
    with pytest.raises(DataQualityError):
        attach_labels(bad, labels)
