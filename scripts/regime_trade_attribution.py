"""Regime trade-attribution diagnostic (Cycle 30, read-only).

Attributes positional/swing deep-panel backtest P&L to the market regime at
entry, under both detectors (regime_rule = 5 labels, regime_hmm = 3 labels).

CAVEATS (do not skip):
- Regime labels are fit on the whole sample (rule thresholds from the train
  split, HMM via Viterbi) -> this is ATTRIBUTION, not a tradable gate.
- Entry is matched to the regime of the same session (timestamps normalized,
  both tz-aware UTC).
- Post-hoc slicing across 5 regimes: nominal significance needs a
  multiple-comparison discount.

Usage: py -3.12 scripts/regime_trade_attribution.py
"""

import json
import math
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[1]

RUNS = {
    "positional": REPO / "reports/backtests/positional_event_20261217T163105.json",
    "swing": REPO / "reports/backtests/swing_event_20261217T163245.json",
}
FOCUS = {"positional": "SIDEWAYS", "swing": "HIGH_VOLATILITY"}


def pf(vals: list[float]) -> float:
    gains = sum(v for v in vals if v > 0)
    losses = -sum(v for v in vals if v < 0)
    return gains / losses if losses > 0 else float("inf")


def z2p(w1: int, n1: int, w2: int, n2: int) -> float:
    p = (w1 + w2) / (n1 + n2)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    return (w1 / n1 - w2 / n2) / se if se else float("nan")


def tstat(a: pd.Series, b: pd.Series) -> float:
    se = math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    return (a.mean() - b.mean()) / se if se else float("nan")


def main() -> None:
    reg = pd.read_parquet(REPO / "data/regimes/benchmark_regimes_v1.parquet")
    reg = reg.sort_values("timestamp")
    reg["date"] = pd.to_datetime(reg["timestamp"]).dt.normalize()
    print(
        "regime rows:",
        len(reg),
        "range:",
        str(reg["timestamp"].min())[:10],
        "->",
        str(reg["timestamp"].max())[:10],
    )
    print("regime_rule counts:", reg["regime_rule"].value_counts().to_dict())
    print("regime_hmm counts:", reg["regime_hmm"].value_counts().to_dict())
    print("last 10 sessions rule vs hmm:")
    for _, r in reg[["timestamp", "regime_rule", "regime_hmm"]].tail(10).iterrows():
        print(f"  {str(r['timestamp'])[:10]}  rule={r['regime_rule']:16s} hmm={r['regime_hmm']}")
    r2026 = reg[reg["timestamp"] >= "2026-01-01"]["regime_rule"].value_counts().to_dict()
    print("rule counts 2026:", r2026)

    for fam, path in RUNS.items():
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        trades = pd.DataFrame(
            {
                "entry": pd.to_datetime([t["entry_time"] for t in d["trades"]]).normalize(),
                "pnl": [t["pnl_inr"] for t in d["trades"]],
            }
        )
        m = pd.merge_asof(
            trades.sort_values("entry"),
            reg[["date", "regime_rule", "regime_hmm"]],
            left_on="entry",
            right_on="date",
            direction="backward",
        )
        windows = [
            (
                pd.to_datetime(str(f["metrics"]["start"])[:10]),
                pd.to_datetime(str(f["metrics"]["end"])[:10]),
            )
            for f in d["folds"]
        ]

        def fold_of(ts, wins=windows):
            for i, (s, e) in enumerate(wins):
                if s <= ts <= e:
                    return i
            return None

        entry = m["entry"]
        m["entry_naive"] = entry.dt.tz_localize(None) if entry.dt.tz is not None else entry
        m["fold"] = m["entry_naive"].apply(fold_of)
        m["year"] = m["entry_naive"].dt.year

        for col in ("regime_rule", "regime_hmm"):
            print(f"\n================ {fam} | by {col} | n={len(m)} ================")
            for r, g in m.groupby(col):
                print(
                    f"  {r:16s}: n={len(g):3d}  win={(g['pnl'] > 0).mean():.3f}  "
                    f"total=Rs{g['pnl'].sum():+9,.0f}  "
                    f"exp=Rs{g['pnl'].mean():+7.1f}  PF={pf(g['pnl'].tolist()):.3f}"
                )
            if col == "regime_rule":
                piv = (
                    m.pivot_table(index="year", columns=col, values="pnl", aggfunc="sum")
                    .fillna(0)
                )
                n_piv = (
                    m.pivot_table(index="year", columns=col, values="pnl", aggfunc="size")
                    .fillna(0)
                )
                print("--- year x regime pnl (Rs), n in parens ---")
                for y in piv.index:
                    cells = "  ".join(
                        f"{r}={v:+,.0f}(n{int(n_piv.loc[y, r])})" for r, v in piv.loc[y].items()
                    )
                    print(f"  {y}: total={piv.loc[y].sum():+8,.0f}  {cells}")
                print("--- fold composition ---")
                for f, g in m.groupby("fold"):
                    if g.empty:
                        continue
                    shares = g[col].value_counts(normalize=True).to_dict()
                    shares_s = " ".join(f"{r}:{v:.0%}" for r, v in sorted(shares.items()))
                    print(f"  fold {f}: n={len(g)} pnl=Rs{g['pnl'].sum():+,.0f}  {shares_s}")

        focus = FOCUS[fam]
        f = m[m["regime_rule"] == focus]
        o = m[m["regime_rule"] != focus]
        w1, n1 = int((f["pnl"] > 0).sum()), len(f)
        w2, n2 = int((o["pnl"] > 0).sum()), len(o)
        print(f"--- {focus} vs rest (regime_rule): ---")
        print(
            f"  {focus}: n={n1} win={w1 / n1:.3f} "
            f"total=Rs{f['pnl'].sum():+,.0f} PF={pf(f['pnl'].tolist()):.3f}"
        )
        print(
            f"  rest   : n={n2} win={w2 / n2:.3f} "
            f"total=Rs{o['pnl'].sum():+,.0f} PF={pf(o['pnl'].tolist()):.3f}"
        )
        print(
            f"  z(win rate)={z2p(w1, n1, w2, n2):+.2f}  "
            f"t(expectancy)={tstat(f['pnl'], o['pnl']):+.2f}"
        )


if __name__ == "__main__":
    main()
