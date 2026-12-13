"""Point-in-time fundamental features (improvement cycle 3).

Announcement-date convention (anti-leakage): when an actual exchange
filing timestamp is available (NSE financial-result announcements,
cycle 6), a period's results become usable at that timestamp. Periods
without a parsed filing timestamp fall back to the conservative
**period_end + 60 days** convention for both quarterly and annual
filings. Actual filings are usually earlier (quarterly results
typically within ~45 days). The fallback is an approximation recorded
here, not a claim about any company's actual filing date. Late filings
beyond 60 days would still leak under the fallback - annual results
are due within 60 days of year-end under LODR timelines, quarterly
within 45, so 60 is the regulatory outer bound for on-time filings.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from quantedge.features.feature_pipeline import FeatureSpec

ANNOUNCEMENT_LAG_DAYS = 60

FUNDAMENTAL_FEATURE_COLUMNS = [
    "fund_sales_growth_yoy_a",
    "fund_profit_growth_yoy_a",
    "fund_op_margin_a",
    "fund_net_margin_a",
    "fund_sales_growth_yoy_q",
    "fund_profit_growth_yoy_q",
    "fund_op_margin_q",
    "fund_net_margin_q",
    "fund_eps_growth_yoy_q",
    "fund_annual_age_days",
    "fund_quarter_age_days",
]


def _spec(name: str, formula: str, lookback: str) -> FeatureSpec:
    return FeatureSpec(
        name=name,
        category="fundamental",
        formula=formula,
        inputs={"fields": ["sales", "operating_profit", "net_profit", "eps"]},
        lookback=lookback,
        availability="actual NSE filing date when available, else period_end + 60 days",
        missing_handling="NaN until first announced period with YoY base",
        expected_range="",
        strategy_compatibility="positional,swing",
    )


FUNDAMENTAL_SPECS: list[FeatureSpec] = [
    _spec(
        "fund_sales_growth_yoy_a",
        "annual sales / sales_t-1y - 1 (announced; NSE date or +60d fallback)",
        "2 annual periods",
    ),
    _spec(
        "fund_profit_growth_yoy_a",
        "annual net_profit / t-1y - 1 (announced; NSE date or +60d fallback)",
        "2 annual periods",
    ),
    _spec(
        "fund_op_margin_a",
        "annual operating_profit/sales (announced; NSE date or +60d fallback)",
        "1 annual period",
    ),
    _spec(
        "fund_net_margin_a",
        "annual net_profit/sales (announced; NSE date or +60d fallback)",
        "1 annual period",
    ),
    _spec(
        "fund_sales_growth_yoy_q",
        "quarterly sales / same quarter t-1y - 1 (announced; NSE date or +60d fallback)",
        "5 quarters",
    ),
    _spec(
        "fund_profit_growth_yoy_q",
        "quarterly net_profit / t-1y - 1 (announced; NSE date or +60d fallback)",
        "5 quarters",
    ),
    _spec(
        "fund_op_margin_q",
        "quarterly operating_profit/sales (announced; NSE date or +60d fallback)",
        "1 quarter",
    ),
    _spec(
        "fund_net_margin_q",
        "quarterly net_profit/sales (announced; NSE date or +60d fallback)",
        "1 quarter",
    ),
    _spec(
        "fund_eps_growth_yoy_q",
        "quarterly eps / t-1y - 1 (announced; NSE date or +60d fallback)",
        "5 quarters",
    ),
    _spec(
        "fund_annual_age_days", "bar_date - latest announced annual period_end", "1 annual period"
    ),
    _spec("fund_quarter_age_days", "bar_date - latest announced quarterly period_end", "1 quarter"),
]


def _period_features(
    periods: pd.DataFrame, steps_per_year: int, suffix: str, announcement_dates: dict | None = None
) -> pd.DataFrame:
    """Compute per-period growth/margin columns; returns frame with
    announced_date (actual NSE filing date when provided, else the
    conservative period_end + ANNOUNCEMENT_LAG_DAYS fallback)."""
    df = periods.sort_values("period_end").reset_index(drop=True).copy()
    out = pd.DataFrame({"period_end": df["period_end"]})
    out[f"fund_sales_growth_yoy_{suffix}"] = _growth(df["sales"], steps_per_year)
    out[f"fund_profit_growth_yoy_{suffix}"] = _growth(df["net_profit"], steps_per_year)
    out[f"fund_op_margin_{suffix}"] = _margin(df["operating_profit"], df["sales"])
    out[f"fund_net_margin_{suffix}"] = _margin(df["net_profit"], df["sales"])
    if suffix == "q":
        out["fund_eps_growth_yoy_q"] = _growth(df["eps"], steps_per_year)
    period_start = pd.to_datetime(df["period_end"], utc=True)
    fallback = period_start + pd.Timedelta(days=ANNOUNCEMENT_LAG_DAYS)
    if announcement_dates:
        # Normalize keys to plain dates: parquet round-trips may yield
        # Timestamps while callers may pass date objects (or vice versa).
        normalized: dict = {}
        for key, value in announcement_dates.items():
            try:
                normalized[pd.Timestamp(key).date()] = value
            except (TypeError, ValueError):
                continue

        def _lookup(period_end):
            try:
                return normalized.get(pd.Timestamp(period_end).date())
            except (TypeError, ValueError):
                return None

        actual = pd.to_datetime(df["period_end"].map(_lookup), utc=True)
        # An announcement cannot precede its period end; such matches are
        # parse artifacts (e.g. comparative-period mentions) -> fallback.
        actual = actual.where(actual >= period_start)
        out["announced_date"] = actual.fillna(fallback)
    else:
        out["announced_date"] = fallback
    return out


def _growth(series: pd.Series, steps: int) -> pd.Series:
    prior = series.shift(steps)
    result = series / prior - 1.0
    return result.where(prior > 0)


def _margin(numerator: pd.Series, sales: pd.Series) -> pd.Series:
    return (numerator / sales).where(sales > 0)


def build_fundamental_features(
    bar_timestamps: pd.Series,
    quarterly: pd.DataFrame,
    annual: pd.DataFrame,
    announcement_dates: dict | None = None,
) -> pd.DataFrame:
    """Per-bar PIT fundamental features. bars: timestamps only needed.
    Returns DataFrame aligned 1:1 with bar_timestamps order given."""
    bars = pd.DataFrame(
        {"timestamp": pd.to_datetime(bar_timestamps, utc=True).reset_index(drop=True)}
    )
    result = bars.copy()
    series_specs = []
    if annual is not None and not annual.empty:
        series_specs.append(
            ("a", _period_features(annual, 1, "a", announcement_dates), "fund_annual_age_days")
        )
    if quarterly is not None and not quarterly.empty:
        series_specs.append(
            ("q", _period_features(quarterly, 4, "q", announcement_dates), "fund_quarter_age_days")
        )

    bar_dates = pd.to_datetime(bars["timestamp"], utc=True)
    for _suffix, feats, age_col in series_specs:
        announced = feats["announced_date"].to_numpy(dtype="datetime64[ns]")
        idx = (
            np.searchsorted(announced, bar_dates.to_numpy(dtype="datetime64[ns]"), side="right") - 1
        )
        cols = [c for c in feats.columns if c.startswith("fund_")]
        for col in cols:
            values = feats[col].to_numpy(dtype=float)
            result[col] = np.where(idx >= 0, values[np.maximum(idx, 0)], np.nan)
        period_ends = pd.to_datetime(feats["period_end"], utc=True).to_numpy(dtype="datetime64[ns]")
        ages = (
            bar_dates.to_numpy(dtype="datetime64[ns]") - period_ends[np.maximum(idx, 0)]
        ) / np.timedelta64(1, "D")
        result[age_col] = np.where(idx >= 0, ages, np.nan)

    for col in FUNDAMENTAL_FEATURE_COLUMNS:
        if col not in result.columns:
            result[col] = np.nan
    return result[FUNDAMENTAL_FEATURE_COLUMNS]
