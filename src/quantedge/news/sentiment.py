"""Sentiment scoring (Phase 7): FinBERT primary, lexicon fallback.

FinBERT (ProsusAI/finbert) is loaded lazily on GPU when available.
The shared environment also has TensorFlow/Keras3 which breaks
transformers' TF paths, so USE_TF=0 is forced before importing
transformers (verified working configuration, 2026-12-11).
The lexicon scorer is a clearly-labelled fallback heuristic and must
never be reported as FinBERT.
"""

from __future__ import annotations

import math
import os
import re

import pandas as pd

from quantedge.core.exceptions import ModelError

_POSITIVE = {
    "growth",
    "profit",
    "record",
    "raise",
    "raised",
    "beat",
    "strong",
    "surge",
    "gain",
    "gains",
    "upbeat",
    "optimistic",
    "expansion",
    "approved",
    "windfall",
    "positive",
    "hike",
    "boost",
    "robust",
    "stellar",
    "outperformed",
}
_NEGATIVE = {
    "loss",
    "losses",
    "decline",
    "fall",
    "falls",
    "drop",
    "resignation",
    "penalty",
    "default",
    "fraud",
    "lawsuit",
    "dispute",
    "negative",
    "weak",
    "downgrade",
    "cut",
    "slump",
    "probe",
    "violation",
    "risk",
    "concern",
    "delay",
}


class LexiconScorer:
    name = "lexicon_fallback"

    def score(self, texts: list[str]) -> pd.DataFrame:
        rows = []
        for text in texts:
            words = set(re.findall(r"[a-z]+", text.lower()))
            pos = len(words & _POSITIVE)
            neg = len(words & _NEGATIVE)
            # temperature-scaled softmax over counts (neutral baseline 1.0)
            e_pos, e_neg, e_neu = math.exp(pos), math.exp(neg), math.exp(1.0)
            total = e_pos + e_neg + e_neu
            rows.append(
                {
                    "sentiment_positive": e_pos / total,
                    "sentiment_negative": e_neg / total,
                    "sentiment_neutral": e_neu / total,
                }
            )
        return pd.DataFrame(rows)


class FinBERTScorer:
    name = "finbert"

    def __init__(self, model_id: str = "ProsusAI/finbert", batch_size: int = 16):
        os.environ.setdefault("USE_TF", "0")
        os.environ.setdefault("USE_TORCH", "1")
        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
        self._batch_size = batch_size
        try:
            import torch
            from transformers import pipeline

            device = 0 if torch.cuda.is_available() else -1
            self._clf = pipeline(
                "sentiment-analysis",
                model=model_id,
                device=device,
                top_k=None,
                batch_size=batch_size,
            )
        except Exception as exc:
            raise ModelError(f"FinBERT load failed: {exc}") from exc

    def score(self, texts: list[str]) -> pd.DataFrame:
        if not texts:
            return pd.DataFrame(
                columns=["sentiment_positive", "sentiment_negative", "sentiment_neutral"]
            )
        # FinBERT context is short; titles+summaries fit comfortably truncated.
        truncated = [t[:2000] for t in texts]
        outputs = self._clf(truncated)
        if isinstance(outputs, dict):  # single-item edge case
            outputs = [outputs]
        rows = []
        for out in outputs:
            by_label = {d["label"].lower(): float(d["score"]) for d in out}
            rows.append(
                {
                    "sentiment_positive": by_label.get("positive", 0.0),
                    "sentiment_negative": by_label.get("negative", 0.0),
                    "sentiment_neutral": by_label.get("neutral", 0.0),
                }
            )
        return pd.DataFrame(rows)


def score_articles(frame: pd.DataFrame, scorer) -> pd.DataFrame:
    """Score title+body text; returns frame with sentiment columns + scorer_name."""
    out = frame.copy()
    texts = (out["title"].fillna("") + ". " + out["body"].fillna("")).tolist()
    scores = scorer.score(texts)
    if len(scores) != len(out):
        raise ModelError(f"scorer returned {len(scores)} rows for {len(out)} articles")
    for col in ("sentiment_positive", "sentiment_negative", "sentiment_neutral"):
        out[col] = scores[col].to_numpy() if col in scores else None
    out["scorer_name"] = scorer.name
    return out
