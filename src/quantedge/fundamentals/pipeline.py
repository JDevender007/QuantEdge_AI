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
    failures: dict[str, str] = {}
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
    return {
        "symbols_requested": len(symbols),
        "symbols_failed": failures,
        "quarterly_rows": int(len(q_df)),
        "annual_rows": int(len(a_df)),
        "quarterly_path": str(q_path),
        "annual_path": str(a_path),
        "note": "announcement lag +60d after period_end (conservative)",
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
        feats = build_fundamental_features(bars["timestamp"], q, a)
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
