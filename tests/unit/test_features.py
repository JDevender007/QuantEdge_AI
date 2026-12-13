"""Feature correctness against hand calculations on deterministic series."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from quantedge.features.feature_pipeline import FEATURE_REGISTRY, MARKET_FEATURES, build_features
from quantedge.features.technical_features import ema, rsi

IST = ZoneInfo("Asia/Kolkata")


def _series(n=300, mode="mixed"):
    rows = []
    close = 100.0
    for i in range(n):
        if mode == "up":
            close = 100.0 + i
        elif mode == "down":
            close = 400.0 - i
        elif mode == "constant":
            close = 100.0
        else:
            close = 100.0 * np.exp(0.001 * i + 0.02 * np.sin(i / 7.0)) + (i % 5)
        rows.append(
            {
                "timestamp": (
                    datetime(2026, 1, 5, 9, 15, tzinfo=IST) + timedelta(days=i)
                ).astimezone(UTC),
                "exchange": "NSE",
                "symbol": "TEST",
                "data_frequency": "1d",
                "open": close - 0.5,
                "high": close + 1.0,
                "low": close - 1.0,
                "close": float(close),
                "adj_close": float(close),
                "volume": 1000 + 37 * (i % 11),
            }
        )
    return pd.DataFrame(rows)


def test_sma_and_logret_hand_values():
    df = _series()
    out = build_features(df)
    expected_sma20 = df["close"].iloc[:20].mean()
    assert out["sma_20"].iloc[19] == pytest.approx(expected_sma20)
    expected_lr1 = np.log(df["close"].iloc[10] / df["close"].iloc[9])
    assert out["log_ret_1"].iloc[10] == pytest.approx(expected_lr1)
    expected_gap = df["open"].iloc[10] / df["close"].iloc[9] - 1
    assert out["gap_1"].iloc[10] == pytest.approx(expected_gap)


def test_wick_and_body_bounds():
    out = build_features(_series())
    for col in ("upper_wick_ratio", "lower_wick_ratio"):
        vals = out[col].dropna()
        assert vals.between(0, 1).all()
    assert out["body_ratio"].dropna().between(-1, 1).all()


def test_rsi_extremes():
    up = _series(60, "up")
    down = _series(60, "down")
    assert rsi(up["close"]).iloc[-1] == pytest.approx(100.0)
    assert rsi(down["close"]).iloc[-1] == pytest.approx(0.0)


def test_ema_manual_iteration():
    s = pd.Series([10.0, 11.0, 12.0, 13.0])
    alpha = 2 / (3 + 1)
    manual = [10.0]
    for v in [11.0, 12.0, 13.0]:
        manual.append(alpha * v + (1 - alpha) * manual[-1])
    result = ema(s, 3, min_periods=1).tolist()
    assert result == pytest.approx(manual)


def test_atr_on_constructed_series():
    # close rises by 1, high=close+1, low=close-1 => true range = 2 every bar
    out = build_features(_series(60, "up"))
    assert out["atr_14"].iloc[-5:].tolist() == pytest.approx([2.0] * 5, abs=1e-9)


def test_macd_zero_on_constant_price():
    out = build_features(_series(80, "constant"))
    assert out["macd"].iloc[-1] == pytest.approx(0.0, abs=1e-9)
    assert out["macd_hist"].iloc[-1] == pytest.approx(0.0, abs=1e-9)


def test_session_vwap_resets_daily():
    rows = []
    base = datetime(2026, 1, 5, tzinfo=IST)
    specs = [
        (0, 10, 11, 9, 10, 100),
        (0, 12, 13, 11, 12, 300),  # same IST day, later bar
        (1, 20, 21, 19, 20, 100),  # next day
    ]
    for day_off, o, h, lo, c, v in specs:
        rows.append(
            {
                "timestamp": (base + timedelta(days=day_off, hours=1)).astimezone(UTC),
                "exchange": "NSE",
                "symbol": "TEST",
                "data_frequency": "5m",
                "open": o,
                "high": h,
                "low": lo,
                "close": c,
                "adj_close": c,
                "volume": v,
            }
        )
    rows[1]["timestamp"] = (base + timedelta(hours=2)).astimezone(UTC)
    df = pd.DataFrame(rows)
    out = build_features(df, frequency="5m")
    # day1: typicals 10,12 -> vwap2=(10*100+12*300)/400=11.5 ; day2 resets to 20
    assert out["vwap_session"].iloc[1] == pytest.approx(11.5)
    assert out["vwap_session"].iloc[2] == pytest.approx(20.0)


def test_registry_matches_output_columns():
    df = _series()
    bench = _series().rename(columns={"close": "close"})  # same closes shape as benchmark
    bench["symbol"] = "^NSEI"
    vix = _series()
    vix["close"] = 15.0
    with_bench = build_features(df, benchmark=bench, vix=vix)
    assert with_bench["india_vix"].iloc[-1] == pytest.approx(15.0)
    registry_names = {s.name for s in FEATURE_REGISTRY}
    produced = {c for c in with_bench.columns if c in registry_names}
    assert produced == registry_names
    without = build_features(df)
    produced_wo = {c for c in without.columns if c in registry_names}
    assert produced_wo == registry_names - MARKET_FEATURES


def test_adj_log_ret_split_safe():
    # 2:1 split on day 3: raw close halves, adjusted close is flat.
    df = _series(30)
    df.loc[2:, "close"] = df.loc[2:, "close"] / 2
    df.loc[2:, "open"] = df.loc[2:, "open"] / 2
    df.loc[2:, "high"] = df.loc[2:, "high"] / 2
    df.loc[2:, "low"] = df.loc[2:, "low"] / 2
    # adj_close stays as the original (pre-split) series in _series
    out = build_features(df)
    # adjusted return equals the original (pre-split) series' return that day
    expected_adj = float(np.log(df["adj_close"].iloc[2] / df["adj_close"].iloc[1]))
    assert out["adj_log_ret_1"].iloc[2] == pytest.approx(expected_adj, abs=1e-9)
    # v4: indicators/returns are computed on the adjusted series, so the
    # plain log_ret is split-safe too; passthrough close stays RAW (halved).
    assert out["log_ret_1"].iloc[2] == pytest.approx(expected_adj, abs=1e-9)
    assert out["close"].iloc[2] == pytest.approx(df["close"].iloc[2])


def test_v4_indicators_on_adjusted_series_passthrough_raw():
    df = _series(80)
    adj_original = df["adj_close"].copy()
    df.loc[40:, ["open", "high", "low", "close"]] /= 2  # 2:1 split at bar 40
    out = build_features(df)
    # passthrough close is RAW (halved), sma_20 is on ADJUSTED series
    assert out["close"].iloc[50] == pytest.approx(df["close"].iloc[50])
    expected_sma = adj_original.iloc[31:51].mean()
    assert out["sma_20"].iloc[50] == pytest.approx(expected_sma)


def test_benchmark_features_values():
    df = _series(120, "up")
    bench = _series(120, "up")
    bench["close"] = bench["close"] * 2  # scaled benchmark: same returns
    out = build_features(df, benchmark=bench)
    assert out["excess_log_ret_1"].iloc[-1] == pytest.approx(0.0, abs=1e-9)
    assert out["rolling_beta_60"].iloc[-1] == pytest.approx(1.0, abs=1e-6)
    assert out["rolling_corr_60"].iloc[-1] == pytest.approx(1.0, abs=1e-6)
