"""P6b - ranking economics: can the cross-sectional edge clear costs?

For each holding horizon H (5/10/20 days) trains the P6-style LightGBM
classifier on top-vs-bottom terciles of future_return_H, then measures the
top-K cohort's gross/net excess return per non-overlapping cohort.

Usage:  py -3.12 scripts/p6b_ranking_economics.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from statistics import NormalDist

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from quantedge.models.classifiers import get_classifier  # noqa: E402
from quantedge.models.config import load_models_config  # noqa: E402
from quantedge.models.dataset import build_experiment_data  # noqa: E402
from quantedge.research.cross_section import (  # noqa: E402
    cohort_returns,
    mean_t,
    non_overlapping,
)

CONFIG = ROOT / "experiments" / "2.0_phase1" / "configs" / "p6b_ranking_economics.yaml"
REPORTS = ROOT / "experiments" / "2.0_phase1" / "reports"


def _tercile_labels(train: pd.DataFrame, return_col: str) -> pd.Series:
    grouped = train.groupby("timestamp")[return_col]
    low = grouped.transform(lambda s: s.quantile(1 / 3))
    high = grouped.transform(lambda s: s.quantile(2 / 3))
    values = train[return_col]
    labels = pd.Series(float("nan"), index=train.index)
    labels[values >= high] = 1.0
    labels[values <= low] = 0.0
    return labels


def main() -> int:
    spec = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    cfg = load_models_config(ROOT / "config")
    symbols = list(cfg.symbols)
    horizons = [int(h) for h in spec["horizons"]["H"]]
    ks = [int(k) for k in spec["horizons"]["K"]]
    cost = float(spec["economics"]["cost_per_cohort"])
    n_configs = len(horizons) * len(ks)
    t_star = NormalDist().inv_cdf(1.0 - 0.025 / n_configs)

    print(f"loading panel: {len(symbols)} symbols")
    data = build_experiment_data(
        ROOT / "data",
        symbols,
        target=spec["data"]["split_target"],
        features_version=spec["data"]["features_version"],
        labels_version=spec["data"]["labels_version"],
        pit_index={},
    )
    train, val, test = data.splits["train"], data.splits["val"], data.splits["test"]

    out: dict = {
        "pre_registration": str(CONFIG.relative_to(ROOT)),
        "cost_per_cohort": cost,
        "t_star_bonferroni": round(float(t_star), 3),
        "n_configs": n_configs,
        "horizons": {},
    }
    for h in horizons:
        return_col = f"future_return_{h}"
        assert return_col not in data.feature_columns
        labels = _tercile_labels(train, return_col)
        keep = labels.notna() & train[return_col].notna()
        model = get_classifier("lightgbm", random_state=int(spec["data"]["random_state"]))
        model.fit(train.loc[keep, data.feature_columns], labels[keep].astype(int))
        entry: dict = {"k": {}}
        for split_name, frame in (("val", val), ("test", test)):
            scores = model.predict_proba(frame[data.feature_columns])[:, 1]
            scored = frame[["timestamp", return_col]].copy()
            scored["score"] = scores
            for k in ks:
                cohorts = cohort_returns(scored, "score", return_col, k=k, cost=cost)
                net = non_overlapping(
                    cohorts.set_index("timestamp")["net_excess"], every=h
                )
                gross = non_overlapping(
                    cohorts.set_index("timestamp")["gross_excess"], every=h
                )
                net_mean, net_t = mean_t(net)
                gross_mean, gross_t = mean_t(gross)
                entry["k"].setdefault(k, {})[split_name] = {
                    "n_cohorts": int(net.notna().sum()),
                    "gross_excess_mean": round(gross_mean, 6),
                    "gross_t": round(gross_t, 3),
                    "net_excess_mean": round(net_mean, 6),
                    "net_t": round(net_t, 3),
                }
                print(
                    f"H={h} K={k} {split_name}: gross {gross_mean * 1e4:.1f} bps "
                    f"(t {gross_t:.2f}) net {net_mean * 1e4:.1f} bps (t {net_t:.2f})"
                )
        clears = all(
            entry["k"][k]["val"]["net_excess_mean"] > 0
            and entry["k"][k]["val"]["net_t"] > t_star
            for k in ks
        )
        entry["any_k_clears"] = bool(
            any(
                entry["k"][k]["val"]["net_excess_mean"] > 0
                and entry["k"][k]["val"]["net_t"] > t_star
                for k in ks
            )
        )
        entry["all_k_clear"] = clears
        out["horizons"][str(h)] = entry

    out["verdict"] = (
        "CLEARS COSTS" if any(v["any_k_clears"] for v in out["horizons"].values()) else "KILL"
    )
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "p6b_ranking_economics.json").write_text(
        json.dumps(out, indent=2), encoding="utf-8"
    )
    (REPORTS / "p6b_ranking_economics.md").write_text(render(out), encoding="utf-8")
    print(f"verdict: {out['verdict']}")
    print(f"written: {REPORTS / 'p6b_ranking_economics.md'}")
    return 0


def render(out: dict) -> str:
    lines = [
        "# P6b - Ranking Economics: Can the Edge Clear Costs?",
        "",
        f"Pre-registration: `{out['pre_registration']}`. Cost per cohort "
        f"{out['cost_per_cohort'] * 1e4:.1f} bps (verified all-in at Rs 100k). "
        f"{out['n_configs']} configs -> Bonferroni t* = {out['t_star_bonferroni']}.",
        "",
        "| H (days) | K | Split | Cohorts | Gross excess | t | Net excess | t |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for h, entry in out["horizons"].items():
        for k, splits in entry["k"].items():
            for split, s in splits.items():
                lines.append(
                    f"| {h} | {k} | {split} | {s['n_cohorts']} | "
                    f"{s['gross_excess_mean'] * 1e4:.1f} bps | {s['gross_t']} | "
                    f"{s['net_excess_mean'] * 1e4:.1f} bps | {s['net_t']} |"
                )
    lines += [
        "",
        f"**Verdict: {out['verdict']}** (val net excess > 0 with t > t* for at least one "
        "H,K; test reported only).",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
