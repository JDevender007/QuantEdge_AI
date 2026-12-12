"""Purged/embargoed split properties."""

from __future__ import annotations

import numpy as np
import pytest

from quantedge.labels.splits import assign_split_column, chronological_split, walk_forward_splits


def _ends(n, horizon=10):
    idx = np.arange(n, dtype=float)
    return np.minimum(idx + horizon, n - 1)


def test_chronological_split_purge_and_embargo():
    n = 100
    ends = _ends(n, 10)
    parts = chronological_split(n, ends, train_frac=0.6, val_frac=0.2, embargo_bars=5)
    b1, b2 = parts["boundaries"]
    assert (b1, b2) == (60, 80)
    # purge: every retained train label ends strictly before val segment start
    assert ends[parts["train"]].max() < b1
    assert ends[parts["val"]].max() < b2
    # embargo gaps
    assert parts["val"].min() >= b1 + 5
    assert parts["test"].min() >= b2 + 5
    # disjoint, sorted, chronological
    tr, va, te = parts["train"], parts["val"], parts["test"]
    assert len(set(tr) & set(va)) == 0 and len(set(va) & set(te)) == 0
    assert list(te) == sorted(te)


def test_split_with_no_future_labels_is_exact():
    n = 100
    ends = np.arange(n, dtype=float)  # label ends at its own bar
    parts = chronological_split(n, ends, train_frac=0.6, val_frac=0.2, embargo_bars=0)
    assert len(parts["train"]) == 60
    assert len(parts["val"]) == 20
    assert len(parts["test"]) == 20


def test_assign_split_column_dropped_rows():
    col = assign_split_column(100, _ends(100, 10), embargo_bars=5)
    counts = col.value_counts().to_dict()
    assert counts["train"] > 0 and counts["val"] > 0 and counts["test"] > 0
    assert counts["dropped"] > 0  # purged + embargoed rows are explicit


def test_walk_forward_properties():
    n = 200
    ends = _ends(n, 20)
    folds = list(walk_forward_splits(n, ends, initial_train_frac=0.5, test_bars=50, embargo_bars=5))
    assert len(folds) >= 2
    seen_test: list[int] = []
    for _fold_id, train, test in folds:
        # purge: train labels end before the embargo gap that precedes test
        assert (
            ends[train].max() < test.min() - 5 + 1
        )  # ends < train_end = test_start-embargo (+1 slack guard below)
        assert ends[train].max() < test.min()
        assert train.max() < test.min()
        seen_test.extend(test.tolist())
    assert len(seen_test) == len(set(seen_test))  # test folds disjoint


def test_split_input_validation():
    with pytest.raises(ValueError):
        chronological_split(10, np.arange(9, dtype=float))
    with pytest.raises(ValueError):
        chronological_split(100, np.arange(100, dtype=float), train_frac=0.8, val_frac=0.3)
