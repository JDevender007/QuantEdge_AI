"""Cycle 26 calibration helper tests (synthetic data)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quantedge.research.calibration import (
    MulticlassCalibrator,
    expected_calibration_error,
    time_split_fit_cal,
)


def test_ece_perfect_and_worst():
    y = np.array([0.0, 1.0] * 50)
    p_perfect = y.copy()  # p equals outcome in every bin
    assert expected_calibration_error(y, p_perfect) == pytest.approx(0.0)
    p_const = np.full(len(y), 0.9)  # predicts 0.9, realizes 0.5
    assert expected_calibration_error(y, p_const) == pytest.approx(0.4)


def test_multiclass_calibrator_reduces_ece_on_miscalibrated():
    rng = np.random.default_rng(7)
    # True binary event rate 30%; raw probas systematically overstate it (0.8).
    n = 4000
    y_bin = (rng.random(n) < 0.30).astype(int)
    p_raw = np.full(n, 0.8)
    # 3-class probas: class1 = overconfident binary prob, rest split evenly.
    probas = np.column_stack([0.1 * np.ones(n), p_raw * 0.0 + 0.8, 0.1 * np.ones(n)])
    probas = probas / probas.sum(axis=1, keepdims=True)
    y_enc = np.where(y_bin == 1, 1, rng.choice([0, 2], size=n))
    cal = MulticlassCalibrator("sigmoid").fit(probas, y_enc)
    calibrated = cal.predict_proba(probas)
    assert np.allclose(calibrated.sum(axis=1), 1.0)
    ece_raw = expected_calibration_error(y_bin.astype(float), probas[:, 1])
    ece_cal = expected_calibration_error(y_bin.astype(float), calibrated[:, 1])
    assert ece_cal < ece_raw


def test_time_split_fit_cal_disjoint_with_purge():
    rows = []
    for sym in ("AAA", "BBB"):
        for i in range(100):
            rows.append(
                {
                    "symbol": sym,
                    "timestamp": pd.Timestamp("2026-01-01", tz="UTC") + pd.Timedelta(days=i),
                    "x": float(i),
                }
            )
    frame = pd.DataFrame(rows)
    fit, cal = time_split_fit_cal(frame, cal_frac=0.2, purge_bars=20)
    # per symbol: cal = last 20 rows (80..99); fit = first 60 (80-20 purge)
    assert len(fit) == 120 and len(cal) == 40
    assert fit["x"].max() < 80  # purged boundary rows excluded from fit
    assert cal["x"].min() >= 80
    assert set(fit.index).isdisjoint(set(cal.index))
