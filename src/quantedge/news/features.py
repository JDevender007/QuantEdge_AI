"""Causal sentiment features (Phase 7).

For bar t (timestamp = session start in canonical UTC), only articles
with published_at <= t are visible. Windows are trailing [t-24h, t] and
[t-7d, t] over article publication times. Articles published intraday
after the bar timestamp therefore enter features only from the next bar.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

DAY = pd.Timedelta(hours=24)
WEEK = pd.Timedelta(days=7)

# Event-window variant (2.0 P7c): only material event categories, prefixed.
EVENT_CATEGORIES = ("earnings", "guidance")
EVENT_SENTIMENT_COLUMNS = [
    "evt_news_count_1d",
    "evt_news_count_7d",
    "evt_news_sentiment_1d",
    "evt_news_sentiment_7d",
    "evt_news_pos_prob_7d",
    "evt_news_neg_prob_7d",
    "evt_hours_since_last_news",
]
_EVT_RENAME = {
    "news_count_1d": "evt_news_count_1d",
    "news_count_7d": "evt_news_count_7d",
    "news_sentiment_1d": "evt_news_sentiment_1d",
    "news_sentiment_7d": "evt_news_sentiment_7d",
    "news_pos_prob_7d": "evt_news_pos_prob_7d",
    "news_neg_prob_7d": "evt_news_neg_prob_7d",
    "hours_since_last_news": "evt_hours_since_last_news",
}


def build_event_sentiment_features(
    bars: pd.DataFrame,
    articles: pd.DataFrame,
    symbol: str,
    event_categories: tuple[str, ...] = EVENT_CATEGORIES,
) -> pd.DataFrame:
    """Same causal windows, restricted to material event categories.

    Routine filings dominate the general sentiment features; this isolates
    earnings/guidance-style events. Columns are prefixed ``evt_`` so both
    sets can coexist in one panel.
    """
    if not articles.empty and "event_category" in articles.columns:
        articles = articles[articles["event_category"].isin(event_categories)]
    frame = build_sentiment_features(bars, articles, symbol)
    keep = ["timestamp", "symbol", *_EVT_RENAME]
    return frame[keep].rename(columns=_EVT_RENAME)


def build_sentiment_features(
    bars: pd.DataFrame, articles: pd.DataFrame, symbol: str
) -> pd.DataFrame:
    """bars: rows for one symbol sorted by timestamp. articles: scored rows
    whose `symbols` field (comma-joined) contains `symbol`, any source."""
    out = bars[["timestamp"]].copy()
    out["symbol"] = symbol

    rel = articles.copy()
    if not rel.empty and "symbols" in rel.columns:
        mask = (
            rel["symbols"]
            .fillna("")
            .apply(lambda s: symbol in [x.strip() for x in str(s).split(",")])
        )
        rel = rel[mask]
    if rel.empty:
        for col in (
            "news_count_1d",
            "news_count_7d",
            "news_sentiment_1d",
            "news_sentiment_7d",
            "news_pos_prob_7d",
            "news_neg_prob_7d",
            "news_neu_prob_7d",
            "hours_since_last_news",
            "sentiment_change_7d",
        ):
            out[col] = np.nan
        out["news_count_1d"] = 0
        out["news_count_7d"] = 0
        return out

    rel = rel.sort_values("published_at", kind="stable").reset_index(drop=True)
    pub = pd.to_datetime(rel["published_at"], utc=True).to_numpy(dtype="datetime64[ns]")
    pos = rel["sentiment_positive"].astype(float).to_numpy()
    neg = rel["sentiment_negative"].astype(float).to_numpy()
    neu = rel["sentiment_neutral"].astype(float).to_numpy()
    score = pos - neg

    cum_count = np.arange(1, len(rel) + 1, dtype=float)
    cum_score = np.cumsum(score)
    cum_pos = np.cumsum(pos)
    cum_neg = np.cumsum(neg)
    cum_neu = np.cumsum(neu)

    bar_times = pd.to_datetime(out["timestamp"], utc=True).to_numpy(dtype="datetime64[ns]")

    def window_stats(delta: pd.Timedelta):
        end_idx = np.searchsorted(pub, bar_times, side="right")  # articles <= t
        start_idx = np.searchsorted(pub, bar_times - np.timedelta64(delta), side="right")
        counts = cum_count[end_idx - 1] - np.where(start_idx > 0, cum_count[start_idx - 1], 0.0)
        counts = np.where(end_idx > 0, counts, 0.0)

        def _sum(cum):
            hi = np.where(end_idx > 0, cum[np.maximum(end_idx - 1, 0)], 0.0)
            lo = np.where(start_idx > 0, cum[np.maximum(start_idx - 1, 0)], 0.0)
            return np.where(end_idx > 0, hi - lo, 0.0)

        return counts, _sum(cum_score), _sum(cum_pos), _sum(cum_neg), _sum(cum_neu), end_idx

    c1, s1, *_rest1, end_idx = window_stats(DAY)
    c7, s7, p7, n7, u7, _ = window_stats(WEEK)

    with np.errstate(invalid="ignore", divide="ignore"):
        mean1 = np.where(c1 > 0, s1 / np.maximum(c1, 1), np.nan)
        mean7 = np.where(c7 > 0, s7 / np.maximum(c7, 1), np.nan)
        pos7 = np.where(c7 > 0, p7 / np.maximum(c7, 1), np.nan)
        neg7 = np.where(c7 > 0, n7 / np.maximum(c7, 1), np.nan)
        neu7 = np.where(c7 > 0, u7 / np.maximum(c7, 1), np.nan)

    # sentiment change: current 7d mean minus prior 7d mean (articles in (t-14d, t-7d])
    end_idx_7 = np.searchsorted(pub, bar_times - np.timedelta64(WEEK), side="right")
    start_idx_14 = np.searchsorted(pub, bar_times - 2 * np.timedelta64(WEEK), side="right")

    def _prior_sum(cum):
        hi = np.where(end_idx_7 > 0, cum[np.maximum(end_idx_7 - 1, 0)], 0.0)
        lo = np.where(start_idx_14 > 0, cum[np.maximum(start_idx_14 - 1, 0)], 0.0)
        return hi - lo

    prior_count = np.where(end_idx_7 > 0, cum_count[np.maximum(end_idx_7 - 1, 0)], 0.0) - np.where(
        start_idx_14 > 0, cum_count[np.maximum(start_idx_14 - 1, 0)], 0.0
    )
    prior_score = _prior_sum(cum_score)
    prior_mean = np.where(prior_count > 0, prior_score / np.maximum(prior_count, 1), np.nan)

    last_pub = np.where(end_idx > 0, pub[np.maximum(end_idx - 1, 0)], np.datetime64("NaT"))
    hours_since = (bar_times - last_pub) / np.timedelta64(1, "h")
    hours_since = np.where(end_idx > 0, hours_since, np.nan)

    out["news_count_1d"] = c1.astype(int)
    out["news_count_7d"] = c7.astype(int)
    out["news_sentiment_1d"] = mean1
    out["news_sentiment_7d"] = mean7
    out["news_pos_prob_7d"] = pos7
    out["news_neg_prob_7d"] = neg7
    out["news_neu_prob_7d"] = neu7
    out["hours_since_last_news"] = hours_since
    out["sentiment_change_7d"] = mean7 - prior_mean
    return out
