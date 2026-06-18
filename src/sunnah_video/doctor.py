from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path


def _command_version(command: str, arguments: list[str]) -> tuple[bool, str]:
    location = shutil.which(command)
    if not location:
        return False, "not found"
    try:
        result = subprocess.run(
            [location, *arguments], capture_output=True, text=True, timeout=20, check=False
        )
        output = (result.stdout or result.stderr).splitlines()
        return result.returncode == 0, output[0] if output else location
    except (OSError, subprocess.TimeoutExpired) as error:
        return False, str(error)


def run_doctor(root: Path, require_gpu: bool = False) -> bool:
    checks = {
        "python": _command_version(sys.executable, ["--version"]),
        "git": _command_version("git", ["--version"]),
        "ffmpeg": _command_version("ffmpeg", ["-version"]),
        "ffprobe": _command_version("ffprobe", ["-version"]),
        "nvidia-smi": _command_version(
            "nvidia-smi", ["--query-gpu=name,memory.total", "--format=csv,noheader"]
        ),
    }

    okay = True
    for name, (passed, detail) in checks.items():
        required = name != "nvidia-smi" or require_gpu
        label = "PASS" if passed else ("FAIL" if required else "SKIP")
        print(f"{label:4} {name:12} {detail}")
        if required and not passed:
            okay = False

    runtime = root / ".runtime" / "LTX-Video" / "inference.py"
    runtime_ok = runtime.exists()
    print(f"{'PASS' if runtime_ok else 'FAIL':4} {'LTX runtime':12} {runtime}")
    okay = okay and runtime_ok

    patched_source = root / ".runtime" / "LTX-Video" / "ltx_video" / "inference.py"
    patch_ok = patched_source.exists() and "SUNNAH_VIDEO_L4_BF16_PATCH" in patched_source.read_text(
        encoding="utf-8"
    )
    print(
        f"{'PASS' if patch_ok else 'FAIL':4} {'L4 BF16 patch':12} "
        f"{'installed' if patch_ok else 'missing'}"
    )
    okay = okay and patch_ok

    model_paths = (
        root / ".runtime" / "LTX-Video" / "ltxv-2b-0.9.8-distilled.safetensors",
        root / ".runtime" / "LTX-Video" / "ltxv-spatial-upscaler-0.9.8.safetensors",
        root / ".runtime" / "LTX-Video" / "pixart-text-encoder" / "text_encoder" / "config.json",
        root / ".runtime" / "LTX-Video" / "pixart-text-encoder" / "tokenizer" / "spiece.model",
    )
    models_ok = all(path.exists() for path in model_paths)
    print(
        f"{'PASS' if models_ok else 'FAIL':4} {'Pinned models':12} "
        f"{'installed' if models_ok else 'missing'}"
    )
    okay = okay and models_ok

    try:
        import torch

        cuda = torch.cuda.is_available()
        detail = torch.cuda.get_device_name(0) if cuda else "CUDA unavailable"
        required = require_gpu
        print(f"{'PASS' if cuda else ('FAIL' if required else 'SKIP'):4} {'PyTorch CUDA':12} {detail}")
        if required and not cuda:
            okay = False
        if cuda:
            memory_gib = torch.cuda.get_device_properties(0).total_memory / 2**30
            memory_ok = memory_gib >= 22
            print(
                f"{'PASS' if memory_ok else 'FAIL':4} {'GPU VRAM':12} {memory_gib:.2f} GiB"
            )
            if require_gpu and not memory_ok:
                okay = False
    except ImportError:
        print(f"{'FAIL' if require_gpu else 'SKIP':4} {'PyTorch':12} not importable")
        if require_gpu:
            okay = False

    return okay
