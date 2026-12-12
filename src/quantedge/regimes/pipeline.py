"""Regime pipeline: fetch VIX if needed -> inputs -> fit train-only -> save."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import yaml

from quantedge.core.exceptions import ConfigError
from quantedge.data.storage import ParquetStore
from quantedge.labels.config import SplitConfig
from quantedge.labels.splits import assign_split_column
from quantedge.regimes.detectors import (
    HMMRegimeDetector,
    KMeansRegimeDetector,
    VolatilityRuleDetector,
)
from quantedge.regimes.evaluation import performance_by_regime, regime_stability
from quantedge.regimes.inputs import build_regime_inputs


def load_regime_config(config_dir: Path | str) -> dict:
    path = Path(config_dir) / "regimes.yaml"
    if not path.is_file():
        raise ConfigError(f"Config file not found: {path}")
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def ensure_vix_bars(
    data_dir: Path | str, store: ParquetStore, fetch_if_missing: bool = True
) -> pd.DataFrame | None:
    path = store.processed_path("^INDIAVIX", "1d")
    if path.is_file():
        return pd.read_parquet(path, engine="pyarrow")
    if not fetch_if_missing:
        return None
    from quantedge.data.pipeline import IngestionPipeline
    from quantedge.data.providers.yahoo import YahooChartProvider
    from quantedge.data.schemas import Instrument

    pipeline = IngestionPipeline(
        YahooChartProvider(), store, Path(data_dir) / ".." / "reports" / "data_quality"
    )
    result = pipeline.ingest_symbol(
        Instrument(
            symbol="^INDIAVIX",
            exchange="NSE",
            instrument_type="benchmark",
            provider_symbol="^INDIAVIX",
        ),
        frequency="1d",
        period="1y",
    )
    if result.status != "ok":
        raise RuntimeError(f"India VIX ingestion failed: {result.error}")
    return pd.read_parquet(path, engine="pyarrow")


def build_regimes(data_dir: Path | str, config_dir: Path | str, fetch_vix: bool = True) -> dict:
    cfg = load_regime_config(config_dir)
    base = Path(data_dir)
    store = ParquetStore(base)
    bench = pd.read_parquet(store.processed_path("^NSEI", "1d"), engine="pyarrow")
    vix = ensure_vix_bars(base, store, fetch_if_missing=fetch_vix)
    inputs = build_regime_inputs(bench, vix, vol_lookback=int(cfg.get("vol_lookback", 20)))
    inputs = inputs.sort_values("timestamp", kind="stable").reset_index(drop=True)

    # Train/val/test assignment identical to Phase 4 labels for ^NSEI when available.
    labels_path = base / "labels" / "IDX_NSEI_1d_v1.parquet"
    if labels_path.is_file():
        lab = pd.read_parquet(labels_path, engine="pyarrow")
        ends = lab["max_label_end_idx"].to_numpy(dtype=float)
        if len(ends) != len(inputs):
            raise ValueError("benchmark bars and ^NSEI labels length mismatch")
        inputs["split"] = assign_split_column(
            len(inputs), ends, **SplitConfig().model_dump()
        ).to_numpy()
    else:
        inputs["split"] = "dropped"
        inputs.loc[: int(0.6 * len(inputs)), "split"] = "train"

    train = inputs[inputs["split"] == "train"]
    rule = VolatilityRuleDetector(
        high_quantile=float(cfg.get("vol_high_quantile", 0.75)),
        low_quantile=float(cfg.get("vol_low_quantile", 0.25)),
    ).fit(train)
    kmeans = KMeansRegimeDetector(
        n_clusters=int(cfg.get("n_clusters", 3)), random_state=int(cfg.get("random_state", 42))
    ).fit(train)
    hmm = HMMRegimeDetector(
        n_components=int(cfg.get("hmm_components", 3)),
        random_state=int(cfg.get("random_state", 42)),
    ).fit(train)

    out = inputs.copy()
    out["regime_rule"] = rule.predict(out).to_numpy()
    out["regime_kmeans"] = kmeans.predict(out).to_numpy()
    hmm_probs = hmm.filtered_probabilities(out)
    out["regime_hmm"] = hmm.predict(out).to_numpy()
    for j in range(hmm_probs.shape[1]):
        comp_name = hmm.component_names_[j].lower()
        out[f"hmm_prob_{comp_name}"] = hmm_probs[:, j]

    report = {
        "built_at": datetime.now(UTC).isoformat(),
        "rows": int(len(out)),
        "config": cfg,
        "rule_thresholds": {"vol_high": rule.vol_high_, "vol_low": rule.vol_low_},
        "kmeans_centers": kmeans.centers_.round(6).to_dict(orient="index"),
        "kmeans_cluster_names": {str(k): v for k, v in kmeans.cluster_names_.items()},
        "hmm_component_names": {str(k): v for k, v in hmm.component_names_.items()},
        "stability": {
            col: regime_stability(out[col])
            for col in ("regime_rule", "regime_kmeans", "regime_hmm")
        },
        "performance_by_regime": {
            col: performance_by_regime(out, col)
            for col in ("regime_rule", "regime_kmeans", "regime_hmm")
        },
        "split_counts": {str(k): int(v) for k, v in out["split"].value_counts().items()},
        "vix_coverage_pct": float(out["india_vix"].notna().mean()),
    }

    regimes_dir = base / "regimes"
    regimes_dir.mkdir(parents=True, exist_ok=True)
    path = regimes_dir / "benchmark_regimes_v1.parquet"
    out.to_parquet(path, engine="pyarrow", index=False)
    report_path = regimes_dir / "benchmark_regimes_v1.meta.json"
    report_path.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    return {"path": str(path), "meta_path": str(report_path), "report": report, "frame": out}
