"""Fundamentals fetch + PIT feature files (improvement cycle 3)."""

from __future__ import annotations

import time
from pathlib import Path

import pandas as pd

from quantedge.core.exceptions import ProviderError
from quantedge.core.logging import get_logger
from quantedge.fundamentals.features import build_fundamental_features
from quantedge.fundamentals.screener import fetch_screener_company

log = get_logger(__name__)


def fetch_fundamentals(
    symbols: list[str], data_dir: Path | str, delay_seconds: float = 0.4, session_get=None
) -> dict:
    if session_get is None:
        import requests

        session_get = requests.get
    quarterly_parts: list[pd.DataFrame] = []
    annual_parts: list[pd.DataFrame] = []
    date_rows: list[dict] = []
    failures: dict[str, str] = {}
    nse_failures: dict[str, str] = {}
    for symbol in symbols:
        try:
            q, a = fetch_screener_company(symbol, session_get)
            if not q.empty:
                quarterly_parts.append(q)
            if not a.empty:
                annual_parts.append(a)
        except ProviderError as exc:
            failures[symbol] = str(exc)
            log.warning("fundamentals fetch failed for %s: %s", symbol, exc)
        # Exact NSE filing announcement dates (falls back to +60d lag in features)
        try:
            from quantedge.fundamentals.nse_filings import fetch_result_dates

            dates = fetch_result_dates(symbol, session_get=session_get)
            for period_end, announced in sorted(dates.items()):
                date_rows.append(
                    {"symbol": symbol, "period_end": period_end, "announced_at": announced}
                )
        except Exception as exc:  # recorded per symbol, never silent
            nse_failures[symbol] = f"{type(exc).__name__}: {exc}"
            log.warning("NSE result-date fetch failed for %s: %s", symbol, exc)
        if delay_seconds:
            time.sleep(delay_seconds)
    external = Path(data_dir) / "external"
    external.mkdir(parents=True, exist_ok=True)
    q_path = external / "fundamentals_quarterly.parquet"
    a_path = external / "fundamentals_annual.parquet"
    q_df = (
        pd.concat(quarterly_parts, ignore_index=True)
        if quarterly_parts
        else pd.DataFrame(
            columns=["symbol", "period_end", "sales", "operating_profit", "net_profit", "eps"]
        )
    )
    a_df = (
        pd.concat(annual_parts, ignore_index=True)
        if annual_parts
        else pd.DataFrame(
            columns=["symbol", "period_end", "sales", "operating_profit", "net_profit", "eps"]
        )
    )
    q_df.to_parquet(q_path, engine="pyarrow", index=False)
    a_df.to_parquet(a_path, engine="pyarrow", index=False)
    dates_path = external / "fundamentals_announcement_dates.parquet"
    dates_df = pd.DataFrame(date_rows, columns=["symbol", "period_end", "announced_at"])
    dates_df.to_parquet(dates_path, engine="pyarrow", index=False)
    return {
        "symbols_requested": len(symbols),
        "symbols_failed": failures,
        "nse_date_failures": nse_failures,
        "announcement_date_rows": int(len(dates_df)),
        "announcement_dates_path": str(dates_path),
        "quarterly_rows": int(len(q_df)),
        "annual_rows": int(len(a_df)),
        "quarterly_path": str(q_path),
        "annual_path": str(a_path),
        "note": (
            "actual NSE result-filing dates where parsed; "
            "missing periods fall back to period_end + 60d"
        ),
    }


_DATE_COLS = ["symbol", "period_end", "announced_at"]


def merge_announcement_dates(
    existing: pd.DataFrame, fetched: pd.DataFrame
) -> pd.DataFrame:
    """Merge refreshed NSE result-announcement rows into the stored set.

    Existing rows are authoritative: a re-fetch that fails, truncates, or
    disagrees can never delete or rewrite stored history - only genuinely new
    (symbol, period_end) pairs are added. This is deliberately NOT the
    wholesale overwrite `fetch_fundamentals` performs (one failed symbol would
    silently drop all of its rows).
    """
    frames = [f for f in (fetched, existing) if f is not None and not f.empty]
    if not frames:
        return pd.DataFrame(columns=_DATE_COLS)
    out = pd.concat(frames, ignore_index=True)
    out["symbol"] = out["symbol"].astype(str)
    out["period_end"] = pd.to_datetime(out["period_end"])
    out["announced_at"] = pd.to_datetime(out["announced_at"], utc=True)
    # existing is concatenated last and therefore wins any conflict
    out = out.drop_duplicates(subset=["symbol", "period_end"], keep="last")
    return out[_DATE_COLS].sort_values(
        ["symbol", "period_end"], kind="stable"
    ).reset_index(drop=True)


