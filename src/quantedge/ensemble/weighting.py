"""Weighted probability averaging with validation-fitted weights."""

from __future__ import annotations

import numpy as np
from sklearn.metrics import log_loss

CLASSES = [-1, 0, 1]


def weighted_average(probas: list[np.ndarray], weights: np.ndarray) -> np.ndarray:
    w = np.asarray(weights, dtype=float)
    w = w / w.sum()
    stacked = np.stack(probas)  # [M, N, 3]
    return np.tensordot(w, stacked, axes=(0, 0))


def optimize_weights(
    probas: list[np.ndarray], y_true: np.ndarray, n_iter: int = 2000, seed: int = 42
) -> dict:
    """Random Dirichlet search minimizing VALIDATION log-loss."""
    rng = np.random.default_rng(seed)
    m = len(probas)
    if m == 1:
        w = np.array([1.0])
        return {
            "weights": w.tolist(),
            "val_log_loss": float(log_loss(y_true, probas[0], labels=CLASSES)),
        }
    candidates = [np.full(m, 1.0 / m)]
    candidates += [rng.dirichlet(np.ones(m)) for _ in range(n_iter)]
    # include single-model vertices
    for j in range(m):
        v = np.zeros(m)
        v[j] = 1.0
        candidates.append(v)
    best_w, best_ll = candidates[0], float("inf")
    for w in candidates:
        ll = float(log_loss(y_true, weighted_average(probas, w), labels=CLASSES))
        if ll < best_ll:
            best_ll, best_w = ll, w
    return {"weights": np.asarray(best_w).tolist(), "val_log_loss": best_ll}
