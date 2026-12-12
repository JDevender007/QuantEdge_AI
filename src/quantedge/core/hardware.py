"""Hardware/environment detection (read-only, no installs, no side effects).

Used by `quantedge system health` and scripts/check_environment.py.
GPU detection uses nvidia-smi if present; absence is reported, not fatal.
ROCm/CUDA-PyTorch detection is intentionally deferred to the deep-learning
phase, where the actual PyTorch build must be checked.
"""

from __future__ import annotations

import platform
import shutil
import subprocess
import sys
from pathlib import Path


def _run(args: list[str], timeout: int = 10) -> str | None:
    try:
        proc = subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    out = (proc.stdout or "").strip()
    return out or None


def detect_gpu() -> dict[str, str] | None:
    """Return {name, driver_version, memory_total} or None if undetectable."""
    exe = shutil.which("nvidia-smi")
    if exe is None:
        return None
    out = _run(
        [
            exe,
            "--query-gpu=name,driver_version,memory.total",
            "--format=csv,noheader",
        ]
    )
    if not out:
        return None
    first = out.splitlines()[0]
    parts = [p.strip() for p in first.split(",")]
    if len(parts) != 3:
        return {"name": first}
    return {"name": parts[0], "driver_version": parts[1], "memory_total": parts[2]}


def detect_environment(probe_path: Path | None = None) -> dict[str, object]:
    """Snapshot of python/git/gpu/disk. Purely observational."""
    git_exe = shutil.which("git")
    git_version = _run([git_exe, "--version"]) if git_exe else None

    disk: dict[str, object] = {}
    target = probe_path or Path.cwd()
    try:
        usage = shutil.disk_usage(target if target.exists() else Path.cwd())
        disk = {
            "path": str(target),
            "total_gb": round(usage.total / 1e9, 2),
            "free_gb": round(usage.free / 1e9, 2),
        }
    except OSError as exc:
        disk = {"path": str(target), "error": str(exc)}

    return {
        "python_version": platform.python_version(),
        "python_executable": sys.executable,
        "python_3_12_required": sys.version_info[:2] == (3, 12),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "git_version": git_version,
        "gpu": detect_gpu(),
        "disk": disk,
    }
