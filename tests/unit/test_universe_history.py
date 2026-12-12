"""Point-in-time universe history tests (fixture HTML, no network)."""

from __future__ import annotations

from datetime import date

import pandas as pd

from quantedge.data.universe_history import (
    build_membership_intervals,
    filter_panel_point_in_time,
    is_member,
    load_membership_index,
    parse_constituents_html,
    quarter_ends,
    write_membership_csv,
)

_HTML = """
<html><body>
<h2 id="Constituents">Constituents</h2>
<table><tbody>
<tr><td><a href="/wiki/Reliance_Industries" title="Reliance Industries">Reliance Industries</a></td>
<td>RELIANCE</td></tr>
<tr><td><a href="/wiki/Mahindra" title="Mahindra &amp; Mahindra">Mahindra &amp; Mahindra</a></td>
<td>M&amp;M</td></tr>
<tr><td><a href="/wiki/HDFC" title="HDFC">HDFC</a></td><td>HDFC.NS</td></tr>
</tbody></table>
<h2 id="Nifty_Next_50">Nifty Next 50</h2>
<table><tbody>
<tr><td><a href="/wiki/NextCo" title="NextCo">NextCo</a></td><td>NEXTCO</td></tr>
</tbody></table>
</body></html>
"""


def test_parse_constituents_section_only():
    symbols = parse_constituents_html(_HTML)
    assert symbols == ["RELIANCE", "M&M", "HDFC"]  # NEXTCO excluded, .NS stripped, &amp; decoded


def test_intervals_enter_exit():
    snapshots = [
        (date(2020, 1, 1), ["AAA", "BBB"]),
        (date(2020, 4, 1), ["BBB", "CCC"]),
        (date(2020, 7, 1), ["BBB", "CCC", "AAA"]),
    ]
    records = build_membership_intervals(snapshots)
    by_symbol = {(r.symbol, r.effective_from): r.effective_to for r in records}
    assert by_symbol[("AAA", date(2020, 1, 1))] == date(2020, 4, 1)
    assert by_symbol[("BBB", date(2020, 1, 1))] is None
    assert by_symbol[("CCC", date(2020, 4, 1))] is None
    assert ("AAA", date(2020, 7, 1)) in by_symbol  # re-entry is a new interval


def test_membership_filter_boundaries():
    records = build_membership_intervals(
        [
            (date(2020, 1, 1), ["AAA"]),
            (date(2020, 4, 1), []),
        ]
    )
    index = {}
    for r in records:
        index.setdefault(r.symbol, []).append((r.effective_from, r.effective_to))
    assert is_member(index, "AAA", date(2020, 3, 31))
    assert not is_member(index, "AAA", date(2020, 4, 1))  # exclusive end
    assert not is_member(index, "ZZZ", date(2020, 2, 1))

    panel = pd.DataFrame(
        {
            "timestamp": pd.to_datetime(["2020-03-31", "2020-04-01", "2020-02-01"], utc=True),
            "symbol": ["AAA", "AAA", "BBB"],
            "value": [1, 2, 3],
        }
    )
    filtered = filter_panel_point_in_time(panel, index)
    assert filtered["value"].tolist() == [1]


def test_csv_roundtrip_and_quarter_ends(tmp_path):
    records = build_membership_intervals([(date(2020, 1, 1), ["M&M"])])
    path = write_membership_csv(records, tmp_path / "membership.csv")
    index = load_membership_index(path)
    assert is_member(index, "M&M", date(2026, 1, 1))
    quarters = quarter_ends(date(2020, 1, 15), date(2020, 12, 31))
    assert quarters == [date(2020, 3, 31), date(2020, 6, 30), date(2020, 9, 30), date(2020, 12, 31)]
