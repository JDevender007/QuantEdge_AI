"""Regime detector tests (synthetic frames; causal/fitted-on-train checks)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quantedge.regimes.detectors import (
    HMMRegimeDetector,
    KMeansRegimeDetector,
    VolatilityRuleDetector,
)
from quantedge.regimes.evaluation import regime_stability


def _frame(n=240):
    rng = np.random.default_rng(7)
    vol = np.where(np.arange(n) < n // 2, 0.005, 0.02) * (1 + 0.1 * rng.random(n))
    trend = np.where(np.arange(n) < n // 2, 0.05, -0.04) + rng.normal(0, 0.005, n)
    return pd.DataFrame(
        {
            "realized_vol_20": vol,
            "momentum_20": trend,
            "trend_dist_sma50": trend,
            "trend_dist_sma200": trend,
            "bench_log_ret_1": rng.normal(0, vol),
        }
    )


def test_rule_detector_labels():
    df = _frame()
    train = df.iloc[:120]
    det = VolatilityRuleDetector().fit(train)
    labels = det.predict(df)
    assert set(labels) <= {
        "BULL_TREND",
        "BEAR_TREND",
        "SIDEWAYS",
        "HIGH_VOLATILITY",
        "LOW_VOLATILITY",
    }
    assert "BULL_TREND" in set(labels.iloc[:120])  # low-vol + uptrend block


def test_kmeans_detector_labels():
    df = _frame()
    det = KMeansRegimeDetector(n_clusters=3, random_state=42).fit(df.iloc[:120])
    labels = det.predict(df)
    assert set(labels) <= {"BULL_TREND", "BEAR_TREND", "SIDEWAYS"}
    assert len(det.cluster_names_) == 3


def test_hmm_forward_filtering_causal_and_normalized():
    df = _frame()
    det = HMMRegimeDetector(n_components=3, random_state=42).fit(df.iloc[:160])
    probs_full = det.filtered_probabilities(df)
    assert probs_full.shape == (len(df), 3)
    assert np.allclose(probs_full.sum(axis=1), 1.0, atol=1e-8)
    # Truncation invariance: filtering the first 100 rows (same fitted model)
    # must reproduce the first 100 filtered probabilities of the full run.
    probs_trunc = det.filtered_probabilities(df.iloc[:100])
    np.testing.assert_allclose(probs_trunc, probs_full[:100], rtol=1e-10, atol=1e-12)
    labels = det.predict(df)
    assert set(labels) <= set(det.component_names_.values())


def test_regime_stability_hand_case():
    labels = pd.Series(["A", "A", "B", "B", "B", "A"])
    rep = regime_stability(labels)
    assert rep["transitions"] == 2
    assert rep["mean_duration_bars"] == pytest.approx(2.0)
    assert rep["distribution"] == {"A": 3, "B": 3}
