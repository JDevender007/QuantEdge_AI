"""Leakage property test: truncating future bars must not change earlier
feature values. If any feature secretly used future data (negative shift,
centered window, full-sample normalization), this test fails.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from quantedge.features.feature_pipeline import FEATURE_REGISTRY, build_features

IST = ZoneInfo("Asia/Kolkata")


def _series(n=300):
    rows = []
    for i in range(n):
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


def test_truncation_does_not_change_past_features():
    df = _series()
    bench = _series()
    vix = _series()
    vix["close"] = 15.0
    full = build_features(df, benchmark=bench, vix=vix)
    cut = 180
    truncated = build_features(
        df.iloc[:cut].copy(), benchmark=bench.iloc[:cut].copy(), vix=vix.iloc[:cut].copy()
    )

    feature_cols = [s.name for s in FEATURE_REGISTRY]
    for col in feature_cols:
        expected = full[col].iloc[:cut].to_numpy(dtype=float)
        actual = truncated[col].to_numpy(dtype=float)
        # assert_allclose with equal_nan: warmup NaN positions must also match
        try:
            np.testing.assert_allclose(actual, expected, rtol=1e-10, atol=1e-10, equal_nan=True)
        except AssertionError as exc:
            pytest.fail(f"Lookahead suspected: {col} changed when future bars were removed.\n{exc}")
