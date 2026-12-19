"""P8 revisit - ranking ensemble & portfolio construction (pre-registered).

Two variants, fixed in advance:
  A. ensemble: mean per-date percentile rank of LR and LGBM scores, EW top-10.
  B. inverse-vol weighting inside the LGBM top-10 cohort.
Reference (P6b): LGBM EW top-10 H=5 val net excess -30.9 bps (t -3.04).

Usage:  py -3.12 scripts/p8_ranking_ensemble.py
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
    percentile_rank,
    rank_ic,
)

CONFIG = ROOT / "experiments" / "2.0_phase1" / "configs" / "p8_ranking_ensemble.yaml"
REPORTS = ROOT / "experiments" / "2.0_phase1" / "reports"
FWD = "future_return_5"
K = 10
H = 5
COST = 0.00378
N_VARIANTS = 2


def _tercile_labels(train: pd.DataFrame) -> pd.Series:
    grouped = train.groupby("timestamp")[FWD]
    low = grouped.transform(lambda s: s.quantile(1 / 3))
    high = grouped.transform(lambda s: s.quantile(2 / 3))
    values = train[FWD]
    labels = pd.Series(float("nan"), index=train.index)
    labels[values >= high] = 1.0
    labels[values <= low] = 0.0
    return labels


def main() -> int:
    spec = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    del spec
    cfg = load_models_config(ROOT / "config")
    symbols = list(cfg.symbols)
    data = build_experiment_data(ROOT / "data", symbols, target="direction_5", pit_index={})
    assert FWD not in data.feature_columns
    train, val, test = data.splits["train"], data.splits["val"], data.splits["test"]
    labels = _tercile_labels(train)
    keep = labels.notna() & train[FWD].notna()
    x_train = train.loc[keep, data.feature_columns]
    y_train = labels[keep].astype(int).to_numpy()

    models = {}
    for name in ("logistic_regression", "lightgbm"):
        print(f"fitting {name}")
        model = get_classifier(name, random_state=42)
        model.fit(x_train, y_train)
        models[name] = model

    t_star = NormalDist().inv_cdf(1.0 - 0.025 / N_VARIANTS)
    out: dict = {"t_star_bonferroni": round(float(t_star), 3), "variants": {}}
    for split_name, frame in (("val", val), ("test", test)):
        scored = frame[["timestamp", FWD, "realized_vol_20"]].copy()
        for name, model in models.items():
            scored[f"score_{name}"] = model.predict_proba(frame[data.feature_columns])[:, 1]
        scored["score_ensemble"] = (
            percentile_rank(scored, "score_logistic_regression")
            + percentile_rank(scored, "score_lightgbm")
        ) / 2.0

        variants = {
            "A_ensemble_ew_top10": cohort_returns(
                scored, "score_ensemble", FWD, k=K, cost=COST
            ),
            "B_lgbm_invvol_top10": cohort_returns(
                scored, "score_lightgbm", FWD, k=K, cost=COST, weight_col="realized_vol_20"
            ),
        }
        ic = rank_ic(scored.rename(columns={"score_ensemble": "score"}), "score", FWD)
        ic_mean, ic_t = mean_t(ic)
        out["variants"].setdefault("ensemble_ic", {})[split_name] = {
            "mean": round(ic_mean, 5),
            "t": round(ic_t, 3),
        }
        for variant, cohorts in variants.items():
            net = non_overlapping(cohorts.set_index("timestamp")["net_excess"], every=H)
            gross = non_overlapping(cohorts.set_index("timestamp")["gross_excess"], every=H)
            net_mean, net_t = mean_t(net)
            gross_mean, gross_t = mean_t(gross)
            entry = out["variants"].setdefault(variant, {})
            entry[split_name] = {
                "n_cohorts": int(net.notna().sum()),
                "gross_excess_mean": round(gross_mean, 6),
                "gross_t": round(gross_t, 3),
                "net_excess_mean": round(net_mean, 6),
                "net_t": round(net_t, 3),
            }
            print(
                f"{variant} {split_name}: gross {gross_mean * 1e4:.1f} bps (t {gross_t:.2f}) "
                f"net {net_mean * 1e4:.1f} bps (t {net_t:.2f})"
            )

    for variant in ("A_ensemble_ew_top10", "B_lgbm_invvol_top10"):
        v = out["variants"][variant]["val"]
        out["variants"][variant]["verdict"] = (
            "USEFUL"
            if v["net_excess_mean"] > 0 and v["net_t"] > float(t_star)
            else "KILL"
        )
    out["reference"] = "P6b LGBM EW top-10 H=5: val net -30.9 bps (t -3.04)"

    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "p8_ranking_ensemble.json").write_text(
        json.dumps(out, indent=2), encoding="utf-8"
    )
    (REPORTS / "p8_ranking_ensemble.md").write_text(render(out), encoding="utf-8")
    print(f"written: {REPORTS / 'p8_ranking_ensemble.md'}")
    return 0


def render(out: dict) -> str:
    lines = [
        "# P8 Revisit - Ranking Ensemble & Portfolio Construction",
        "",
        f"Pre-registration: `experiments/2.0_phase1/configs/p8_ranking_ensemble.yaml`. "
        f"Reference: {out['reference']}. Bonferroni t* = {out['t_star_bonferroni']}.",
        "",
        "| Variant | Split | Cohorts | Gross excess | t | Net excess | t | Verdict |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for variant, entry in out["variants"].items():
        if variant == "ensemble_ic":
            for split, s in entry.items():
                lines.append(
                    f"| ensemble IC | {split} | | | {s['t']} | {s['mean']} | | |"
                )
            continue
        for split in ("val", "test"):
            s = entry[split]
            lines.append(
                f"| {variant} | {split} | {s['n_cohorts']} | "
                f"{s['gross_excess_mean'] * 1e4:.1f} bps | {s['gross_t']} | "
                f"{s['net_excess_mean'] * 1e4:.1f} bps | {s['net_t']} | "
                f"{entry.get('verdict', '') if split == 'val' else ''} |"
            )
    lines += [
        "",
        "Rule: USEFUL only if val net excess > 0 and val net t > t*; otherwise KILL.",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
