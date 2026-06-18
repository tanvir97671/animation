from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any, Iterable


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_project(root: Path | None = None) -> dict[str, Any]:
    base = (root or project_root()).resolve()
    config = load_json(base / "config" / "project.json")
    config["_root"] = base
    return config


def run(command: Iterable[str | Path], cwd: Path | None = None) -> None:
    args = [str(value) for value in command]
    print("+", subprocess.list2cmdline(args), flush=True)
    subprocess.run(args, cwd=cwd, check=True)


def require_command(name: str) -> str:
    location = shutil.which(name)
    if not location:
        raise RuntimeError(f"Required command was not found in PATH: {name}")
    return location


def ffconcat_escape(path: Path) -> str:
    # FFmpeg concat files allow a quote to be represented as: '\''
    return path.resolve().as_posix().replace("'", "'\\''")

