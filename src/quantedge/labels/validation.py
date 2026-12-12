"""Label alignment validation and overlap reporting (Phase 4).

validate_labels() independently recomputes future returns and direction
labels from the source bars and compares them to the stored label frame,
so corrupted/misaligned label files fail loudly instead of training on
wrong targets.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from quantedge.labels.config import LabelConfig
from quantedge.labels.generation import prepare_bars


def overlap_report(start_idx: np.ndarray, end_idx: np.ndarray) -> dict:
    """Overlap statistics for consecutive labels (start, end) pairs."""
    starts = np.asarray(start_idx, dtype=float)
    ends = np.asarray(end_idx, dtype=float)
    valid = ~np.isnan(ends)
    pairs = int(valid[:-1].sum()) if len(ends) > 1 else 0
    if pairs == 0:
        return {"pairs": 0, "overlapping_pair_frac": 0.0, "mean_overlap_bars": 0.0}
    overlap = np.maximum(0.0, ends[:-1] - starts[1:] + 1)
    overlap = overlap[valid[:-1] & ~np.isnan(ends[1:])] if len(ends) > 1 else overlap
    if len(overlap) == 0:
        return {"pairs": 0, "overlapping_pair_frac": 0.0, "mean_overlap_bars": 0.0}
    return {
        "pairs": int(len(overlap)),
        "overlapping_pair_frac": float((overlap > 0).mean()),
        "mean_overlap_bars": float(overlap.mean()),
        "max_label_span_bars": float(np.nanmax(ends - starts)) if np.isfinite(ends).any() else 0.0,
    }


def validate_labels(
    bars: pd.DataFrame, labels: pd.DataFrame, config: LabelConfig, tol: float = 1e-9
) -> dict:
    work = prepare_bars(bars)
    report: dict = {
        "symbol": str(work["symbol"].iloc[0]) if len(work) else None,
        "rows_bars": int(len(work)),
        "rows_labels": int(len(labels)),
        "status": "pass",
        "critical_reasons": [],
        "future_return_max_abs_diff": {},
        "direction_mismatches": {},
        "barrier_label_mismatches": None,
        "direction_distribution": {},
        "barrier_distribution": {},
        "barrier_reason_distribution": {},
        "overlap_by_horizon": {},
        "overlap_barrier": {},
    }
    critical: list[str] = []

    if len(labels) != len(work):
        critical.append(f"row count mismatch: bars={len(work)} labels={len(labels)}")
        report["status"] = "critical_fail"
        report["critical_reasons"] = critical
        return report

    label_ts = pd.to_datetime(labels["timestamp"]).reset_index(drop=True)
    bar_ts = pd.to_datetime(work["timestamp"]).reset_index(drop=True)
    if not label_ts.equals(bar_ts):
        critical.append("label timestamps do not align 1:1 with bar timestamps")

    close = work["close"].astype(float).reset_index(drop=True)
    idx = np.arange(len(work))
    for h in config.horizons:
        expected = (close.shift(-h) / close - 1.0).to_numpy()
        stored = labels[f"future_return_{h}"].to_numpy(dtype=float)
        both = ~np.isnan(expected) & ~np.isnan(stored)
        max_diff = float(np.max(np.abs(expected[both] - stored[both]))) if both.any() else 0.0
        report["future_return_max_abs_diff"][h] = max_diff
        if not np.array_equal(np.isnan(expected), np.isnan(stored)):
            critical.append(f"future_return_{h}: NaN pattern mismatch (tail/alignment)")
        elif max_diff > tol:
            critical.append(f"future_return_{h}: max abs diff {max_diff:.3e} > tol {tol:.0e}")

        thresholds = labels["direction_threshold"].to_numpy(dtype=float)
        expected_dir = np.where(
            np.isnan(expected) | np.isnan(thresholds),
            np.nan,
            np.where(expected > thresholds, 1, np.where(expected < -thresholds, -1, 0)),
        )
        stored_dir = labels[f"direction_{h}"].to_numpy(dtype=float)
        both_valid = ~np.isnan(expected_dir) & ~np.isnan(stored_dir)
        mismatch = int((expected_dir[both_valid] != stored_dir[both_valid]).sum())
        # NaN-vs-value also counts as mismatch:
        mismatch += int((np.isnan(expected_dir) != np.isnan(stored_dir)).sum())
        report["direction_mismatches"][h] = mismatch
        if mismatch:
            critical.append(f"direction_{h}: {mismatch} mismatches vs recomputation")
        dist = pd.Series(stored_dir).value_counts(dropna=False).to_dict()
        report["direction_distribution"][str(h)] = {str(k): int(v) for k, v in dist.items()}
        report["overlap_by_horizon"][str(h)] = overlap_report(
            idx.astype(float), labels[f"end_idx_return_{h}"].to_numpy(dtype=float)
        )

    # Barrier recomputation (catches file corruption; logic itself is unit-tested directly)
    from quantedge.labels.generation import triple_barrier_labels

    exp_label, exp_bars, exp_ret, _ = triple_barrier_labels(
        work["high"].to_numpy(dtype=float),
        work["low"].to_numpy(dtype=float),
        close.to_numpy(dtype=float),
        config,
    )
    stored_label = labels["barrier_label"].to_numpy(dtype=float)
    mismatch = int((np.isnan(exp_label) != np.isnan(stored_label)).sum())
    both = ~np.isnan(exp_label) & ~np.isnan(stored_label)
    mismatch += int((exp_label[both] != stored_label[both]).sum())
    report["barrier_label_mismatches"] = mismatch
    if mismatch:
        critical.append(f"barrier_label: {mismatch} mismatches vs recomputation")
    report["barrier_distribution"] = {
        str(k): int(v) for k, v in pd.Series(stored_label).value_counts(dropna=False).items()
    }
    report["barrier_reason_distribution"] = {
        str(k): int(v) for k, v in labels["barrier_reason"].value_counts().items()
    }
    report["overlap_barrier"] = overlap_report(
        idx.astype(float), labels["end_idx_barrier"].to_numpy(dtype=float)
    )

    report["critical_reasons"] = critical
    report["status"] = "critical_fail" if critical else "pass"
    return report
