"""Fundamentals parser + PIT feature tests (fixture HTML, no network)."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pandas as pd
import pytest

from quantedge.fundamentals.features import build_fundamental_features
from quantedge.fundamentals.screener import parse_screener_tables
from quantedge.strategies.positional import PositionalStrategy

_HTML = """
<div data-result-table><table>
<thead><tr><th></th>
<th data-date-key="2023-12-31">Dec 2023</th><th data-date-key="2024-03-31">Mar 2024</th>
<th data-date-key="2024-06-30">Jun 2024</th><th data-date-key="2024-09-30">Sep 2024</th>
<th data-date-key="2024-12-31">Dec 2024</th></tr></thead>
<tbody>
<tr><td>Sales&nbsp;+</td><td>100</td><td>120</td><td>110</td><td>115</td><td>132</td></tr>
<tr><td>Operating Profit</td><td>20</td><td>24</td><td>11</td><td>23</td><td>26.4</td></tr>
<tr><td>Net Profit&nbsp;+</td><td>10</td><td>12</td><td>5.5</td><td>11.5</td><td>13.2</td></tr>
<tr><td>EPS in Rs</td><td>5</td><td>6</td><td>2.75</td><td>5.75</td><td>6.6</td></tr>
</tbody></table></div>
<div data-result-table><table>
<thead><tr><th></th>
<th data-date-key="2023-03-31">Mar 2023</th>
<th data-date-key="2024-03-31">Mar 2024</th></tr></thead>
<tbody>
<tr><td>Sales&nbsp;+</td><td>400</td><td>480</td></tr>
<tr><td>Operating Profit</td><td>80</td><td>96</td></tr>
<tr><td>Net Profit&nbsp;+</td><td>40</td><td>48</td></tr>
<tr><td>EPS in Rs</td><td>20</td><td>24</td></tr>
</tbody></table></div>
"""


def test_parse_screener_tables():
    q, a = parse_screener_tables(_HTML, "TEST")
    assert len(q) == 5 and len(a) == 2
    assert q.iloc[0]["period_end"] == date(2023, 12, 31)
    assert q.iloc[0]["sales"] == 100
    assert a.iloc[1]["net_profit"] == 48


def _quarterly():
    return pd.DataFrame(
        [
            {
                "symbol": "TEST",
                "period_end": date(2023, 12, 31),
                "sales": 100.0,
                "operating_profit": 20.0,
                "net_profit": 10.0,
                "eps": 5.0,
            },
            {
                "symbol": "TEST",
                "period_end": date(2024, 3, 31),
                "sales": 120.0,
                "operating_profit": 24.0,
                "net_profit": 12.0,
                "eps": 6.0,
            },
            {
                "symbol": "TEST",
                "period_end": date(2024, 6, 30),
                "sales": 110.0,
                "operating_profit": 11.0,
                "net_profit": 5.5,
                "eps": 2.75,
            },
            {
                "symbol": "TEST",
                "period_end": date(2024, 9, 30),
                "sales": 115.0,
                "operating_profit": 23.0,
                "net_profit": 11.5,
                "eps": 5.75,
            },
            {
                "symbol": "TEST",
                "period_end": date(2024, 12, 31),
                "sales": 132.0,
                "operating_profit": 26.4,
                "net_profit": 13.2,
                "eps": 6.6,
            },
        ]
    )


def _annual():
    return pd.DataFrame(
        [
            {
                "symbol": "TEST",
                "period_end": date(2023, 3, 31),
                "sales": 400.0,
                "operating_profit": 80.0,
                "net_profit": 40.0,
                "eps": 20.0,
            },
            {
                "symbol": "TEST",
                "period_end": date(2024, 3, 31),
                "sales": 480.0,
                "operating_profit": 96.0,
                "net_profit": 48.0,
                "eps": 24.0,
            },
        ]
    )


def test_pit_announcement_lag():
    # Mar-2024 quarter announces 2024-05-30 (period_end + 60d): a bar on
    # 2024-05-01 must still see the Dec-2023 quarter; 2024-06-15 sees Mar.
    bars = pd.Series(pd.to_datetime(["2024-05-01", "2024-06-15", "2025-03-05"], utc=True))
    feats = build_fundamental_features(bars, _quarterly(), _annual())
    # May 1: latest announced quarterly = Dec 2023 (announced ~Mar 1 2024)
    assert feats["fund_op_margin_q"].iloc[0] == pytest.approx(0.20)
    assert pd.isna(feats["fund_sales_growth_yoy_q"].iloc[0])  # no YoY base yet
    # Jun 15: Mar 2024 quarter announced May 30 -> annual FY24 also announced
    assert feats["fund_op_margin_a"].iloc[1] == pytest.approx(0.20)
    assert feats["fund_sales_growth_yoy_a"].iloc[1] == pytest.approx(0.20)
    # Mar 5 2025: Dec 2024 quarter announced ~Mar 1 2025 -> YoY vs Dec 2023 = +32%
    assert feats["fund_sales_growth_yoy_q"].iloc[2] == pytest.approx(0.32)
    assert feats["fund_eps_growth_yoy_q"].iloc[2] == pytest.approx(0.32)


def test_positional_fundamental_filter():
    strat = PositionalStrategy({"enabled": True})
    base = {
        "timestamp": datetime(2026, 1, 5, tzinfo=UTC),
        "symbol": "TEST",
        "close": 110.0,
        "ema_100": 100.0,
        "momentum_60": 0.10,
        "atr_14": 2.0,
        "atr_pct_14": 0.018,
        "relative_strength_60": 0.03,
    }
    bad = pd.DataFrame([{**base, "fund_net_margin_q": -0.05, "fund_sales_growth_yoy_q": 0.1}])
    signals, rejected = strat.generate_signal(bad)
    assert signals == []
    assert any("fund_net_margin_nonpositive" in r.reason for r in rejected)

    good = pd.DataFrame([{**base, "fund_net_margin_q": 0.08, "fund_sales_growth_yoy_q": 0.1}])
    signals, _ = strat.generate_signal(good)
    assert len(signals) == 1
