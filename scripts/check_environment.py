"""Print the Phase 1 environment check (python/git/gpu/disk + config health).

Run (from repo root, Python 3.12, shared environment):
    py -3.12 scripts/check_environment.py

Exit 0 = Python 3.12 and config valid. Exit 2 = problem found (details printed).
This script installs nothing and creates no per-project .venv.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from quantedge.core.config import load_settings  # noqa: E402
from quantedge.core.exceptions import ConfigError  # noqa: E402
from quantedge.core.hardware import detect_environment  # noqa: E402


def main() -> int:
    env = detect_environment(probe_path=Path(__file__).resolve().parents[1])
    ok = True
    if not env["python_3_12_required"]:
        ok = False
        print(
            "WARNING: expected Python 3.12, got "
            f"{env['python_version']} ({env['python_executable']})"
        )
        print("Re-run with: py -3.12 scripts/check_environment.py")
    print(json.dumps(env, indent=2, default=str))

    try:
        settings = load_settings()
    except ConfigError as exc:
        print(f"CONFIG ERROR: {exc}", file=sys.stderr)
        return 2
    print(
        f"Config OK: environment={settings.app.environment} live_trading_enabled=False "
        f"initial_equity_inr={settings.risk.initial_equity_inr:g}"
    )
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
