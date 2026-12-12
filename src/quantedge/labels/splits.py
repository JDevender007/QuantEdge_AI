"""Chronological splits with purging and embargo (Phase 4).

Purging: a training/validation sample is dropped when its label window
reaches the next segment's first index (label_end < next_segment_start
is required to keep it). Embargo: the first `embargo_bars` indices of
validation/test segments are also dropped, creating a gap that reduces
serial-correlation leakage between segments.

These functions operate on positional indices 0..n-1 of one symbol's
chronological frame. Never shuffle financial time series for evaluation.
"""

from __future__ import annotations

from collections.abc import Iterator

import numpy as np
import pandas as pd


def _validate(n: int, label_end: np.ndarray) -> np.ndarray:
    if n <= 0:
        raise ValueError("n must be positive")
    ends = np.asarray(label_end, dtype=float)
    if ends.shape != (n,):
        raise ValueError(f"label_end shape {ends.shape} != ({n},)")
    return ends


def chronological_split(
    n: int,
    label_end: np.ndarray,
    train_frac: float = 0.6,
    val_frac: float = 0.2,
    embargo_bars: int = 5,
) -> dict[str, np.ndarray]:
    """Single chronological train/val/test split with purge + embargo.

    Returns index arrays: train (purged), val (purged+embargoed),
    test (embargoed). Purged/embargoed positions appear in no segment.
    """
    ends = _validate(n, label_end)
    if not (0 < train_frac < 1 and 0 < val_frac < 1 and train_frac + val_frac < 1):
        raise ValueError("require train_frac,val_frac in (0,1) and their sum < 1")
    if embargo_bars < 0:
        raise ValueError("embargo_bars must be >= 0")
    idx = np.arange(n)
    b1 = int(n * train_frac)
    b2 = b1 + int(n * val_frac)

    train = idx[(idx < b1) & (ends < b1)]
    val = idx[(idx >= b1 + embargo_bars) & (idx < b2) & (ends < b2)]
    test = idx[idx >= b2 + embargo_bars]
    return {"train": train, "val": val, "test": test, "boundaries": np.array([b1, b2])}


def walk_forward_splits(
    n: int,
    label_end: np.ndarray,
    initial_train_frac: float = 0.5,
    test_bars: int = 50,
    embargo_bars: int = 5,
) -> Iterator[tuple[int, np.ndarray, np.ndarray]]:
    """Expanding-window walk-forward folds: (fold_id, train_idx, test_idx).

    Each test segment starts `embargo_bars` after the training segment
    ends, and training samples are purged when their label window reaches
    into the gap/test (label_end < train_segment_end position in index
    space is required; with embargo the effective guard is stronger).
    """
    ends = _validate(n, label_end)
    if not (0 < initial_train_frac < 1):
        raise ValueError("initial_train_frac must be in (0,1)")
    if test_bars < 1:
        raise ValueError("test_bars must be >= 1")
    idx = np.arange(n)
    train_end = int(n * initial_train_frac)
    fold = 0
    while train_end < n:
        test_start = train_end + embargo_bars
        if test_start >= n:
            break
        test_end = min(test_start + test_bars, n)
        train = idx[(idx < train_end) & (ends < train_end)]
        test = idx[(idx >= test_start) & (idx < test_end)]
        if len(train) and len(test):
            yield fold, train, test
        fold += 1
        train_end = test_end - embargo_bars if test_end > test_start else train_end + test_bars


def assign_split_column(
    n: int,
    label_end: np.ndarray,
    train_frac: float = 0.6,
    val_frac: float = 0.2,
    embargo_bars: int = 5,
) -> pd.Series:
    """Per-row split labels: train/val/test, or dropped (purged/embargoed)."""
    parts = chronological_split(n, label_end, train_frac, val_frac, embargo_bars)
    labels = pd.Series(["dropped"] * n)
    for name in ("train", "val", "test"):
        labels.iloc[parts[name]] = name
    return labels
