from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from sunnah_video.assets import image_dimensions
from sunnah_video.common import ffconcat_escape, load_project, project_root
from sunnah_video.dialogue import _atempo_factor, load_dialogue, validate_dialogue
from sunnah_video.ltx import build_ltx_command, load_prompts

from scripts.patch_ltx_for_l4 import MARKER, patch_inference


class ProjectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.root = project_root()
        cls.config = load_project(cls.root)
        cls.prompts = load_prompts(cls.root)
        cls.dialogue = load_dialogue(cls.root)

    def test_timeline_is_exactly_three_minutes(self) -> None:
        total = self.config["scene_count"] * self.config["scene_duration_seconds"]
        self.assertEqual(total, 180)

    def test_ltx_profiles_obey_model_shape_rules(self) -> None:
        for profile in self.config["ltx"]["profiles"].values():
            self.assertEqual(profile["width"] % 32, 0)
            self.assertEqual(profile["height"] % 32, 0)
            self.assertEqual((profile["num_frames"] - 1) % 8, 0)

    def test_final_profile_fits_l4_memory_budget(self) -> None:
        profile = self.config["ltx"]["profiles"]["final"]
        self.assertLessEqual(profile["num_frames"], 81)

    def test_only_low_risk_scenes_have_prompts(self) -> None:
        expected = {f"{scene:02d}" for scene in self.config["animated_scenes"]}
        self.assertEqual(set(self.prompts["scenes"]), expected)

    def test_motion_prompts_are_literal_and_under_200_words(self) -> None:
        seeds = set()
        for data in self.prompts["scenes"].values():
            words = data["prompt"].split()
            self.assertGreaterEqual(len(words), 90)
            self.assertLessEqual(len(words), 200)
            self.assertNotIn(data["seed"], seeds)
            seeds.add(data["seed"])

    def test_png_dimensions_are_read_without_third_party_packages(self) -> None:
        signature_and_ihdr = (
            b"\x89PNG\r\n\x1a\n"
            + b"\x00\x00\x00\x0dIHDR"
            + (1920).to_bytes(4, "big")
            + (1080).to_bytes(4, "big")
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.png"
            path.write_bytes(signature_and_ihdr)
            self.assertEqual(image_dimensions(path), (1920, 1080))

    def test_apostrophe_is_escaped_for_ffmpeg_concat(self) -> None:
        escaped = ffconcat_escape(Path("Dominic O'Brian/video.mp4"))
        self.assertIn("O'\\''Brian", escaped)

    def test_configuration_files_are_valid_json(self) -> None:
        for path in (
            self.root / "config" / "project.json",
            self.root / "config" / "dialogue.json",
            self.root / "prompts" / "motion_prompts.json",
        ):
            with path.open("r", encoding="utf-8") as handle:
                self.assertIsInstance(json.load(handle), dict)

    def test_dialogue_has_three_distinct_voices(self) -> None:
        speakers = self.dialogue["speakers"]
        self.assertEqual(set(speakers), {"narrator", "yusuf", "mama"})
        voices = {profile["kokoro_voice"] for profile in speakers.values()}
        self.assertEqual(len(voices), 3)

    def test_dialogue_has_two_cues_per_scene(self) -> None:
        counts = {scene: 0 for scene in range(1, 19)}
        for cue in self.dialogue["cues"]:
            counts[cue["scene"]] += 1
        self.assertEqual(set(counts.values()), {2})

    def test_dialogue_timing_and_density_are_valid(self) -> None:
        self.assertEqual(validate_dialogue(self.root), [])

    def test_generated_voice_fit_only_speeds_up_long_audio(self) -> None:
        self.assertIsNone(_atempo_factor(3.0, 3.0))
        factor = _atempo_factor(4.5, 4.0)
        self.assertIsNotNone(factor)
        self.assertGreater(factor, 1.0)

    def test_l4_patch_is_idempotent(self) -> None:
        source = '''import torch
    vae = CausalVideoAutoencoder.from_pretrained(ckpt_path)
    text_encoder = T5EncoderModel.from_pretrained(
        text_encoder_model_name_or_path, subfolder="text_encoder"
    )
'''
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "inference.py"
            path.write_text(source, encoding="utf-8")
            patch_inference(path)
            first = path.read_text(encoding="utf-8")
            patch_inference(path)
            second = path.read_text(encoding="utf-8")
            self.assertIn(MARKER, first)
            self.assertIn("torch_dtype=torch.bfloat16", first)
            self.assertEqual(first, second)

    def test_ltx_command_does_not_force_cpu_offload_by_default(self) -> None:
        command = build_ltx_command(self.root, 1, "smoke", self.root / "output" / "test")
        self.assertNotIn("--offload_to_cpu", command)


if __name__ == "__main__":
    unittest.main()
