from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from .common import load_json, load_project, require_command, run


AUDIO_SUFFIXES = (".wav", ".m4a", ".mp3")


def load_dialogue(root: Path) -> dict[str, Any]:
    return load_json(root / "config" / "dialogue.json")


def cue_stem(cue: dict[str, Any]) -> str:
    return f"{cue['id']}_{cue['speaker']}"


def cue_audio_path(root: Path, cue: dict[str, Any]) -> Path | None:
    base = root / "audio" / "dialogue" / cue_stem(cue)
    for suffix in AUDIO_SUFFIXES:
        candidate = base.with_suffix(suffix)
        if candidate.exists():
            return candidate
    return None


def validate_dialogue(root: Path) -> list[str]:
    project = load_project(root)
    dialogue = load_dialogue(root)
    speakers = dialogue.get("speakers", {})
    cues = dialogue.get("cues", [])
    total_duration = project["scene_count"] * project["scene_duration_seconds"]
    scene_duration = project["scene_duration_seconds"]
    errors: list[str] = []

    if not speakers:
        errors.append("no speakers are configured")
    voices = [profile.get("kokoro_voice") for profile in speakers.values()]
    if None in voices or len(set(voices)) != len(voices):
        errors.append("every speaker must have a different Kokoro voice")

    seen_ids: set[str] = set()
    previous_end = 0.0
    for cue in cues:
        cue_id = str(cue.get("id", ""))
        start = float(cue.get("start", -1))
        end = float(cue.get("end", -1))
        scene = int(cue.get("scene", 0))
        speaker = cue.get("speaker")
        text = str(cue.get("text", "")).strip()

        if not cue_id or cue_id in seen_ids:
            errors.append(f"duplicate or empty cue id: {cue_id!r}")
        seen_ids.add(cue_id)
        if speaker not in speakers:
            errors.append(f"cue {cue_id} uses unknown speaker {speaker!r}")
        if not text:
            errors.append(f"cue {cue_id} has no text")
        if start < 0 or end <= start or end > total_duration:
            errors.append(f"cue {cue_id} has invalid range {start:.3f}-{end:.3f}")
        if start < previous_end:
            errors.append(f"cue {cue_id} overlaps the previous cue")
        expected_scene = int(start // scene_duration) + 1
        scene_end = scene * scene_duration
        if scene != expected_scene or end > scene_end:
            errors.append(f"cue {cue_id} does not fit entirely inside scene {scene:02d}")
        words_per_second = len(text.split()) / max(end - start, 0.001)
        if words_per_second > 3.1:
            errors.append(f"cue {cue_id} is too dense for its time window")
        previous_end = end

    if not cues:
        errors.append("no dialogue cues are configured")
    return errors


def print_voice_plan(root: Path) -> None:
    dialogue = load_dialogue(root)
    print("VOICE CAST")
    for key, profile in dialogue["speakers"].items():
        print(
            f"  {key:9} {profile['label']:10} voice={profile['kokoro_voice']} "
            f"speed={profile['speed']}: {profile['direction']}"
        )
    print("\nRECORDING / TTS FILES")
    for cue in dialogue["cues"]:
        expected = root / "audio" / "dialogue" / f"{cue_stem(cue)}.wav"
        print(
            f"  {cue['start']:06.1f}-{cue['end']:06.1f} "
            f"scene {cue['scene']:02d} {cue['speaker']:9} "
            f"{expected.relative_to(root)} :: {cue['text']}"
        )


def _media_duration(path: Path) -> float:
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(result.stdout.strip())


def _atempo_factor(duration: float, window: float) -> float | None:
    if duration <= window + 0.05:
        return None
    target_duration = max(window - 0.04, 0.25)
    return duration / target_duration


def _fit_generated_audio(path: Path, duration: float, window: float) -> bool:
    factor = _atempo_factor(duration, window)
    if factor is None:
        return False

    fitted = path.with_name(f"{path.stem}_fitted.wav")
    run(
        [
            "ffmpeg",
            "-i",
            str(path),
            "-filter:a",
            f"atempo={factor:.6f}",
            "-c:a",
            "pcm_s16le",
            "-y",
            str(fitted),
        ]
    )
    fitted.replace(path)
    return True


def validate_voice_assets(root: Path) -> list[str]:
    require_command("ffprobe")
    errors = validate_dialogue(root)
    dialogue = load_dialogue(root)
    for cue in dialogue["cues"]:
        path = cue_audio_path(root, cue)
        if path is None:
            errors.append(f"missing audio/dialogue/{cue_stem(cue)}.[wav|m4a|mp3]")
            continue
        duration = _media_duration(path)
        window = float(cue["end"]) - float(cue["start"])
        if duration > window + 0.05:
            errors.append(
                f"{path.relative_to(root)} is {duration:.2f}s; cue window is {window:.2f}s"
            )
        if duration < 0.25:
            errors.append(f"{path.relative_to(root)} is unexpectedly short ({duration:.2f}s)")
    return errors


def generate_tts(
    root: Path,
    speaker: str | None = None,
    device: str = "cpu",
    force: bool = False,
) -> None:
    require_command("ffmpeg")
    errors = validate_dialogue(root)
    if errors:
        raise ValueError("; ".join(errors))
    try:
        import numpy as np
        import soundfile as sf
        from kokoro import KPipeline
    except ImportError as error:
        raise RuntimeError(
            "TTS dependencies are missing. Run bootstrap_lightning.sh --with-tts."
        ) from error

    dialogue = load_dialogue(root)
    speakers = dialogue["speakers"]
    if speaker is not None and speaker not in speakers:
        raise ValueError(f"Unknown speaker {speaker!r}; choose from {', '.join(speakers)}")

    output_dir = root / "audio" / "dialogue"
    output_dir.mkdir(parents=True, exist_ok=True)
    pipeline = KPipeline(lang_code="a", device=device)
    sample_rate = int(dialogue.get("sample_rate", 24000))

    for cue in dialogue["cues"]:
        if speaker is not None and cue["speaker"] != speaker:
            continue
        output = output_dir / f"{cue_stem(cue)}.wav"
        if output.exists() and not force:
            print(f"SKIP existing: {output.relative_to(root)}")
            continue
        profile = speakers[cue["speaker"]]
        text = cue.get("tts_text", cue["text"])
        chunks = [
            np.asarray(audio, dtype=np.float32)
            for _, _, audio in pipeline(
                text,
                voice=profile["kokoro_voice"],
                speed=float(profile["speed"]),
            )
        ]
        if not chunks:
            raise RuntimeError(f"Kokoro produced no audio for cue {cue['id']}")
        waveform = np.concatenate(chunks)
        sf.write(output, waveform, sample_rate, subtype="PCM_16")
        duration = len(waveform) / sample_rate
        window = float(cue["end"]) - float(cue["start"])
        fitted = _fit_generated_audio(output, duration, window)
        action = "Generated and fitted" if fitted else "Generated"
        print(f"{action}: {output.relative_to(root)}")


def write_subtitles(root: Path) -> Path:
    dialogue = load_dialogue(root)
    output = root / "subtitles" / "subtitles.srt"
    output.parent.mkdir(parents=True, exist_ok=True)

    def timestamp(seconds: float) -> str:
        milliseconds = round(seconds * 1000)
        hours, milliseconds = divmod(milliseconds, 3_600_000)
        minutes, milliseconds = divmod(milliseconds, 60_000)
        whole_seconds, milliseconds = divmod(milliseconds, 1000)
        return f"{hours:02d}:{minutes:02d}:{whole_seconds:02d},{milliseconds:03d}"

    blocks = []
    for index, cue in enumerate(dialogue["cues"], start=1):
        profile = dialogue["speakers"][cue["speaker"]]
        prefix = "" if cue["speaker"] == "narrator" else f"{profile['label']}: "
        blocks.append(
            f"{index}\n{timestamp(float(cue['start']))} --> {timestamp(float(cue['end']))}"
            f"\n{prefix}{cue['text']}"
        )
    output.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
    print(f"Subtitles: {output.relative_to(root)}")
    return output


def mix_voices(root: Path) -> Path:
    require_command("ffmpeg")
    errors = validate_voice_assets(root)
    if errors:
        raise ValueError("; ".join(errors))

    project = load_project(root)
    dialogue = load_dialogue(root)
    total_duration = project["scene_count"] * project["scene_duration_seconds"]
    output = root / "audio" / "dialogue_mix.wav"

    command = [
        "ffmpeg",
        "-f",
        "lavfi",
        "-t",
        str(total_duration),
        "-i",
        "anullsrc=r=48000:cl=stereo",
    ]
    paths = []
    for cue in dialogue["cues"]:
        path = cue_audio_path(root, cue)
        assert path is not None
        paths.append(path)
        command.extend(["-i", str(path)])

    filters = [f"[0:a]atrim=duration={total_duration},asetpts=PTS-STARTPTS[base]"]
    labels = ["[base]"]
    for index, cue in enumerate(dialogue["cues"], start=1):
        delay = round(float(cue["start"]) * 1000)
        label = f"cue{index}"
        filters.append(
            f"[{index}:a]aresample=48000,aformat=sample_fmts=fltp:"
            f"channel_layouts=stereo,afade=t=in:st=0:d=0.03,"
            f"afade=t=out:st={max(_media_duration(paths[index - 1]) - 0.05, 0):.3f}:d=0.05,"
            f"adelay={delay}|{delay}[{label}]"
        )
        labels.append(f"[{label}]")
    filters.append(
        "".join(labels)
        + f"amix=inputs={len(labels)}:duration=first:normalize=0,"
        + "loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000[mix]"
    )
    command.extend(
        [
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[mix]",
            "-c:a",
            "pcm_s16le",
            "-ar",
            "48000",
            "-t",
            str(total_duration),
            "-y",
            str(output),
        ]
    )
    run(command)
    write_subtitles(root)
    print(f"Dialogue mix: {output.relative_to(root)}")
    return output
