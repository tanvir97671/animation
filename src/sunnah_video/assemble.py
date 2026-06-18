from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from .assets import expected_scene_path
from .common import ffconcat_escape, load_project, require_command, run


def _media_duration(path: Path) -> float:
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(json.loads(result.stdout)["format"]["duration"])


def _find_audio(root: Path, stem: str) -> Path | None:
    for suffix in (".m4a", ".wav", ".mp3"):
        candidate = root / "audio" / f"{stem}{suffix}"
        if candidate.exists():
            return candidate
    return None


def _make_segment(root: Path, config: dict, scene: int) -> Path:
    duration = config["scene_duration_seconds"]
    fps = config["final_fps"]
    width = config["final_width"]
    height = config["final_height"]
    motion = root / "motion" / f"motion_{scene:02d}.mp4"
    image = expected_scene_path(root, scene)
    output = root / "segments" / f"scene_{scene:02d}.mp4"

    encode = [
        "-r",
        str(fps),
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-an",
        "-movflags",
        "+faststart",
        "-y",
        str(output),
    ]

    if motion.exists():
        source_duration = _media_duration(motion)
        if source_duration <= 0:
            raise ValueError(f"Invalid motion duration: {motion}")
        video_filter = (
            f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},fps={fps},"
            f"tpad=stop_mode=clone:stop_duration={duration},"
            f"trim=duration={duration},setpts=PTS-STARTPTS"
        )
        run(["ffmpeg", "-i", motion, "-vf", video_filter, "-t", str(duration), *encode])
    else:
        if not image.exists():
            raise FileNotFoundError(f"Missing scene input: {image}")
        frames = duration * fps
        zoom = (
            "min(zoom+0.00012,1.04)"
            if scene % 2
            else "if(eq(on,0),1.04,max(1.0,zoom-0.00012))"
        )
        oversized_width = width + 280
        oversized_height = height + 158
        video_filter = (
            f"scale={oversized_width}:{oversized_height}:force_original_aspect_ratio=increase,"
            f"crop={oversized_width}:{oversized_height},"
            f"zoompan=z='{zoom}':x='iw/2-(iw/zoom/2)':"
            f"y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps={fps},"
            "format=yuv420p"
        )
        run(
            [
                "ffmpeg",
                "-loop",
                "1",
                "-i",
                image,
                "-vf",
                video_filter,
                "-t",
                str(duration),
                *encode,
            ]
        )
    return output


def assemble(root: Path) -> Path:
    require_command("ffmpeg")
    require_command("ffprobe")
    config = load_project(root)
    segments_dir = root / "segments"
    segments_dir.mkdir(parents=True, exist_ok=True)

    segments = [
        _make_segment(root, config, scene)
        for scene in range(1, config["scene_count"] + 1)
    ]
    concat_path = root / "output" / "concat_list.txt"
    concat_path.parent.mkdir(parents=True, exist_ok=True)
    concat_path.write_text(
        "\n".join(f"file '{ffconcat_escape(path)}'" for path in segments) + "\n",
        encoding="utf-8",
    )

    silent = root / "output" / "silent_video.mp4"
    run(
        [
            "ffmpeg",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            concat_path,
            "-c",
            "copy",
            "-movflags",
            "+faststart",
            "-y",
            silent,
        ]
    )

    narration = _find_audio(root, "dialogue_mix") or _find_audio(root, "narration")
    ambience = _find_audio(root, "ambience")
    final = root / "output" / "final_sunnah_water_1080p.mp4"
    total_duration = config["scene_count"] * config["scene_duration_seconds"]

    if narration and ambience:
        run(
            [
                "ffmpeg",
                "-i",
                silent,
                "-i",
                narration,
                "-stream_loop",
                "-1",
                "-i",
                ambience,
                "-filter_complex",
                "[1:a]loudnorm=I=-16:TP=-1.5:LRA=11[voice];"
                "[2:a]volume=0.10[bed];[voice][bed]amix=inputs=2:duration=first[a]",
                "-map",
                "0:v:0",
                "-map",
                "[a]",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-t",
                str(total_duration),
                "-movflags",
                "+faststart",
                "-y",
                final,
            ]
        )
    elif narration:
        run(
            [
                "ffmpeg",
                "-i",
                silent,
                "-i",
                narration,
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-af",
                "loudnorm=I=-16:TP=-1.5:LRA=11",
                "-t",
                str(total_duration),
                "-movflags",
                "+faststart",
                "-y",
                final,
            ]
        )
    else:
        shutil.copy2(silent, final)
        print("WARNING: no narration file was found; final output is silent.")

    actual_duration = _media_duration(final)
    if abs(actual_duration - total_duration) > 0.2:
        raise RuntimeError(
            f"Final duration is {actual_duration:.3f}s, expected {total_duration}s"
        )
    print(f"Final video: {final}")
    return final
