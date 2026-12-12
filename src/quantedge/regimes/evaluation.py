"""Regime stability + conditional performance evaluation (Phase 7)."""

from __future__ import annotations

import pandas as pd


def regime_stability(labels: pd.Series) -> dict:
    s = pd.Series(labels).reset_index(drop=True)
    if s.empty:
        return {"n": 0}
    transitions = int((s != s.shift(1)).sum() - 1)
    runs = s.groupby((s != s.shift(1)).cumsum()).size()
    return {
        "n": int(len(s)),
        "transitions": transitions,
        "switch_rate": float(transitions / max(len(s) - 1, 1)),
        "mean_duration_bars": float(runs.mean()),
        "median_duration_bars": float(runs.median()),
        "distribution": {str(k): int(v) for k, v in s.value_counts().items()},
    }


def performance_by_regime(inputs: pd.DataFrame, regime_col: str) -> dict:
    """Next-bar benchmark log return conditional on the causal regime at t."""
    work = inputs[[regime_col, "next_log_ret"]].dropna(subset=["next_log_ret"])
    out: dict = {}
    for regime, grp in work.groupby(regime_col):
        vals = grp["next_log_ret"].astype(float)
        out[str(regime)] = {
            "count": int(len(vals)),
            "mean_next_log_ret": float(vals.mean()),
            "cum_log_ret": float(vals.sum()),
            "hit_rate": float((vals > 0).mean()),
        }
    return out
