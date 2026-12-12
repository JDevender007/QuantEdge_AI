"""Walk-forward fold partitioning (Phase 10).

Rules/hyperparameters are fixed in Phase 9 configs (not re-fit per fold -
Phase 9 strategies are rule-based). Walk-forward here therefore means:
evaluate the SAME fixed strategy on sequential chronological folds with
fresh capital each fold, reporting per-fold and pooled stability. This
is an honest stability check, not a re-optimization loop.
"""

from __future__ import annotations

import numpy as np


def fold_boundaries(n: int, n_folds: int = 4) -> list[tuple[int, int]]:
    if n_folds < 1:
        raise ValueError("n_folds must be >= 1")
    edges = np.linspace(0, n, n_folds + 1).round().astype(int)
    return [(int(edges[i]), int(edges[i + 1])) for i in range(n_folds) if edges[i + 1] > edges[i]]
