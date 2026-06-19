#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LTX_DIR="$ROOT/.runtime/LTX-Video"
LTX_REPOSITORY="https://github.com/Lightricks/LTX-Video.git"
LTX_COMMIT="4b2d053057623ddd4d0a1d3e9cd28890e9ef487f"
WITH_MODELS=0
WITH_TTS=0

mkdir -p "$ROOT/output" "$ROOT/.cache/huggingface"
LOG_FILE="$ROOT/output/bootstrap.log"

on_error() {
  local exit_code=$?
  echo
  echo "BOOTSTRAP FAILED (exit $exit_code) near line ${BASH_LINENO[0]}." >&2
  echo "Reopen a terminal and inspect: tail -n 100 '$LOG_FILE'" >&2
  echo "The Hugging Face cache is resumable; rerunning the same command is safe." >&2
  exit "$exit_code"
}
trap on_error ERR

while [[ $# -gt 0 ]]; do
  case "$1" in
    --with-models) WITH_MODELS=1 ;;
    --with-tts) WITH_TTS=1 ;;
    *)
      echo "Usage: bash scripts/bootstrap_lightning.sh [--with-models] [--with-tts]" >&2
      exit 2
      ;;
  esac
  shift
done

if [[ "$WITH_MODELS" -eq 1 ]]; then
  free_kib="$(df -Pk "$ROOT" | awk 'NR==2 {print $4}')"
  cache_kib="$(du -sk "$ROOT/.cache/huggingface" | awk '{print $1}')"
  cache_kib="${cache_kib:-0}"
  free_gib=$((free_kib / 1024 / 1024))
  recoverable_gib=$(((free_kib + cache_kib) / 1024 / 1024))
  echo "Disk preflight: ${free_gib} GiB free; ${recoverable_gib} GiB free plus existing model cache."
  if (( free_gib < 8 || recoverable_gib < 35 )); then
    echo "Insufficient disk for the pinned model cache and safe working space." >&2
    echo "Use a Studio disk with at least 35 GiB available, then rerun this command." >&2
    exit 2
  fi
fi

for command in git ffmpeg ffprobe python3; do
  if ! command -v "$command" >/dev/null 2>&1; then
    echo "Required command is missing: $command" >&2
    echo "On an Ubuntu Lightning Studio run: sudo apt-get update && sudo apt-get install -y git ffmpeg" >&2
    exit 2
  fi
done

python3 - <<'PY'
import sys
if not ((3, 10) <= sys.version_info[:2] < (3, 13)):
    raise SystemExit(f"Python 3.10, 3.11, or 3.12 is required; found {sys.version.split()[0]}")
PY

mkdir -p "$ROOT/.runtime" "$ROOT/.cache/huggingface" "$ROOT/output"

if [[ "$WITH_TTS" -eq 1 ]] && ! command -v espeak-ng >/dev/null 2>&1; then
  echo "espeak-ng is required for Kokoro English fallback." >&2
  echo "Run: sudo apt-get update && sudo apt-get install -y espeak-ng" >&2
  exit 2
fi

STUDIO_PYTHON_MARKER="$ROOT/.runtime/use-studio-python"
if [[ -f "$ROOT/.venv/bin/activate" ]]; then
  # shellcheck disable=SC1091
  source "$ROOT/.venv/bin/activate"
elif python3 -m venv --system-site-packages "$ROOT/.venv"; then
  # shellcheck disable=SC1091
  source "$ROOT/.venv/bin/activate"
  rm -f "$STUDIO_PYTHON_MARKER"
else
  echo "Virtual environments are unavailable; using the active Lightning Studio Python."
  touch "$STUDIO_PYTHON_MARKER"
fi

python -m pip install --upgrade pip setuptools wheel
python -m pip install --editable "$ROOT"

if [[ ! -d "$LTX_DIR/.git" ]]; then
  git clone --filter=blob:none --no-checkout "$LTX_REPOSITORY" "$LTX_DIR"
fi

git -C "$LTX_DIR" fetch --depth 1 origin "$LTX_COMMIT"
git -C "$LTX_DIR" checkout --detach "$LTX_COMMIT"
python "$ROOT/scripts/patch_ltx_for_l4.py" "$LTX_DIR/ltx_video/inference.py"
python -m pip install --editable "${LTX_DIR}[inference]"

if [[ "$WITH_TTS" -eq 1 ]]; then
  python -m pip install --editable "$ROOT[tts]"
fi

export HF_HOME="$ROOT/.cache/huggingface"
export HUGGINGFACE_HUB_CACHE="$HF_HOME/hub"
export PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True"
export PROJECT_ROOT="$ROOT"
export LTX_RUNTIME_DIR="$LTX_DIR"
export HF_HUB_DOWNLOAD_TIMEOUT="${HF_HUB_DOWNLOAD_TIMEOUT:-120}"
export HF_HUB_ETAG_TIMEOUT="${HF_HUB_ETAG_TIMEOUT:-30}"
export PIP_PROGRESS_BAR="off"

python - <<'PY'
import torch
print("PyTorch:", torch.__version__)
print("CUDA available:", torch.cuda.is_available())
if torch.cuda.is_available():
    print("GPU:", torch.cuda.get_device_name(0))
    print("VRAM GiB:", round(torch.cuda.get_device_properties(0).total_memory / 2**30, 2))
else:
    raise SystemExit("CUDA is unavailable. Confirm the Lightning Studio is using an L4 GPU.")
PY

if [[ "$WITH_MODELS" -eq 1 ]]; then
  python - <<'PY'
import os
from pathlib import Path

from huggingface_hub import hf_hub_download, snapshot_download

repo = "Lightricks/LTX-Video"
ltx_revision = "8984fa25007f376c1a299016d0957a37a2f797bb"
runtime = Path(os.environ["LTX_RUNTIME_DIR"])
for filename in (
    "ltxv-2b-0.9.8-distilled.safetensors",
    "ltxv-spatial-upscaler-0.9.8.safetensors",
):
    path = Path(hf_hub_download(repo_id=repo, filename=filename, revision=ltx_revision))
    print("Downloaded:", path)
    link = runtime / filename
    if link.is_symlink() or link.is_file():
        link.unlink()
    link.symlink_to(path)
    print("Runtime link:", link, "->", path)

text_encoder = Path(snapshot_download(
    repo_id="PixArt-alpha/PixArt-XL-2-1024-MS",
    revision="b89adadeccd9ead2adcb9fa2825d3fabec48d404",
    allow_patterns=["text_encoder/*", "tokenizer/*"],
    max_workers=1,
))
print("Downloaded required T5 text encoder/tokenizer:", text_encoder)
text_link = runtime / "pixart-text-encoder"
if text_link.is_symlink() or text_link.is_file():
    text_link.unlink()
if text_link.exists():
    raise SystemExit(f"Expected a symlink location, found a directory: {text_link}")
text_link.symlink_to(text_encoder, target_is_directory=True)
print("Runtime link:", text_link, "->", text_encoder)
PY
fi

echo
echo "Bootstrap complete. Activate this project with:"
echo "  source scripts/env.sh"
echo "Then check the L4 with:"
echo "  sunnah-video doctor --require-gpu"
