"""News ingestion pipeline + incremental-value evaluation (Phase 7)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import yaml

from quantedge.core.exceptions import ConfigError, ModelError
from quantedge.core.logging import get_logger
from quantedge.news.features import build_sentiment_features
from quantedge.news.providers import (
    fetch_nse_announcements,
    fetch_rss_feed,
    fetch_yahoo_news,
)
from quantedge.news.schemas import NewsArticle
from quantedge.news.sentiment import FinBERTScorer, LexiconScorer, score_articles
from quantedge.news.storage import NewsStore, articles_to_frame

log = get_logger(__name__)
SENTIMENT_FEATURE_COLUMNS = [
    "news_count_1d",
    "news_count_7d",
    "news_sentiment_1d",
    "news_sentiment_7d",
    "news_pos_prob_7d",
    "news_neg_prob_7d",
    "news_neu_prob_7d",
    "hours_since_last_news",
    "sentiment_change_7d",
]


@dataclass(frozen=True)
class NewsConfig:
    nse_url: str
    rss_feeds: tuple[tuple[str, str], ...]
    yahoo_news_query: bool = True
    timeout: int = 20


def load_news_config(config_dir: Path | str) -> NewsConfig:
    path = Path(config_dir) / "news.yaml"
    if not path.is_file():
        raise ConfigError(f"Config file not found: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    feeds = tuple((str(f["name"]), str(f["url"])) for f in data.get("rss_feeds", []))
    return NewsConfig(
        nse_url=str(data.get("nse_announcements_url", "")),
        rss_feeds=feeds,
        yahoo_news_query=bool(data.get("yahoo_news_query", True)),
        timeout=int(data.get("request_timeout_seconds", 20)),
    )


def collect_news(
    data_dir: Path | str,
    config: NewsConfig,
    symbols: list[str],
    scorer_preference: str = "finbert",
    ingestion_timestamp: datetime | None = None,
) -> dict:
    """Fetch all sources (failures recorded per source), dedupe, score, store."""
    ingested_at = ingestion_timestamp or datetime.now(UTC)
    articles: list[NewsArticle] = []
    source_reports: dict[str, dict] = {}

    def _attempt(name: str, fn):
        try:
            fetched = fn()
            articles.extend(fetched)
            source_reports[name] = {"status": "ok", "articles": len(fetched)}
        except Exception as exc:  # recorded, not swallowed
            source_reports[name] = {"status": "failed", "error": f"{type(exc).__name__}: {exc}"}
            log.warning("news source %s failed: %s", name, exc)

    if config.nse_url:
        _attempt(
            "nse_announcements",
            lambda: fetch_nse_announcements(
                config.nse_url, timeout=config.timeout, ingestion_timestamp=ingested_at
            ),
        )
    for name, url in config.rss_feeds:
        _attempt(
            name,
            lambda u=url, n=name: fetch_rss_feed(
                u, n, timeout=config.timeout, ingestion_timestamp=ingested_at
            ),
        )
    if config.yahoo_news_query:
        for symbol in symbols:
            _attempt(
                f"yahoo_news_{symbol}",
                lambda s=symbol: fetch_yahoo_news(
                    s, timeout=config.timeout, ingestion_timestamp=ingested_at
                ),
            )

    frame = articles_to_frame(articles)
    if not frame.empty:
        frame = frame.drop_duplicates(subset=["article_id"], keep="first").reset_index(drop=True)

    scorer_name = "none"
    fallback_note = None
    if not frame.empty:
        scorer = None
        if scorer_preference == "finbert":
            try:
                scorer = FinBERTScorer()
            except ModelError as exc:
                fallback_note = f"FinBERT unavailable ({exc}); lexicon fallback used"
                log.warning(fallback_note)
                scorer = LexiconScorer()
        else:
            scorer = LexiconScorer()
        scorer_name = scorer.name
        frame = score_articles(frame, scorer)

    store = NewsStore(data_dir)
    summary = (
        store.append_articles(frame)
        if not frame.empty
        else {"before": 0, "after": 0, "added": 0, "duplicates_skipped": 0}
    )
    return {
        "ingestion_timestamp": ingested_at.isoformat(),
        "scorer": scorer_name,
        "fallback_note": fallback_note,
        "sources": source_reports,
        "fetched_unique": int(len(frame)),
        "store": summary,
    }


def build_sentiment_feature_files(
    data_dir: Path | str, symbols: list[str], frequency: str = "1d"
) -> list[dict]:
    base = Path(data_dir)
    articles = NewsStore(base).load_all()
    results = []
    for symbol in symbols:
        bars_path = (
            base / "processed" / "bars" / f"{symbol.replace('^', 'IDX_')}_{frequency}.parquet"
        )
        bars = pd.read_parquet(bars_path, engine="pyarrow")[["timestamp"]]
        feats = build_sentiment_features(bars, articles, symbol)
        out_path = (
            base / "features" / f"{symbol.replace('^', 'IDX_')}_{frequency}_sentiment_v1.parquet"
        )
        out_path.parent.mkdir(parents=True, exist_ok=True)
        feats.to_parquet(out_path, engine="pyarrow", index=False)
        coverage = float((feats["news_count_7d"] > 0).mean()) if len(feats) else 0.0
        results.append(
            {
                "symbol": symbol,
                "rows": int(len(feats)),
                "path": str(out_path),
                "bars_with_news_7d_pct": round(coverage, 4),
                "articles_for_symbol": int(
                    articles["symbols"]
                    .fillna("")
                    .apply(lambda s, sym=symbol: sym in [x.strip() for x in str(s).split(",")])
                    .sum()
                    if not articles.empty
                    else 0
                ),
            }
        )
    return results


def evaluate_incremental_value(
    data_dir: Path | str,
    symbols: list[str],
    target: str = "direction_5",
    min_rows_per_split: int = 30,
    random_state: int = 42,
    articles: pd.DataFrame | None = None,
    sentiment_frames: list[pd.DataFrame] | None = None,
    sentiment_columns: list[str] | None = None,
) -> dict:
    """Protocol: same purged splits + Logistic Regression, features vs
    features+sentiment. Requires enough sentiment-covered rows in EVERY
    split; otherwise returns INCONCLUSIVE with coverage counts (the
    honest result when only recent news is available).

    ``articles``: optional pre-scored article frame (e.g. FinBERT re-score).
    When given, sentiment features are built in memory from it instead of
    reading the on-disk lexicon feature files; the stored corpus is never
    modified."""
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    from quantedge.features.feature_pipeline import FEATURE_REGISTRY
    from quantedge.labels.config import SplitConfig
    from quantedge.models.dataset import load_panel
    from quantedge.models.metrics import classification_metrics, simulate_signal

    base = Path(data_dir)
    panel, _ = load_panel(base, symbols, split_config=SplitConfig())
    # merge sentiment features per symbol
    sent_frames = []
    if sentiment_frames is not None:
        sent_frames = list(sentiment_frames)
    elif articles is not None:
        from quantedge.news.features import build_sentiment_features

        for symbol in symbols:
            bars_path = (
                base / "processed" / "bars" / f"{symbol.replace('^', 'IDX_')}_1d.parquet"
            )
            if not bars_path.is_file():
                continue
            bars = pd.read_parquet(bars_path, engine="pyarrow")[["timestamp"]]
            sent_frames.append(build_sentiment_features(bars, articles, symbol))
    else:
        for symbol in symbols:
            p = base / "features" / f"{symbol}_1d_sentiment_v1.parquet"
            if p.is_file():
                sent_frames.append(pd.read_parquet(p, engine="pyarrow"))
    if not sent_frames:
        return {
            "status": "INCONCLUSIVE",
            "reason": "no sentiment feature files found; run news build-features first",
        }
    sent = pd.concat(sent_frames, ignore_index=True)
    panel = panel.merge(sent, on=["timestamp", "symbol"], how="left", validate="one_to_one")
    panel = panel[panel[target].notna()].copy()

    coverage = {}
    count_col = next(
        (c for c in ("news_count_7d", "evt_news_count_7d") if c in panel.columns), None
    )
    for split in ("train", "val", "test"):
        rows = panel[panel["split"] == split]
        coverage[split] = {
            "rows": int(len(rows)),
            "with_news_7d": (
                int((rows[count_col].fillna(0) > 0).sum()) if count_col else 0
            ),
        }
    insufficient = [s for s, c in coverage.items() if c["with_news_7d"] < min_rows_per_split]
    if insufficient:
        return {
            "status": "INCONCLUSIVE",
            "reason": (
                f"insufficient sentiment-covered rows in splits {insufficient} "
                f"(need >= {min_rows_per_split} with news_count_7d>0 per split); "
                "historical news archives are not available from the configured "
                "sources, so no incremental-value claim can be made"
            ),
            "coverage": coverage,
            "min_rows_per_split": min_rows_per_split,
        }

    base_features = [s.name for s in FEATURE_REGISTRY if s.name in panel.columns]
    sent_features = [
        c for c in (sentiment_columns or SENTIMENT_FEATURE_COLUMNS) if c in panel.columns
    ]

    def _run(cols):
        def make():
            return Pipeline(
                [
                    ("imputer", SimpleImputer(strategy="median")),
                    ("scaler", StandardScaler()),
                    (
                        "model",
                        LogisticRegression(
                            max_iter=1000, class_weight="balanced", random_state=random_state
                        ),
                    ),
                ]
            )

        tr = panel[panel["split"] == "train"]
        model = make()
        model.fit(tr[cols], tr[target].astype(int).to_numpy() + 1)
        out = {}
        for split in ("val", "test"):
            rows = panel[panel["split"] == split]
            pred = model.predict(rows[cols]) - 1
            metrics = classification_metrics(rows[target].astype(int).to_numpy(), pred)
            meta = rows[["timestamp", "symbol", "next_log_ret"]].copy()
            meta["y_pred"] = pred
            sim, _ = simulate_signal(meta, cost_per_side=0.001)
            out[split] = {
                "balanced_accuracy": metrics["balanced_accuracy"],
                "macro_f1": metrics["macro_f1"],
                "sim_net": sim["total_net_return_pct"],
                "sim_pf": sim["profit_factor_daily"],
            }
        return out

    without = _run(base_features)
    with_sent = _run(base_features + sent_features)
    return {
        "status": "EVALUATED",
        "coverage": coverage,
        "without_sentiment": without,
        "with_sentiment": with_sent,
        "val_balanced_accuracy_delta": with_sent["val"]["balanced_accuracy"]
        - without["val"]["balanced_accuracy"],
        "note": "selection on validation only; test reported untouched",
    }
