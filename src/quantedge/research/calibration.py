"""Probability calibration utilities for Cycle 26.

Raw barrier-model probabilities are miscalibrated (Cycle 25 E4: the
cost-aware EV gate never bound because model-implied probabilities
overstate take-profit likelihood). Calibration is fitted on a
disjoint, later slice of the training period (per-symbol time split
with a purge buffer) so validation/test remain untouched gates.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression


def expected_calibration_error(y_true_binary: np.ndarray, p: np.ndarray, n_bins: int = 10) -> float:
    """ECE for a binary event: |mean(p) - freq(y)| weighted by bin mass."""
    y = np.asarray(y_true_binary, dtype=float)
    p = np.asarray(p, dtype=float)
    if len(y) == 0:
        return float("nan")
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    for b in range(n_bins):
        lo, hi = edges[b], edges[b + 1]
        mask = (p >= lo) & (p < hi if b < n_bins - 1 else p <= hi)
        if mask.sum() == 0:
            continue
        ece += mask.mean() * abs(p[mask].mean() - y[mask].mean())
    return float(ece)


class MulticlassCalibrator:
    """Per-class Platt (sigmoid on logit) or isotonic calibration of
    predicted probabilities, renormalized to sum to 1 per row.

    Fitted on a disjoint calibration set (see time_split_fit_cal);
    shadows the base model's classes_ alignment (encoded 0/1/2).
    """

    def __init__(self, method: str = "sigmoid"):
        if method not in ("sigmoid", "isotonic"):
            raise ValueError(f"unknown calibration method {method!r}")
        self.method = method
        self._models: list = []

    def fit(self, probas: np.ndarray, y_enc: np.ndarray) -> MulticlassCalibrator:
        probas = np.asarray(probas, dtype=float)
        y = np.asarray(y_enc)
        self._models = []
        for c in range(probas.shape[1]):
            target = (y == c).astype(float)
            p = np.clip(probas[:, c], 1e-6, 1 - 1e-6)
            if self.method == "sigmoid":
                logit = np.log(p / (1.0 - p)).reshape(-1, 1)
                lr = LogisticRegression(solver="lbfgs", max_iter=200)
                lr.fit(logit, target)
                self._models.append(lr)
            else:
                iso = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
                iso.fit(p, target)
                self._models.append(iso)
        return self

    def predict_proba(self, probas: np.ndarray) -> np.ndarray:
        probas = np.asarray(probas, dtype=float)
        out = np.zeros_like(probas)
        for c, model in enumerate(self._models):
            p = np.clip(probas[:, c], 1e-6, 1 - 1e-6)
            if self.method == "sigmoid":
                logit = np.log(p / (1.0 - p)).reshape(-1, 1)
                out[:, c] = model.predict_proba(logit)[:, 1]
            else:
                out[:, c] = model.predict(p)
        sums = out.sum(axis=1, keepdims=True)
        sums[sums == 0] = 1.0
        return out / sums


def time_split_fit_cal(
    frame: pd.DataFrame,
    symbol_col: str = "symbol",
    ts_col: str = "timestamp",
    cal_frac: float = 0.2,
    purge_bars: int = 20,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Per-symbol chronological fit/calibration split with purge buffer.

    The last `purge_bars` fit rows per symbol (whose barrier labels
    could reach into the calibration window) are dropped from fit.
    Returns (fit_df, cal_df) preserving original index.
    """
    fit_parts: list[pd.DataFrame] = []
    cal_parts: list[pd.DataFrame] = []
    for _symbol, grp in frame.groupby(symbol_col, sort=False):
        g = grp.sort_values(ts_col, kind="stable")
        n = len(g)
        cut = int(n * (1.0 - cal_frac))
        fit = g.iloc[: max(cut - purge_bars, 0)]
        cal = g.iloc[cut:]
        if len(fit):
            fit_parts.append(fit)
        if len(cal):
            cal_parts.append(cal)
    fit_df = pd.concat(fit_parts) if fit_parts else frame.iloc[0:0]
    cal_df = pd.concat(cal_parts) if cal_parts else frame.iloc[0:0]
    return fit_df, cal_df
