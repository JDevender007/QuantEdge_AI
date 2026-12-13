"""Point-in-time monthly momentum portfolio diagnostic (cycle 13).

Classic 12-1 momentum: at each month-end, rank PIT universe members by
adj-close return from month-12 to month-1 (skipping the most recent
month), hold the top quintile equal-weight for the following month.
Benchmark: PIT equal-weight of all members, same turnover-cost model.

Costs: charged per side on traded notional fraction (buys + sells),
default 25 bps/side approximating delivery all-in (brokerage ~5bps +
STT 10bps + stamp/exchange ~1.5bps + slippage/spread ~7bps). Use
--cost-bps 0 for gross. Research diagnostic only — not a strategy in
the trading path, no orders are generated.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from quantedge.data.universe_history import is_member, load_membership_index


def _month_end_closes(bars: pd.DataFrame) -> pd.Series:
    price_col = "adj_close" if "adj_close" in bars.columns else "close"
    s = bars.sort_values("timestamp").set_index("timestamp")[price_col].astype(float)
    return s.resample("ME").last()


def _stats(monthly: pd.Series) -> dict:
    r = monthly.dropna()
    if len(r) < 3:
        return {"months": int(len(r))}
    growth = (1.0 + r).cumprod()
    years = len(r) / 12.0
    drawdown = growth / growth.cummax() - 1.0
    return {
        "months": int(len(r)),
        "total_return_pct": round(float(growth.iloc[-1] - 1.0), 4),
        "cagr_pct": round(float(growth.iloc[-1] ** (1.0 / years) - 1.0), 4),
        "ann_vol_pct": round(float(r.std() * np.sqrt(12.0)), 4),
        "sharpe_rf0": round(float(r.mean() / r.std() * np.sqrt(12.0)), 4) if r.std() > 0 else None,
        "max_drawdown_pct": round(float(drawdown.min()), 4),
        "win_months_pct": round(float((r > 0).mean()), 4),
    }


def run(data_dir: Path, config_dir: Path, cost_bps_side: float) -> dict:
    index = load_membership_index(config_dir / "universe_history.csv")
    bars_dir = data_dir / "processed" / "bars"
    closes: dict[str, pd.Series] = {}
    for symbol in sorted(index):
        path = bars_dir / f"{symbol.replace('^', 'IDX_')}_1d.parquet"
        if not path.is_file():
            continue
        bars = pd.read_parquet(path, engine="pyarrow", columns=None)
        cols = [c for c in ("timestamp", "adj_close", "close") if c in bars.columns]
        closes[symbol] = _month_end_closes(bars[cols])
    panel = pd.DataFrame(closes).sort_index()
    months = panel.index

    mom_returns: list[tuple] = []
    bench_returns: list[tuple] = []
    prev_mom: set[str] = set()
    prev_bench: set[str] = set()
    turn_mom: list[float] = []
    turn_bench: list[float] = []

    def traded_fraction(new: set[str], old: set[str]) -> float:
        if not new or not old:
            return 1.0
        buys = len(new - old) / len(new)
        sells = len(old - new) / len(old)
        return buys + sells

    for i in range(12, len(months) - 1):
        formation_date = months[i].date()
        score = panel.iloc[i - 1] / panel.iloc[i - 12] - 1.0
        ret_next = panel.iloc[i + 1] / panel.iloc[i] - 1.0
        eligible = [
            s
            for s in panel.columns
            if is_member(index, s, formation_date)
            and pd.notna(score.get(s))
            and pd.notna(ret_next.get(s))
        ]
        if len(eligible) < 10:
            continue
        ranked = sorted(eligible, key=lambda s: float(score[s]), reverse=True)
        k = max(1, int(round(0.2 * len(ranked))))
        top = set(ranked[:k])
        mom_ret = float(ret_next[list(top)].mean())
        bench_ret = float(ret_next[eligible].mean())
        t_mom = traded_fraction(top, prev_mom) if prev_mom else 1.0
        t_bench = traded_fraction(set(eligible), prev_bench) if prev_bench else 1.0
        cost = cost_bps_side / 10_000.0
        mom_returns.append((months[i + 1], mom_ret - t_mom * cost))
        bench_returns.append((months[i + 1], bench_ret - t_bench * cost))
        turn_mom.append(t_mom)
        turn_bench.append(t_bench)
        prev_mom, prev_bench = top, set(eligible)

    def to_series(rows):
        s = pd.Series({ts: r for ts, r in rows}, dtype=float)
        s.index = pd.to_datetime(s.index)
        return s.sort_index()

    mom_s, bench_s = to_series(mom_returns), to_series(bench_returns)

    def yearly(s: pd.Series) -> dict:
        out = {}
        for year, grp in s.groupby(s.index.year):
            out[str(int(year))] = round(float((1.0 + grp).prod() - 1.0), 4)
        return out

    def subperiod(s: pd.Series, start: str, end: str) -> dict:
        tz = getattr(s.index, "tz", None)
        lo = pd.Timestamp(start, tz=tz) if tz is not None else pd.Timestamp(start)
        hi = pd.Timestamp(end, tz=tz) if tz is not None else pd.Timestamp(end)
        sub = s.loc[lo:hi]
        return _stats(sub) if len(sub) >= 3 else {"months": int(len(sub))}

    excess = mom_s - bench_s
    return {
        "cost_bps_per_side": cost_bps_side,
        "symbols_with_bars": len(closes),
        "momentum": _stats(mom_s),
        "benchmark_pit_equal_weight": _stats(bench_s),
        "excess_monthly_mean_pct": round(float(excess.mean()), 6) if len(excess) else None,
        "excess_tstat": round(float(excess.mean() / (excess.std() / np.sqrt(len(excess)))), 3)
        if len(excess) > 3 and excess.std() > 0
        else None,
        "avg_turnover_per_month_momentum": round(float(np.mean(turn_mom)), 4) if turn_mom else None,
        "avg_turnover_per_month_benchmark": round(float(np.mean(turn_bench)), 4)
        if turn_bench
        else None,
        "yearly_momentum_pct": yearly(mom_s),
        "yearly_benchmark_pct": yearly(bench_s),
        "subperiods_momentum": {
            "2016-2019": subperiod(mom_s, "2016-01-01", "2019-12-31"),
            "2020-2022": subperiod(mom_s, "2020-01-01", "2022-12-31"),
            "2023-end": subperiod(mom_s, "2023-01-01", mom_s.index[-1].isoformat()),
        },
        "window": {
            "first_return_month": str(mom_s.index[0].date()) if len(mom_s) else None,
            "last_return_month": str(mom_s.index[-1].date()) if len(mom_s) else None,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--config-dir", type=Path, default=Path("config"))
    parser.add_argument("--cost-bps", type=float, default=25.0, help="per side")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    result = run(args.data_dir, args.config_dir, args.cost_bps)
    print(json.dumps(result, indent=2, default=str))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
