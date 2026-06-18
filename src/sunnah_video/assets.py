from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

from .common import load_project


REFERENCE_NAMES = (
    "character_sheet.png",
    "expression_sheet.png",
    "kitchen_reference.png",
    "prop_sheet.png",
)


@dataclass(frozen=True)
class AssetIssue:
    severity: str
    path: Path
    message: str


def image_dimensions(path: Path) -> tuple[int, int]:
    with path.open("rb") as handle:
        header = handle.read(24)
        if header.startswith(b"\x89PNG\r\n\x1a\n"):
            return struct.unpack(">II", header[16:24])

        handle.seek(0)
        if handle.read(2) != b"\xff\xd8":
            raise ValueError("not a supported PNG or JPEG image")

        while True:
            marker_start = handle.read(1)
            if not marker_start:
                break
            if marker_start != b"\xff":
                continue
            marker = handle.read(1)
            while marker == b"\xff":
                marker = handle.read(1)
            if marker in {bytes([value]) for value in range(0xC0, 0xC4)} | {
                bytes([value]) for value in range(0xC5, 0xC8)
            } | {bytes([value]) for value in range(0xC9, 0xCC)} | {
                bytes([value]) for value in range(0xCD, 0xD0)
            }:
                length = struct.unpack(">H", handle.read(2))[0]
                payload = handle.read(length - 2)
                height, width = struct.unpack(">HH", payload[1:5])
                return width, height
            if marker in (b"\xd8", b"\xd9"):
                continue
            length_bytes = handle.read(2)
            if len(length_bytes) != 2:
                break
            length = struct.unpack(">H", length_bytes)[0]
            handle.seek(length - 2, 1)

    raise ValueError("could not read image dimensions")


def expected_scene_path(root: Path, scene: int) -> Path:
    return root / "gemini_images" / "scenes" / f"scene_{scene:02d}.png"


def validate_assets(root: Path | None = None) -> list[AssetIssue]:
    config = load_project(root)
    base: Path = config["_root"]
    issues: list[AssetIssue] = []

    for name in REFERENCE_NAMES:
        path = base / "gemini_images" / "references" / name
        if not path.exists():
            issues.append(AssetIssue("ERROR", path, "required reference image is missing"))

    expected_ratio = config["final_width"] / config["final_height"]
    min_width = config["gemini_min_width"]
    min_height = config["gemini_min_height"]

    for scene in range(1, config["scene_count"] + 1):
        path = expected_scene_path(base, scene)
        if not path.exists():
            issues.append(AssetIssue("ERROR", path, "required story image is missing"))
            continue
        try:
            width, height = image_dimensions(path)
        except (OSError, ValueError, struct.error) as error:
            issues.append(AssetIssue("ERROR", path, str(error)))
            continue
        if width < min_width or height < min_height:
            issues.append(
                AssetIssue(
                    "ERROR",
                    path,
                    f"image is {width}x{height}; minimum is {min_width}x{min_height}",
                )
            )
        ratio_error = abs((width / height) - expected_ratio) / expected_ratio
        if ratio_error > 0.01:
            issues.append(
                AssetIssue("ERROR", path, f"image is not 16:9 ({width}x{height})")
            )

    return issues

