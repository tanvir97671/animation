# Sunnah Water Video Pipeline

A GitHub-ready production pipeline for an 18-scene, three-minute, 16:9 educational video.
Gemini Nano Banana Pro supplies the locked still images. An NVIDIA L4 on Lightning AI may
animate six low-risk scenes with the official LTX-Video 2B distilled model. FFmpeg handles
the remaining scenes and creates the exact 180-second final video.

Dialogue is structured as 36 timed cues for three distinct voices: a warm narrator, Yusuf,
and Mama speaking off-screen. Keeping Mama off-screen improves the lesson without adding a
second visual character that could drift between Gemini frames. You may record the lines or
generate non-cloned synthetic voices with the optional Kokoro pipeline.

The full religious review, Gemini prompts, continuity bible, and image QC process remain in
[`sunnah_water_video_complete_guide.txt`](sunnah_water_video_complete_guide.txt). Its original
narration has been superseded by the timed dialogue in `config/dialogue.json`.

## Why this architecture

- L4: 24 GB VRAM, appropriate for the 2B distilled workflow with CPU offload.
- L4 bootstrap patch: T5 and VAE load directly in BF16 to avoid an FP32 startup spike.
- 14-credit limit: only six scenes are GPU-eligible; priority is 01, 07, 16, 02, 06, 18.
- Drinking and hand/glass scenes: deterministic movement only to avoid generative deformation.
- Reproducibility: fixed prompts, fixed seeds, pinned LTX repository commit, generation log.
- Model integrity: pinned Hugging Face revisions are linked into the local runtime.
- Review gate: generated LTX clips stay outside `motion/` until explicitly approved.
- Output: 1920x1080, 30 fps, exactly 03:00.

The project cannot read Lightning's credit balance. The allowlist limits jobs, but it cannot
guarantee the six jobs fit 14 credits because credit rates and runtime are account-dependent.
Check the Lightning dashboard before every final render and stop the Studio when idle.

The model cache is large: approximately 26 GB for the 2B checkpoint, spatial upscaler, and
required T5 text encoder/tokenizer, plus the Python environment. Check free disk before
bootstrap. The bootstrap prefetches these files once so a final render does not begin with a
hidden download.

## Repository layout

```text
config/                 L4 and final-video settings
gemini_images/          all Gemini references and scene PNG files
prompts/                locked LTX prompts and seeds
src/sunnah_video/       validation, GPU wrapper, assembly, and CLI
scripts/                Lightning bootstrap and environment activation
audio/                  narration and optional ambience
motion/                 accepted final LTX clips
segments/               generated ten-second intermediate clips
subtitles/              YouTube SRT file
output/                 smoke tests, logs, and final video
tests/                  zero-credit local tests
```

## Mandatory image names

```text
gemini_images/references/character_sheet.png
gemini_images/references/expression_sheet.png
gemini_images/references/kitchen_reference.png
gemini_images/references/prop_sheet.png
gemini_images/scenes/scene_01.png
...
gemini_images/scenes/scene_18.png
```

Story images must be 16:9 PNG files at 1280x720 or larger. Gemini 2K is preferred.

## Quick start on Lightning

```bash
git clone <YOUR_GITHUB_REPOSITORY_URL> sunnah-water-video
cd sunnah-water-video
bash scripts/start_bootstrap_lightning.sh
tail -f output/bootstrap.log
source scripts/env.sh
sunnah-video doctor --require-gpu
sunnah-video validate
sunnah-video voices --plan
sunnah-video voices --generate --device cpu
sunnah-video voices --validate
sunnah-video voices --mix
sunnah-video motion --scene 1 --profile smoke --dry-run
sunnah-video motion --scene 1 --profile smoke
```

Final clips require visual approval before assembly can use them:

```bash
sunnah-video motion --scene 1 --profile final
sunnah-video approve --scene 1
```

Review the smoke MP4 before running any final scene. The exact safe command sequence is in
[`LIGHTNING_COMMANDS.md`](LIGHTNING_COMMANDS.md).

## Final assembly

Create `audio/dialogue_mix.wav` with the voice commands above, or place a fallback
`narration.m4a` (or WAV/MP3) in `audio/`, then run:

```bash
source scripts/env.sh
sunnah-video assemble
ffprobe -v error -show_entries format=duration \
  -of default=noprint_wrappers=1:nokey=1 output/final_sunnah_water_1080p.mp4
```

Upload `subtitles/subtitles.srt` separately to YouTube rather than burning captions into the
video. This keeps corrections and accessibility straightforward.

## Local tests

After installing the root package:

```bash
python -m unittest discover -s tests -v
sunnah-video plan
sunnah-video validate --allow-missing
```

## Upstream projects

- LTX-Video: https://github.com/Lightricks/LTX-Video
- LTX model files: https://huggingface.co/Lightricks/LTX-Video
- Kokoro voice model: https://huggingface.co/hexgrad/Kokoro-82M
- Gemini image generation: https://ai.google.dev/gemini-api/docs/image-generation
"# animation" 
"# animation" 
"# animation" 
"# animation" 
"# animation" 
"# animation" 
"# animation" 
"# animation" 
