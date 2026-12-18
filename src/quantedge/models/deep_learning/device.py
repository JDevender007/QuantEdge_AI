"""Hardware detection for deep learning (Phase 6).

Never assume CUDA: an AMD cloud GPU exposes ROCm through the same
``torch.cuda`` API, and a CPU-only torch build reports no CUDA at all.
Callers must check `cuda_available` and the actual device name/count.
"""

from __future__ import annotations

from quantedge.core.exceptions import ModelError


def detect_device(preference: str = "auto"):
    import torch

    if preference == "cpu":
        return torch.device("cpu")
    if preference == "cuda":
        if not torch.cuda.is_available():
            raise ModelError(
                "CUDA requested but torch.cuda.is_available() is False "
                "(CPU-only build or no compatible GPU/ROCm stack)"
            )
        return torch.device("cuda")
    if preference != "auto":
        raise ModelError(f"Unknown device preference {preference!r}; expected auto|cpu|cuda")
    return torch.device("cuda" if torch.cuda.is_available() else "cpu")


def device_info() -> dict:
    import torch

    info: dict = {
        "torch_version": torch.__version__,
        "cuda_available": bool(torch.cuda.is_available()),
        "cuda_version": torch.version.cuda,
        "device_count": int(torch.cuda.device_count()) if torch.cuda.is_available() else 0,
        "cudnn_version": int(torch.backends.cudnn.version()) if torch.cuda.is_available() else None,
    }
    if torch.cuda.is_available():
        props = torch.cuda.get_device_properties(0)
        info.update(
            {
                "device_name": props.name,
                "total_vram_gb": round(props.total_memory / 1e9, 3),
                "compute_capability": f"{props.major}.{props.minor}",
            }
        )
    return info
