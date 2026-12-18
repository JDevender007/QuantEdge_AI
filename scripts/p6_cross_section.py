"""P6 - cross-sectional stock ranking (QUANTEDGE AI 2.0, pre-registered).

Trains a classifier on top-vs-bottom terciles of the 5-day forward return
(TRAIN split only), scores every name on each date, and measures per-date
rank IC and quantile spreads against the equal-weight universe. The
comparison is relative by construction (RC4).

Usage:  py -3.12 scripts/p6_cross_section.py [--smoke]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from quantedge.models.classifiers import get_classifier  # noqa: E402
from quantedge.models.config import load_models_config  # noqa: E402
from quantedge.models.dataset import build_experiment_data  # noqa: E402
from quantedge.research.cross_section import (  # noqa: E402
    quantile_spreads,
    rank_ic,
    summarize,
)

CONFIG = ROOT / "experiments" / "2.0_phase1" / "configs" / "p6_cross_section.yaml"
REPORTS = ROOT / "experiments" / "2.0_phase1" / "reports"
FWD = "future_return_5"


def _tercile_labels(train: pd.DataFrame, return_col: str) -> pd.Series:
    """Per-date top/bottom tercile -> 1/0, middle dropped (NaN)."""
    grouped = train.groupby("timestamp")[return_col]
    low = grouped.transform(lambda s: s.quantile(1 / 3))
    high = grouped.transform(lambda s: s.quantile(2 / 3))
    values = train[return_col]
    labels = pd.Series(np.nan, index=train.index)
    labels[values >= high] = 1.0
    labels[values <= low] = 0.0
    return labels


QUANTILES = (0.05, 0.1, 0.2, 0.3)


def _evaluate(
    frame: pd.DataFrame, scores: np.ndarray, quantile: float
) -> tuple[dict, pd.DataFrame]:
    work = frame[["timestamp"]].copy()
    work["score"] = scores
    work["fwd"] = frame[FWD].to_numpy()
    ic = rank_ic(work, "score", "fwd")
    spreads_by_q = {
        q: quantile_spreads(work, "score", "fwd", quantile=q).set_index("timestamp")
        for q in QUANTILES
    }
    spreads = spreads_by_q[quantile]
    summary = summarize(ic, spreads)
    series = pd.DataFrame({"rank_ic": ic})
    for q, spread in spreads_by_q.items():
        series[f"long_short_q{int(q * 100):02d}"] = spread["long_short"]
    series["top_excess"] = spreads["top_excess"]
    series = series.reset_index().rename(columns={"index": "timestamp"})
    return summary, series


def main(smoke: bool = False, save_series: bool = False) -> int:
    spec = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    cfg = load_models_config(ROOT / "config")
    symbols = list(cfg.symbols)[:15] if smoke else list(cfg.symbols)
    target = spec["data"]["split_target"]
    print(f"loading panel: {len(symbols)} symbols")
    data = build_experiment_data(
        ROOT / "data",
        symbols,
        target=target,
        features_version=spec["data"]["features_version"],
        labels_version=spec["data"]["labels_version"],
        pit_index={},
    )
    assert FWD not in data.feature_columns, "forward return leaked into features"
    train, val, test = data.splits["train"], data.splits["val"], data.splits["test"]
    labels = _tercile_labels(train, FWD)
    keep = labels.notna()
    x_train = train.loc[keep, data.feature_columns]
    y_train = labels[keep].astype(int).to_numpy()
    print(f"train rows {len(train)}, labeled {len(x_train)}, features {len(data.feature_columns)}")

    quantile = float(spec["evaluation"]["quantile"])
    models = spec["training"]["models"]
    if smoke:
        models = models[:1]
    out: dict = {"pre_registration": str(CONFIG.relative_to(ROOT)), "symbols": symbols,
                 "models": {}}
    for name in models:
        print(f"fitting {name}")
        model = get_classifier(name, random_state=int(spec["training"]["random_state"]))
        model.fit(x_train, y_train)
        entry = {}
        series_records = {}
        for split_name, frame in (("val", val), ("test", test)):
            scores = model.predict_proba(frame[data.feature_columns])[:, 1]
            summary, series = _evaluate(frame, scores, quantile)
            entry[split_name] = summary
            series_records[split_name] = series.to_dict("records")
            s = summary
            print(
                f"    {split_name}: IC {s['ic_mean']:.4f} (t {s['ic_t']}) "
                f"top-excess {s['top_excess_mean']:.5f} (t {s['top_excess_t']}) "
                f"LS {s['long_short_mean']:.5f}"
            )
        if save_series:
            entry["series"] = series_records
        v = entry["val"]
        confirmed = (
            v["ic_mean"] > 0
            and v["ic_t"] > 2
            and v["top_excess_t"] > 2
            and v["ic_t_nonoverlap"] > 0
        )
        entry["verdict"] = "CONFIRMED" if confirmed else "KILL"
        out["models"][name] = entry

    REPORTS.mkdir(parents=True, exist_ok=True)
    suffix = "_smoke" if smoke else ("_series" if save_series else "")
    (REPORTS / f"p6_cross_section{suffix}.json").write_text(
        json.dumps(out, indent=2, default=str), encoding="utf-8"
    )
    (REPORTS / f"p6_cross_section{suffix}.md").write_text(render(out), encoding="utf-8")
    print(f"written: {REPORTS / f'p6_cross_section{suffix}.md'}")
    return 0


def render(out: dict) -> str:
    lines = [
        "# P6 - Cross-Sectional Ranking",
        "",
        f"Pre-registration: `{out['pre_registration']}`. Symbols: {len(out['symbols'])}. "
        "Forward return is evaluation-only; test never promotes.",
        "",
        "| Model | Split | Dates | IC mean | IC t | IC t (non-overlap) | "
        "Top excess | t | Long-short | t | Verdict |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for model, entry in out["models"].items():
        for split in ("val", "test"):
            s = entry[split]
            lines.append(
                f"| {model} | {split} | {s['n_dates']} | {s['ic_mean']:.4f} | "
                f"{s['ic_t']} | {s['ic_t_nonoverlap']} | {s['top_excess_mean']:.5f} | "
                f"{s['top_excess_t']} | {s['long_short_mean']:.5f} | "
                f"{s['long_short_t']} | {entry['verdict'] if split == 'val' else ''} |"
            )
    lines += [
        "",
        "Verdict rule (pre-registered): val IC > 0 with t > 2, val top-excess t > 2 and "
        "non-overlap IC t > 0; otherwise KILL.",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main(smoke="--smoke" in sys.argv, save_series="--series" in sys.argv))
