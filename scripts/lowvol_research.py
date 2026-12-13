"""Point-in-time low-volatility portfolio diagnostic (cycle 17).

At each month-end, rank PIT universe members by trailing 6-month
realized volatility (daily adj-close log returns, >=100 obs), hold the
lowest-volatility quintile equal-weight for the following month.
Benchmark: PIT equal-weight of all volatility-eligible members, same
turnover-cost model as scripts/momentum_research.py (default
25 bps/side). Research diagnostic only — no orders are generated.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from quantedge.data.universe_history import is_member, load_membership_index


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
    daily_rets: dict[str, pd.Series] = {}
    for symbol in sorted(index):
        path = bars_dir / f"{symbol.replace('^', 'IDX_')}_1d.parquet"
        if not path.is_file():
            continue
        bars = pd.read_parquet(path, engine="pyarrow")
        price_col = "adj_close" if "adj_close" in bars.columns else "close"
        s = bars.sort_values("timestamp").set_index("timestamp")[price_col].astype(float)
        closes[symbol] = s.resample("ME").last()
        daily_rets[symbol] = np.log(s / s.shift(1))
    panel = pd.DataFrame(closes).sort_index()
    months = panel.index

    def trailing_vol(symbol: str, month_end) -> float:
        rets = daily_rets[symbol]
        window = rets.loc[month_end - pd.Timedelta(days=183) : month_end].dropna()
        if len(window) < 100:
            return np.nan
        return float(window.std())

    lowvol_returns: list[tuple] = []
    bench_returns: list[tuple] = []
    prev_low: set[str] = set()
    prev_bench: set[str] = set()
    turn_low: list[float] = []
    turn_bench: list[float] = []

    def traded_fraction(new: set[str], old: set[str]) -> float:
        if not new or not old:
            return 1.0
        return len(new - old) / len(new) + len(old - new) / len(old)

    for i in range(6, len(months) - 1):
        formation_date = months[i].date()
        ret_next = panel.iloc[i + 1] / panel.iloc[i] - 1.0
        vols = {
            s: trailing_vol(s, months[i])
            for s in panel.columns
            if is_member(index, s, formation_date) and pd.notna(ret_next.get(s))
        }
        eligible = [s for s, v in vols.items() if np.isfinite(v)]
        if len(eligible) < 10:
            continue
        ranked = sorted(eligible, key=lambda s: vols[s])
        k = max(1, int(round(0.2 * len(ranked))))
        low = set(ranked[:k])
        low_ret = float(ret_next[list(low)].mean())
        bench_ret = float(ret_next[eligible].mean())
        t_low = traded_fraction(low, prev_low) if prev_low else 1.0
        t_bench = traded_fraction(set(eligible), prev_bench) if prev_bench else 1.0
        cost = cost_bps_side / 10_000.0
        lowvol_returns.append((months[i + 1], low_ret - t_low * cost))
        bench_returns.append((months[i + 1], bench_ret - t_bench * cost))
        turn_low.append(t_low)
        turn_bench.append(t_bench)
        prev_low, prev_bench = low, set(eligible)

    def to_series(rows):
        s = pd.Series({ts: r for ts, r in rows}, dtype=float)
        s.index = pd.to_datetime(s.index)
        return s.sort_index()

    low_s, bench_s = to_series(lowvol_returns), to_series(bench_returns)

    def yearly(s: pd.Series) -> dict:
        return {
            str(int(y)): round(float((1.0 + g).prod() - 1.0), 4) for y, g in s.groupby(s.index.year)
        }

    def subperiod(s: pd.Series, start: str, end: str) -> dict:
        tz = getattr(s.index, "tz", None)
        lo = pd.Timestamp(start, tz=tz) if tz is not None else pd.Timestamp(start)
        hi = pd.Timestamp(end, tz=tz) if tz is not None else pd.Timestamp(end)
        sub = s.loc[lo:hi]
        return _stats(sub) if len(sub) >= 3 else {"months": int(len(sub))}

    excess = low_s - bench_s
    return {
        "cost_bps_per_side": cost_bps_side,
        "symbols_with_bars": len(closes),
        "lowvol": _stats(low_s),
        "benchmark_pit_equal_weight": _stats(bench_s),
        "excess_monthly_mean_pct": round(float(excess.mean()), 6) if len(excess) else None,
        "excess_tstat": round(float(excess.mean() / (excess.std() / np.sqrt(len(excess)))), 3)
        if len(excess) > 3 and excess.std() > 0
        else None,
        "avg_turnover_per_month_lowvol": round(float(np.mean(turn_low)), 4) if turn_low else None,
        "avg_turnover_per_month_benchmark": round(float(np.mean(turn_bench)), 4)
        if turn_bench
        else None,
        "yearly_lowvol_pct": yearly(low_s),
        "yearly_benchmark_pct": yearly(bench_s),
        "subperiods_lowvol": {
            "2016-2019": subperiod(low_s, "2016-01-01", "2019-12-31"),
            "2020-2022": subperiod(low_s, "2020-01-01", "2022-12-31"),
            "2023-end": subperiod(low_s, "2023-01-01", low_s.index[-1].isoformat()),
        },
        "window": {
            "first_return_month": str(low_s.index[0].date()) if len(low_s) else None,
            "last_return_month": str(low_s.index[-1].date()) if len(low_s) else None,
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
