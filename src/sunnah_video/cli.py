from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .assemble import assemble
from .assets import validate_assets
from .common import load_project, project_root
from .doctor import run_doctor
from .dialogue import (
    generate_tts,
    mix_voices,
    print_voice_plan,
    validate_dialogue,
    validate_voice_assets,
    write_subtitles,
)
from .ltx import approve_scene, generate_scene, print_motion_status


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sunnah-video")
    parser.add_argument(
        "--root", type=Path, default=project_root(), help="project repository root"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    doctor = subparsers.add_parser("doctor", help="check local or Lightning dependencies")
    doctor.add_argument("--require-gpu", action="store_true")

    validate = subparsers.add_parser("validate", help="validate Gemini references and scenes")
    validate.add_argument("--allow-missing", action="store_true")

    motion = subparsers.add_parser("motion", help="generate approved LTX image-to-video motion")
    target = motion.add_mutually_exclusive_group(required=True)
    target.add_argument("--scene", type=int)
    target.add_argument("--all", action="store_true")
    motion.add_argument("--profile", choices=("smoke", "final"), default="smoke")
    motion.add_argument("--dry-run", action="store_true")
    motion.add_argument("--force", action="store_true")
    motion.add_argument("--yes", action="store_true", help="confirm multi-scene GPU work")

    subparsers.add_parser("assemble", help="assemble all still/motion assets into 3:00 video")
    subparsers.add_parser("plan", help="show which scenes may use AI motion")

    voices = subparsers.add_parser("voices", help="plan, generate, validate, or mix dialogue")
    voice_action = voices.add_mutually_exclusive_group(required=True)
    voice_action.add_argument("--plan", action="store_true")
    voice_action.add_argument("--generate", action="store_true")
    voice_action.add_argument("--validate", action="store_true")
    voice_action.add_argument("--mix", action="store_true")
    voice_action.add_argument("--subtitles", action="store_true")
    voices.add_argument("--speaker", choices=("narrator", "yusuf", "mama"))
    voices.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    voices.add_argument("--force", action="store_true")

    approve = subparsers.add_parser(
        "approve", help="copy a visually reviewed final LTX clip into the assembly folder"
    )
    approve.add_argument("--scene", type=int, required=True)
    approve.add_argument("--file", type=Path)
    subparsers.add_parser("status", help="show generated, approved, and timed GPU work")
    return parser


def main() -> None:
    args = _parser().parse_args()
    root = args.root.resolve()
    config = load_project(root)

    try:
        if args.command == "doctor":
            sys.exit(0 if run_doctor(root, args.require_gpu) else 2)

        if args.command == "validate":
            issues = validate_assets(root)
            for issue in issues:
                print(f"{issue.severity}: {issue.path.relative_to(root)} - {issue.message}")
            if not issues:
                print("PASS: all Gemini references and 18 story images are valid.")
                return
            print(f"Found {len(issues)} asset issue(s).")
            sys.exit(0 if args.allow_missing else 2)

        if args.command == "plan":
            animated = set(config["animated_scenes"])
            for scene in range(1, config["scene_count"] + 1):
                mode = "LTX optional" if scene in animated else "FFmpeg only"
                print(f"scene_{scene:02d}: {mode}")
            return

        if args.command == "motion":
            scenes = config["animated_scenes"] if args.all else [args.scene]
            if len(scenes) > 1 and not (args.yes or args.dry_run):
                raise ValueError("Multi-scene GPU work requires --yes after reviewing a smoke test.")
            for scene in scenes:
                generate_scene(root, scene, args.profile, args.dry_run, args.force)
            return

        if args.command == "voices":
            if args.plan:
                errors = validate_dialogue(root)
                if errors:
                    raise ValueError("; ".join(errors))
                print_voice_plan(root)
            elif args.generate:
                generate_tts(root, args.speaker, args.device, args.force)
            elif args.validate:
                errors = validate_voice_assets(root)
                for error in errors:
                    print(f"ERROR: {error}")
                if errors:
                    raise ValueError(f"Found {len(errors)} voice asset issue(s).")
                print("PASS: all timed voice files fit their cue windows.")
            elif args.mix:
                mix_voices(root)
            elif args.subtitles:
                write_subtitles(root)
            return

        if args.command == "approve":
            approve_scene(root, args.scene, args.file)
            return

        if args.command == "status":
            print_motion_status(root)
            return

        if args.command == "assemble":
            assemble(root)
            return
    except (FileNotFoundError, RuntimeError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
