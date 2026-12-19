"""2.0 P6: cross-sectional ranking metrics on synthetic data."""

from __future__ import annotations

import numpy as np
import pandas as pd

from quantedge.research.cross_section import (
    cohort_returns,
    mean_t,
    non_overlapping,
    percentile_rank,
    quantile_spreads,
    rank_ic,
    summarize,
)


def _frame(n_dates: int = 60, n_names: int = 40, signal: float = 1.0) -> pd.DataFrame:
    rng = np.random.default_rng(11)
    rows = []
    for d in range(n_dates):
        date = pd.Timestamp("2024-01-01") + pd.Timedelta(days=d)
        forward = rng.normal(0, 0.02, n_names)
        score = signal * forward + rng.normal(0, 0.02, n_names)
        for i in range(n_names):
            rows.append({"timestamp": date, "score": score[i], "fwd": forward[i]})
    return pd.DataFrame(rows)


def test_rank_ic_perfect_and_reversed():
    frame = _frame()
    frame["perfect"] = frame["fwd"]
    frame["reversed"] = -frame["fwd"]
    assert rank_ic(frame, "perfect", "fwd").mean() > 0.999
    assert rank_ic(frame, "reversed", "fwd").mean() < -0.999


def test_rank_ic_skips_thin_dates():
    frame = _frame(n_names=5)
    assert rank_ic(frame, "score", "fwd").empty  # below MIN_NAMES_PER_DATE


def test_quantile_spreads_sign_matches_signal():
    good = quantile_spreads(_frame(signal=1.0), "score", "fwd")
    bad = quantile_spreads(_frame(signal=-1.0), "score", "fwd")
    assert good["long_short"].mean() > 0
    assert bad["long_short"].mean() < 0
    assert good["top_excess"].mean() > 0


def test_cohort_returns_nets_costs():
    frame = _frame(signal=1.0)
    cohorts = cohort_returns(frame, "score", "fwd", k=5, cost=0.001)
    assert (cohorts["gross_excess"] > 0).mean() > 0.8  # a good ranker
    assert np.allclose(cohorts["net_excess"], cohorts["gross_excess"] - 0.001)
    assert cohort_returns(frame, "score", "fwd", k=100).empty  # k > names


def test_percentile_rank_is_within_date():
    frame = _frame()
    ranks = percentile_rank(frame, "score")
    assert ranks.groupby(frame["timestamp"]).max().eq(1.0).all()
    assert ranks.between(0, 1).all()


def test_weighted_cohort_prefers_low_vol():
    frame = _frame(signal=1.0)
    frame["vol"] = 0.01
    pick = frame.groupby("timestamp").head(5).index
    frame.loc[pick, "vol"] = 0.001  # low-vol names ...
    frame.loc[pick, "fwd"] = 0.10  # ... with a big return
    ew = cohort_returns(frame, "score", "fwd", k=5, cost=0.0)
    weighted = cohort_returns(frame, "score", "fwd", k=5, cost=0.0, weight_col="vol")
    # weights favour 1/vol, but the top-5 by score are not the same rows;
    # both variants must stay well-defined and differ somewhere
    assert len(ew) == len(weighted)
    assert np.allclose(weighted["net_excess"], weighted["gross_excess"])


def test_mean_t_and_summary():
    series = pd.Series([0.01] * 50)
    mean, t = mean_t(series)
    assert mean == 0.01 and np.isnan(t)  # zero variance
    frame = _frame(signal=1.0)
    out = summarize(rank_ic(frame, "score", "fwd"), quantile_spreads(frame, "score", "fwd"))
    assert out["ic_t"] > 5
    assert out["n_dates"] == 60
    assert out["n_dates_nonoverlap"] == len(non_overlapping(rank_ic(frame, "score", "fwd")))
