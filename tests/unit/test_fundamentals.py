"""Fundamentals parser + PIT feature tests (fixture HTML, no network)."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pandas as pd
import pytest

from quantedge.fundamentals.features import build_fundamental_features
from quantedge.fundamentals.nse_filings import parse_result_announcements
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


def test_parse_result_announcements_exact_dates():
    payload = [
        {
            "desc": "Financial Result Updates",
            "attchmntText": (
                "Reliance Industries Limited has submitted to the Exchange, "
                "the financial results for the period ended December 31, 2024."
            ),
            "sort_date": "2025-01-16 19:25:42",
        },
        {
            "desc": "Financial Result Updates",
            "attchmntText": ("financial results for the period ended December 31, 2024"),
            "sort_date": "2025-01-17 10:00:00",
        },
        {
            "desc": "Board Meeting Intimation",
            "attchmntText": "period ended September 30, 2024",
            "sort_date": "2024-10-01 09:00:00",
        },
        {
            "desc": "Financial Result Updates",
            "attchmntText": "financial results for period ended 30 June 2024",
            "an_dt": "19-Jul-2024 19:16:04",
        },
        {
            "desc": "Outcome of Board Meeting",
            "attchmntText": (
                "Please find attached unaudited financial results for the "
                "quarter ended September 30, 2025."
            ),
            "sort_date": "2025-10-17 18:30:00",
        },
        {
            "desc": "Intimation of Board Meeting",
            "attchmntText": (
                "A meeting of the Board of Directors is scheduled to be held "
                "on October 17, 2025, inter alia, to consider and approve the "
                "unaudited financial results for the quarter ended September 30, 2025."
            ),
            "sort_date": "2025-10-10 09:00:00",
        },
    ]
    found = parse_result_announcements(payload)
    assert found[date(2024, 12, 31)] == datetime(2025, 1, 16, 13, 55, 42, tzinfo=UTC)
    assert found[date(2024, 6, 30)] == datetime(2024, 7, 19, 13, 46, 4, tzinfo=UTC)
    assert found[date(2025, 9, 30)] == datetime(2025, 10, 17, 13, 0, 0, tzinfo=UTC)
    assert date(2024, 9, 30) not in found


def test_parse_result_announcements_ordinal_and_terse_wording():
    payload = [
        {
            "desc": "Outcome of Board Meeting",
            "attchmntText": (
                "Unaudited Financial Results (Standalone & Consolidated) for the "
                "quarter and half year ended 30th September 2026"
            ),
            "sort_date": "2026-11-13 14:20:50",
        },
        {
            "desc": "Outcome of Board Meeting",
            "attchmntText": (
                "Results for the quarter and nine months ended 31st December, 2025 is enclosed"
            ),
            "sort_date": "2026-02-12 10:39:59",
        },
        {
            "desc": "Analysts/Institutional Investor Meet/Con. Call Updates",
            "attchmntText": (
                "Intimation of Earnings Conference Call for the quarter and "
                "financial year ended 31st March, 2026"
            ),
            "sort_date": "2026-04-22 21:31:58",
        },
        {
            "desc": "Outcome of Board Meeting",
            "attchmntText": (
                "has submitted to the Exchange, the financial results for the "
                "period ended March 31, 2026."
            ),
            "sort_date": "2026-04-30 10:28:34",
        },
        {
            "desc": "Outcome of Board Meeting",
            "attchmntText": "financial results for the quarter ended December 31, 2024",
            "sort_date": "2024-02-08 19:07:56",
        },
        {
            "desc": "Outcome of Board Meeting",
            "attchmntText": "financial results for the quarter ended December 31, 2024",
            "sort_date": "2025-01-20 18:00:00",
        },
    ]
    found = parse_result_announcements(payload)
    assert found[date(2026, 9, 30)] == datetime(2026, 11, 13, 8, 50, 50, tzinfo=UTC)
    assert found[date(2025, 12, 31)] == datetime(2026, 2, 12, 5, 9, 59, tzinfo=UTC)
    # Earnings-call intimation (Apr 22) must not win over the Apr 30 submission.
    assert found[date(2026, 3, 31)] == datetime(2026, 4, 30, 4, 58, 34, tzinfo=UTC)
    # Pre-period-end mention (Feb 2024) must not shadow the genuine Jan-2025 filing.
    assert found[date(2024, 12, 31)] == datetime(2025, 1, 20, 12, 30, 0, tzinfo=UTC)


def test_actual_announcement_date_overrides_sixty_day_lag():
    quarterly = pd.DataFrame(
        [
            {
                "symbol": "TEST",
                "period_end": pd.Timestamp("2023-12-31"),
                "sales": 100.0,
                "operating_profit": 20.0,
                "net_profit": 10.0,
                "eps": 5.0,
            },
            {
                "symbol": "TEST",
                "period_end": pd.Timestamp("2024-03-31"),
                "sales": 100.0,
                "operating_profit": 30.0,
                "net_profit": 15.0,
                "eps": 7.5,
            },
        ]
    )
    annual = pd.DataFrame(
        columns=["symbol", "period_end", "sales", "operating_profit", "net_profit", "eps"]
    )
    bars = pd.Series(pd.to_datetime(["2024-05-01", "2024-05-15"], utc=True))
    announcement_dates = {date(2024, 3, 31): datetime(2024, 5, 10, tzinfo=UTC)}
    feats = build_fundamental_features(
        bars, quarterly, annual, announcement_dates=announcement_dates
    )
    # Before the actual filing: Dec quarter (op margin 0.20).
    assert feats["fund_op_margin_q"].iloc[0] == pytest.approx(0.20)
    # After the actual filing (but before period_end + 60d = May 30): Mar quarter.
    assert feats["fund_op_margin_q"].iloc[1] == pytest.approx(0.30)


def test_announcement_before_period_end_falls_back():
    # A parsed "announcement" dated before period_end is impossible
    # (comparative-period mention) and must not leak: +60d fallback applies.
    quarterly = _quarterly().iloc[:2].copy()
    annual = pd.DataFrame(
        columns=["symbol", "period_end", "sales", "operating_profit", "net_profit", "eps"]
    )
    bars = pd.Series(pd.to_datetime(["2024-05-15"], utc=True))
    bad_dates = {date(2024, 3, 31): datetime(2024, 3, 1, tzinfo=UTC)}
    feats = build_fundamental_features(bars, quarterly, annual, announcement_dates=bad_dates)
    # Mar-2024 quarter only usable from May 30 (+60d): bar still sees Dec (0.20).
    assert feats["fund_op_margin_q"].iloc[0] == pytest.approx(0.20)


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


# ---------------- announcement-date merge refresh (cycle 34) ----------------


def _ann(symbol, period_end, announced):
    return {"symbol": symbol, "period_end": period_end, "announced_at": announced}


def test_merge_announcement_dates_adds_new_but_never_rewrites():
    from quantedge.fundamentals.pipeline import merge_announcement_dates

    existing = pd.DataFrame(
        [
            _ann("AAA", date(2024, 3, 31), datetime(2024, 5, 1, 6, 0, tzinfo=UTC)),
            _ann("BBB", date(2024, 3, 31), datetime(2024, 5, 2, 6, 0, tzinfo=UTC)),
        ]
    )
    fetched = pd.DataFrame(
        [
            # conflict: re-fetch disagrees with the stored timestamp
            _ann("AAA", date(2024, 3, 31), datetime(2024, 5, 1, 9, 0, tzinfo=UTC)),
            # genuinely new pair
            _ann("AAA", date(2024, 6, 30), datetime(2024, 8, 1, 6, 0, tzinfo=UTC)),
        ]
    )
    merged = merge_announcement_dates(existing, fetched)
    assert len(merged) == 3  # 2 stored + 1 new; conflict not duplicated
    row = merged[(merged["symbol"] == "AAA") & (merged["period_end"] == "2024-03-31")]
    assert len(row) == 1
    # stored value is authoritative: the re-fetch cannot rewrite history
    assert row.iloc[0]["announced_at"] == pd.Timestamp("2024-05-01 06:00", tz="UTC")


def test_merge_announcement_dates_empty_fetch_keeps_history():
    from quantedge.fundamentals.pipeline import merge_announcement_dates

    existing = pd.DataFrame(
        [_ann("AAA", date(2024, 3, 31), datetime(2024, 5, 1, 6, 0, tzinfo=UTC))]
    )
    empty = pd.DataFrame(columns=["symbol", "period_end", "announced_at"])
    merged = merge_announcement_dates(existing, empty)
    assert len(merged) == 1
    assert merged.iloc[0]["symbol"] == "AAA"
    # both-empty also safe
    assert merge_announcement_dates(empty, empty).empty


def test_refresh_announcement_dates_failure_retains_rows(tmp_path, monkeypatch):
    import quantedge.fundamentals.nse_filings as nf
    from quantedge.fundamentals.pipeline import refresh_announcement_dates

    external = tmp_path / "external"
    external.mkdir()
    existing = pd.DataFrame(
        [_ann("AAA", date(2024, 3, 31), datetime(2024, 5, 1, 6, 0, tzinfo=UTC))]
    )
    existing.to_parquet(external / "fundamentals_announcement_dates.parquet", index=False)

    def fake(symbol, session_get=None, timeout=30):
        if symbol == "AAA":
            raise RuntimeError("NSE down")
        return {date(2024, 6, 30): datetime(2024, 8, 1, 6, 0, tzinfo=UTC)}

    monkeypatch.setattr(nf, "fetch_result_dates", fake)
    report = refresh_announcement_dates(["AAA", "BBB"], tmp_path, delay_seconds=0)

    assert "AAA" in report["symbols_failed"]  # failure is loud, not silent
    out = pd.read_parquet(external / "fundamentals_announcement_dates.parquet")
    assert set(out["symbol"]) == {"AAA", "BBB"}  # failed AAA retained + BBB added
    assert report["rows_before"] == 1 and report["rows_added"] == 1
    assert report["rows_after"] == 2
