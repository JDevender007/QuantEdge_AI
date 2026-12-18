"""2.0 P3: market-context features - synthetic, hermetic checks.

Verifies coverage of every registered column and, most importantly, that
breadth is CAUSAL: values computed from a truncated history must equal the
full-history values on the overlapping dates (no future data can leak in).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest

from quantedge.data.cleaning import bars_to_frame
from quantedge.data.schemas import Bar
from quantedge.data.storage import ParquetStore
from quantedge.features.feature_pipeline import build_features, save_feature_dataset
from quantedge.research.market_features import (
    MARKET_FEATURE_COLUMNS,
    _breadth_series,
    compute_market_features,
    summarize_market_features,
)


def _bars(n: int, symbol: str, seed: int = 0) -> list[Bar]:
    rng = np.random.default_rng(seed)
    rows = []
    close = 100.0
    for i in range(n):
        close *= float(np.exp(rng.normal(0.0005, 0.01)))
        rows.append(
            Bar(
                timestamp=(datetime(2023, 1, 2, tzinfo=UTC) + timedelta(days=i)),
                exchange="NSE",
                symbol=symbol,
                open=close * 0.999,
                high=close * 1.01,
                low=close * 0.99,
                close=close,
                adj_close=close,
                volume=100_000 + i,
                data_source="fixture",
                data_frequency="1d",
                ingestion_timestamp=datetime(2024, 1, 1, tzinfo=UTC),
            )
        )
    return rows


def _make_data_dir(root: Path, symbols: tuple[str, ...], rows: int = 320) -> Path:
    store = ParquetStore(root)
    for i, symbol in enumerate(symbols):
        frame = bars_to_frame(_bars(rows, symbol, seed=i))
        store.save_processed(frame, symbol, "1d", "fixture", datetime(2024, 1, 1, tzinfo=UTC))
        features = build_features(frame, benchmark=None, frequency="1d")
        save_feature_dataset(features, symbol, "1d", root, version="v4")
    for j, index_symbol in enumerate(("^NSEI", "^INDIAVIX")):
        frame = bars_to_frame(_bars(rows, index_symbol, seed=10 + j))
        store.save_processed(
            frame, index_symbol, "1d", "fixture", datetime(2024, 1, 1, tzinfo=UTC)
        )
    config = root / "config"
    config.mkdir(exist_ok=True)
    return root


@pytest.fixture()
def data_dir(tmp_path: Path) -> Path:
    return _make_data_dir(tmp_path / "full", ("AAA", "BBB"))


def test_compute_market_features_coverage(data_dir: Path):
    frame = compute_market_features(data_dir, data_dir / "config")
    assert set(MARKET_FEATURE_COLUMNS) <= set(frame.columns)
    assert frame["timestamp"].is_monotonic_increasing
    assert frame["timestamp"].is_unique
    breadth = frame["mkt_breadth_50"].dropna()
    assert len(breadth) > 0
    assert breadth.between(0.0, 1.0).all()
    assert frame["mkt_vix_close"].notna().sum() > 0
    regime_cols = [c for c in MARKET_FEATURE_COLUMNS if c.startswith("mkt_regime_")]
    for col in regime_cols:
        assert set(frame[col].unique()) <= {0.0, 1.0}
    summary = summarize_market_features(frame)
    assert summary["rows"] == len(frame)
    assert set(summary["columns"]) == set(MARKET_FEATURE_COLUMNS)


def test_breadth_is_causal_under_truncation(tmp_path: Path):
    full_dir = _make_data_dir(tmp_path / "full", ("AAA", "BBB"))
    short_dir = _make_data_dir(tmp_path / "short", ("AAA", "BBB"), rows=150)

    full = _breadth_series(full_dir, full_dir / "config", "1d", "v4", "sma_50")
    short = _breadth_series(short_dir, short_dir / "config", "1d", "v4", "sma_50")

    overlap = short.dropna().index
    assert len(overlap) > 0
    # Values on the first 150 sessions must be identical: no future rows used.
    for ts in overlap:
        assert short.loc[ts] == pytest.approx(full.loc[ts])
