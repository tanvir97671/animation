# Lightning AI L4 Terminal Commands

Run one block at a time. Do not start final generation until the smoke test is approved.

## 1. Clone your repository

```bash
git clone <YOUR_GITHUB_REPOSITORY_URL> sunnah-water-video
cd sunnah-water-video
```

For a private repository, use your normal GitHub authentication method. Do not paste a
personal access token into a script or commit it.

## 2. Confirm the L4 and install system tools if missing

```bash
nvidia-smi
df -h .
python3 --version
git --version
ffmpeg -version
```

Only if `git`, `ffmpeg`, or `espeak-ng` is missing:

```bash
sudo apt-get update
sudo apt-get install -y git ffmpeg espeak-ng
```

## 3. Install the project, pinned LTX runtime, and model cache

Start the long installation in the background so a disconnected terminal tab does not stop
it:

```bash
bash scripts/start_bootstrap_lightning.sh
tail -f output/bootstrap.log
```

Press `Ctrl+C` only to stop watching the log; the background bootstrap continues. In a new
terminal, check it with:

```bash
cd sunnah-water-video
cat output/bootstrap.pid
ps -p "$(cat output/bootstrap.pid)" -o pid,etime,cmd
tail -n 50 output/bootstrap.log
```

When the log ends with `Bootstrap complete`, run:

```bash
source scripts/env.sh
sunnah-video doctor --require-gpu
```

Run those commands one at a time. `env.sh` supports Lightning's default zsh terminal and
does not enable shell-wide `errexit`, so a failed diagnostic remains visible instead of
closing the terminal tab.

The first install/download can take time. It downloads official model files into
`.cache/huggingface`, which Git ignores. Allow at least 35 GB free for the roughly 26 GB model
cache plus environment and outputs. It also applies a pinned BF16 loader patch that prevents
an avoidable FP32 VRAM spike on the 24 GB L4; `doctor` verifies that patch.
The LTX checkpoint, upscaler, and T5 repository revisions are pinned and linked into the
runtime, so inference does not silently switch to a newer model revision.

## 4. Generate the three distinct voices

Print the full cast, dialogue, timing, and expected file names without generating anything:

```bash
sunnah-video voices --plan
```

Generate Narrator, Yusuf, and Mama with three different non-cloned Kokoro voices. CPU is
intentional; preserve L4 VRAM for video:

```bash
sunnah-video voices --generate --device cpu
sunnah-video voices --validate
sunnah-video voices --mix
ffprobe -v error -show_entries format=duration \
  -of default=noprint_wrappers=1:nokey=1 audio/dialogue_mix.wav
```

Expected duration: `180.000000`. Listen to all lines before motion generation. A bad TTS line
may be replaced with a matching WAV/M4A/MP3 under `audio/dialogue/`; exact names are printed
by `voices --plan`.

## 5. Check the production plan and Gemini files

Before adding images, this lists the expected missing files without failing:

```bash
sunnah-video plan
sunnah-video validate --allow-missing
```

After the four references and all 18 scenes are present:

```bash
sunnah-video validate
```

Do not generate motion until validation prints `PASS`.

## 6. Print scene 01's command without using credits

```bash
sunnah-video motion --scene 1 --profile smoke --dry-run
```

## 7. Run one short smoke test

```bash
sunnah-video motion --scene 1 --profile smoke
find output/ltx_raw/smoke/scene_01 -maxdepth 1 -type f -name '*.mp4' -print
```

Download or preview that MP4. Reject it for any face, hand, clothing, kitchen, or object
drift. A failed smoke test means stop and adjust the still/prompt; do not start finals.

## 8. Generate and approve final motion one scene at a time

Check remaining Lightning credits between commands. A generation is written only to the
review directory. Preview it frame by frame, then explicitly approve it. Assembly ignores
unapproved clips.

Use this priority order: `01`, `07`, `16`, then `02`, `06`, and finally `18`. Generate only
one scene:

```bash
sunnah-video motion --scene 1 --profile final
sunnah-video status
find output/ltx_raw/final/scene_01 -maxdepth 1 -type f -name '*.mp4' -print
```

STOP and preview the result. Only after it passes frame-by-frame review, run:

```bash
sunnah-video approve --scene 1
```

Repeat the same generate, status, preview, and approve process by replacing `1` with `7`,
then `16`, `2`, `6`, and `18`. Check the Lightning credit dashboard after every generated
scene. The first three provide the best value if the budget runs low.

Do not run an `approve` command until you have watched that generated file. To approve a
specific reviewed result instead of the newest one:

```bash
sunnah-video approve --scene 1 --file output/ltx_raw/final/scene_01/EXACT_FILE.mp4
```

If credits are low, stop after any command. The final assembly
automatically falls back to safe still-image motion for every missing LTX clip.

## 9. Inspect generated files and logs

```bash
ls -lh motion/
cat output/generation_log.jsonl
```

Delete a rejected clip so assembly uses the approved Gemini still instead:

```bash
rm motion/motion_XX.mp4
```

Replace `XX` with the scene number. This command affects only generated output.

## 10. Assemble the three-minute video

The preferred audio is `audio/dialogue_mix.wav`. A single `audio/narration.*` remains a
fallback. Optional ambience uses the same extensions and the name `ambience`.

```bash
sunnah-video validate
sunnah-video assemble
ffprobe -v error -show_entries stream=width,height,r_frame_rate \
  -show_entries format=duration -of json output/final_sunnah_water_1080p.mp4
ls -lh output/final_sunnah_water_1080p.mp4
```

Expected values: 1920x1080, 30 fps, approximately 180.0 seconds.

## 11. Preserve outputs before stopping the Studio

Use Lightning's file download control or push only small source changes to Git. Generated
videos and audio are ignored by Git intentionally. Copy these files out before deleting a
non-persistent Studio:

```text
output/final_sunnah_water_1080p.mp4
output/generation_log.jsonl
motion/motion_01.mp4 (and other accepted motion clips)
subtitles/subtitles.srt
audio/dialogue_mix.wav
```

Then stop the Lightning Studio so it does not continue consuming credits.
