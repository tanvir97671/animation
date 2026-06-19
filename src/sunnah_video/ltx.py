from __future__ import annotations

import json
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .assets import expected_scene_path, image_dimensions
from .common import load_json, load_project, require_command, run


def load_prompts(root: Path) -> dict[str, Any]:
    return load_json(root / "prompts" / "motion_prompts.json")


def build_ltx_command(
    root: Path, scene: int, profile_name: str, output_dir: Path
) -> list[str]:
    config = load_project(root)
    ltx = config["ltx"]
    profile = ltx["profiles"].get(profile_name)
    if profile is None:
        raise ValueError(f"Unknown LTX profile: {profile_name}")

    prompts = load_prompts(root)
    scene_key = f"{scene:02d}"
    try:
        prompt_data = prompts["scenes"][scene_key]
    except KeyError as error:
        raise ValueError(f"Scene {scene_key} has no approved motion prompt") from error

    runtime = root / ltx["runtime_dir"]
    inference = runtime / "inference.py"
    pipeline_config = root / ltx["pipeline_config"]
    image = expected_scene_path(root, scene)

    command = [
        sys.executable,
        str(inference),
        "--prompt",
        prompt_data["prompt"],
        "--negative_prompt",
        prompts[ltx["negative_prompt_key"]],
        "--conditioning_media_paths",
        str(image),
        "--conditioning_start_frames",
        "0",
        "--conditioning_strengths",
        "1.0",
        "--image_cond_noise_scale",
        "0.03",
        "--height",
        str(profile["height"]),
        "--width",
        str(profile["width"]),
        "--num_frames",
        str(profile["num_frames"]),
        "--frame_rate",
        str(profile["frame_rate"]),
        "--seed",
        str(prompt_data["seed"]),
        "--pipeline_config",
        str(pipeline_config),
        "--output_path",
        str(output_dir),
    ]
    offload_to_cpu = profile.get("offload_to_cpu")
    if offload_to_cpu is not None:
        command.extend(["--offload_to_cpu", "True" if offload_to_cpu else "False"])
    return command


def generate_scene(
    root: Path,
    scene: int,
    profile_name: str,
    dry_run: bool = False,
    force: bool = False,
) -> Path | None:
    config = load_project(root)
    if scene not in config["animated_scenes"] and not force:
        raise ValueError(
            f"Scene {scene:02d} is blocked by the credit/continuity guard. "
            "Use deterministic motion or pass --force."
        )

    image = expected_scene_path(root, scene)
    if not dry_run:
        if not image.exists():
            raise FileNotFoundError(f"Missing Gemini image: {image}")
        width, height = image_dimensions(image)
        if abs((width / height) - (16 / 9)) / (16 / 9) > 0.01:
            raise ValueError(f"Input must be 16:9, found {width}x{height}: {image}")
        require_command("ffmpeg")

    output_dir = root / "output" / "ltx_raw" / profile_name / f"scene_{scene:02d}"
    output_dir.mkdir(parents=True, exist_ok=True)
    before = set(output_dir.glob("*.mp4"))
    command = build_ltx_command(root, scene, profile_name, output_dir)

    if dry_run:
        print("DRY RUN - no GPU work will start")
        print(" ".join(json.dumps(value) for value in command))
        return None

    started = time.monotonic()
    run(command, cwd=root / config["ltx"]["runtime_dir"])
    elapsed_seconds = time.monotonic() - started
    created = sorted(set(output_dir.glob("*.mp4")) - before, key=lambda path: path.stat().st_mtime)
    if not created:
        created = sorted(output_dir.glob("*.mp4"), key=lambda path: path.stat().st_mtime)
    if not created:
        raise RuntimeError(f"LTX completed without creating an MP4 in {output_dir}")

    raw_video = created[-1]
    prompt_data = load_prompts(root)["scenes"][f"{scene:02d}"]
    profile = config["ltx"]["profiles"][profile_name]
    log_record = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "scene": scene,
        "profile": profile_name,
        "profile_details": profile,
        "seed": prompt_data["seed"],
        "elapsed_seconds": round(elapsed_seconds, 3),
        "input": str(image.relative_to(root)),
        "raw_output": str(raw_video.relative_to(root)),
        "approved": False,
    }
    log_path = root / "output" / "generation_log.jsonl"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(log_record) + "\n")
    print(f"Generated for review: {raw_video}")
    if profile_name == "final":
        print(f"After visual review, approve with: sunnah-video approve --scene {scene}")
    return raw_video


def approve_scene(root: Path, scene: int, source: Path | None = None) -> Path:
    config = load_project(root)
    if scene not in config["animated_scenes"]:
        raise ValueError(f"Scene {scene:02d} is not in the approved LTX scene allowlist.")

    if source is None:
        review_dir = root / "output" / "ltx_raw" / "final" / f"scene_{scene:02d}"
        candidates = sorted(review_dir.glob("*.mp4"), key=lambda path: path.stat().st_mtime)
        if not candidates:
            raise FileNotFoundError(f"No final review MP4 exists in {review_dir}")
        source = candidates[-1]
    else:
        source = source.expanduser().resolve()
        if not source.exists() or source.suffix.lower() != ".mp4":
            raise FileNotFoundError(f"Review MP4 does not exist: {source}")

    destination = root / "motion" / f"motion_{scene:02d}.mp4"
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)

    log_record = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "scene": scene,
        "action": "approved",
        "review_output": str(source.relative_to(root)) if source.is_relative_to(root) else str(source),
        "approved_output": str(destination.relative_to(root)),
    }
    log_path = root / "output" / "generation_log.jsonl"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(log_record) + "\n")
    print(f"Approved motion: {destination}")
    return destination


def print_motion_status(root: Path) -> None:
    config = load_project(root)
    log_path = root / "output" / "generation_log.jsonl"
    records = []
    if log_path.exists():
        for line in log_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    print(f"WARNING: ignored malformed log line: {line[:80]}")

    elapsed = sum(
        float(record.get("elapsed_seconds", 0))
        for record in records
        if record.get("profile") in {"smoke", "final"}
    )
    final_runs = sum(record.get("profile") == "final" for record in records)
    smoke_runs = sum(record.get("profile") == "smoke" for record in records)

    print("MOTION STATUS (priority order)")
    for scene in config["animated_scenes"]:
        review_dir = root / "output" / "ltx_raw" / "final" / f"scene_{scene:02d}"
        reviews = list(review_dir.glob("*.mp4")) if review_dir.exists() else []
        approved = root / "motion" / f"motion_{scene:02d}.mp4"
        print(
            f"  scene_{scene:02d}: review={'yes' if reviews else 'no ':3} "
            f"approved={'yes' if approved.exists() else 'no'}"
        )
    print(f"Logged runs: smoke={smoke_runs}, final={final_runs}")
    print(f"Total logged generation time: {elapsed:.1f} seconds")
    print("Lightning credit usage is not available to this program; check the dashboard.")
