"""Label leakage property: a label at t must depend only on bars in
(t, t+horizon]. Truncating the input after that window must not change
the label; extending history before t by construction cannot occur here
because labels are generated per-frame sorted chronologically.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from quantedge.labels.config import LabelConfig, TripleBarrierConfig
from quantedge.labels.generation import generate_labels

IST = ZoneInfo("Asia/Kolkata")


def _series(n=200):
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
                "volume": 1000 + i,
                "instrument_token": None,
                "turnover": None,
                "vwap": None,
                "data_source": "stub",
                "ingestion_timestamp": datetime(2026, 3, 1, tzinfo=UTC),
            }
        )
    return pd.DataFrame(rows)


def test_label_truncation_invariance():
    cfg = LabelConfig(
        horizons=[1, 5],
        base_threshold_pct=0.002,
        vol_multiplier=0.25,
        vol_lookback=20,
        vol_horizon=10,
        triple_barrier=TripleBarrierConfig(max_holding_bars=20),
    )
    df = _series()
    full = generate_labels(df, cfg)
    cut = 120
    truncated = generate_labels(df.iloc[:cut].copy(), cfg)
    # Compare well inside the truncated frame (all label windows complete there)
    check_up_to = 90
    for col in ("future_return_1", "future_return_5", "barrier_label", "barrier_exit_return"):
        expected = full[col].iloc[:check_up_to].to_numpy(dtype=float)
        actual = truncated[col].iloc[:check_up_to].to_numpy(dtype=float)
        try:
            np.testing.assert_allclose(actual, expected, rtol=1e-10, atol=1e-12, equal_nan=True)
        except AssertionError as exc:
            pytest.fail(f"{col} changed after truncating future input: {exc}")
