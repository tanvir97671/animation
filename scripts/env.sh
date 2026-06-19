#!/usr/bin/env bash

# This file is sourced into the user's interactive shell. Do not enable errexit here:
# a later diagnostic failure would otherwise close a Lightning terminal tab.
if [[ -n "${ZSH_VERSION:-}" ]]; then
  eval 'SCRIPT_PATH=${(%):-%x}'
else
  SCRIPT_PATH="${BASH_SOURCE[0]}"
fi
ROOT="$(cd "$(dirname "$SCRIPT_PATH")/.." && pwd)"

if [[ -f "$ROOT/.venv/bin/activate" ]]; then
  # shellcheck disable=SC1091
  source "$ROOT/.venv/bin/activate"
elif [[ ! -f "$ROOT/.runtime/use-studio-python" ]]; then
  echo "Bootstrap has not configured Python. Run: bash scripts/bootstrap_lightning.sh" >&2
  return 1
fi

export HF_HOME="${HF_HOME:-$ROOT/.cache/huggingface}"
export HUGGINGFACE_HUB_CACHE="${HUGGINGFACE_HUB_CACHE:-$HF_HOME/hub}"
export PYTORCH_CUDA_ALLOC_CONF="${PYTORCH_CUDA_ALLOC_CONF:-expandable_segments:True}"
export TOKENIZERS_PARALLELISM="false"

cd "$ROOT"
echo "Sunnah video environment ready: $ROOT"
