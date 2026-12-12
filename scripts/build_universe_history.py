"""Build point-in-time NIFTY 50 membership from Wikipedia revision history.

    py -3.12 scripts/build_universe_history.py

Writes config/universe_history.csv + reports/data_quality/universe_history_report.json.
Quarterly snapshots 2016-09-30..2026-12-31 (revision at/before each date).
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import requests  # noqa: E402

from quantedge.core.exceptions import ProviderError  # noqa: E402
from quantedge.data.universe_history import (  # noqa: E402
    build_membership_intervals,
    fetch_snapshot,
    quarter_ends,
    write_membership_csv,
)


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    snapshots = []
    revision_ids: dict[date, int] = {}
    errors: list[dict] = []
    report_rows: list[dict] = []
    for snap_date in quarter_ends(date(2016, 9, 30), date(2026, 12, 31)):
        try:
            symbols, revid = fetch_snapshot(requests.get, snap_date)
            uniq = list(dict.fromkeys(symbols))
            if len(uniq) < 45:
                raise ProviderError(f"implausible constituent count {len(uniq)}")
            snapshots.append((snap_date, uniq))
            revision_ids[snap_date] = revid
            report_rows.append(
                {"snapshot_date": snap_date.isoformat(), "revision_id": revid, "count": len(uniq)}
            )
            print(snap_date, revid, len(uniq))
        except ProviderError as exc:
            errors.append({"snapshot_date": snap_date.isoformat(), "error": str(exc)})
            print(f"{snap_date} FAILED: {exc}")
    if len(errors) > 3:
        print(f"too many snapshot failures ({len(errors)}); aborting")
        return 2
    records = build_membership_intervals(snapshots, revision_ids=revision_ids)
    out_csv = write_membership_csv(records, root / "config" / "universe_history.csv")
    unique_symbols = sorted({r.symbol for r in records})
    report = {
        "snapshots": report_rows,
        "errors": errors,
        "records": len(records),
        "unique_symbols": unique_symbols,
        "unique_symbol_count": len(unique_symbols),
        "csv_path": str(out_csv),
        "method": (
            "Wikipedia NIFTY 50 revision at/before each quarter-end; "
            "intervals [from,to) at quarterly granularity"
        ),
    }
    report_path = root / "reports" / "data_quality" / "universe_history_report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                "records": len(records),
                "unique_symbols": len(unique_symbols),
                "csv": str(out_csv),
                "report": str(report_path),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