def refresh_announcement_dates(
    symbols: list[str], data_dir: Path | str, delay_seconds: float = 0.4,
    session_get=None,
) -> dict:
    """Fetch-only refresh of fundamentals_announcement_dates.parquet.

    Never touches the Screener quarterly/annual files. Per-symbol fetch
    failures are recorded and the symbol's stored rows are kept as-is.
    """
    if session_get is None:
        import requests

        session_get = requests.get
    from quantedge.fundamentals.nse_filings import fetch_result_dates

    external = Path(data_dir) / "external"
    dates_path = external / "fundamentals_announcement_dates.parquet"
    existing = (
        pd.read_parquet(dates_path, engine="pyarrow")
        if dates_path.is_file()
        else pd.DataFrame(columns=_DATE_COLS)
    )
    rows: list[dict] = []
    failures: dict[str, str] = {}
    empty: list[str] = []
    for symbol in symbols:
        try:
            dates = fetch_result_dates(symbol, session_get=session_get)
        except Exception as exc:  # recorded per symbol, never silent
            failures[symbol] = f"{type(exc).__name__}: {exc}"
            log.warning("NSE result-date fetch failed for %s: %s", symbol, exc)
        else:
            if not dates:
                empty.append(symbol)
            for period_end, announced in sorted(dates.items()):
                rows.append(
                    {"symbol": symbol, "period_end": period_end, "announced_at": announced}
                )
        if delay_seconds:
            time.sleep(delay_seconds)
    fetched = pd.DataFrame(rows, columns=_DATE_COLS)
    merged = merge_announcement_dates(existing, fetched)
    external.mkdir(parents=True, exist_ok=True)
    merged.to_parquet(dates_path, engine="pyarrow", index=False)
    new_pairs = len(merged) - len(existing)
    return {
        "symbols_requested": len(symbols),
        "symbols_failed": failures,
        "symbols_with_no_rows": empty,
        "rows_before": int(len(existing)),
        "rows_after": int(len(merged)),
        "rows_added": int(new_pairs),
        "symbols_covered": int(merged["symbol"].nunique()) if len(merged) else 0,
        "max_announced_at": str(merged["announced_at"].max()) if len(merged) else None,
        "announcement_dates_path": str(dates_path),
        "note": "merge-refresh: existing rows are authoritative and never removed",
    }


def load_fundamentals(data_dir: Path | str) -> tuple[pd.DataFrame, pd.DataFrame]:
    external = Path(data_dir) / "external"
    q_path = external / "fundamentals_quarterly.parquet"
    a_path = external / "fundamentals_annual.parquet"
    q = (
        pd.read_parquet(q_path, engine="pyarrow")
        if q_path.is_file()
        else pd.DataFrame(
            columns=["symbol", "period_end", "sales", "operating_profit", "net_profit", "eps"]
        )
    )
    a = (
        pd.read_parquet(a_path, engine="pyarrow")
        if a_path.is_file()
        else pd.DataFrame(
            columns=["symbol", "period_end", "sales", "operating_profit", "net_profit", "eps"]
        )
    )
    return q, a


def build_fundamental_feature_files(
    data_dir: Path | str, symbols: list[str], frequency: str = "1d"
) -> list[dict]:
    base = Path(data_dir)
    quarterly, annual = load_fundamentals(base)
    dates_path = base / "external" / "fundamentals_announcement_dates.parquet"
    all_dates = (
        pd.read_parquet(dates_path, engine="pyarrow")
        if dates_path.is_file()
        else pd.DataFrame(columns=["symbol", "period_end", "announced_at"])
    )
    results = []
    for symbol in symbols:
        bars_path = (
            base / "processed" / "bars" / f"{symbol.replace('^', 'IDX_')}_{frequency}.parquet"
        )
        if not bars_path.is_file():
            results.append({"symbol": symbol, "status": "no_bars"})
            continue
        bars = pd.read_parquet(bars_path, engine="pyarrow")[["timestamp"]]
        q = quarterly[quarterly["symbol"] == symbol] if not quarterly.empty else quarterly
        a = annual[annual["symbol"] == symbol] if not annual.empty else annual
        ann_dates = None
        if not all_dates.empty:
            sub = all_dates[all_dates["symbol"] == symbol]
            ann_dates = {
                pd.Timestamp(r.period_end).date(): pd.Timestamp(r.announced_at)
                for r in sub.itertuples()
            } or None
        feats = build_fundamental_features(bars["timestamp"], q, a, announcement_dates=ann_dates)
        out = pd.DataFrame(
            {"timestamp": bars["timestamp"].reset_index(drop=True), "symbol": symbol}
        )
        for col in feats.columns:
            out[col] = feats[col].to_numpy()
        out_path = (
            base / "features" / f"{symbol.replace('^', 'IDX_')}_{frequency}_fundamentals_v1.parquet"
        )
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out.to_parquet(out_path, engine="pyarrow", index=False)
        core_col = "fund_net_margin_q"
        coverage = float(out[core_col].notna().mean()) if core_col in out and len(out) else 0.0
        results.append(
            {
                "symbol": symbol,
                "status": "ok",
                "rows": int(len(out)),
                "path": str(out_path),
                "net_margin_q_coverage": round(coverage, 4),
                "quarters": int(len(q)),
                "annual_periods": int(len(a)),
            }
        )
    return results
