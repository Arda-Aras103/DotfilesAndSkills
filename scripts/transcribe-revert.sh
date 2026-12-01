#!/usr/bin/env bash
set -euo pipefail

WRAPPER_PATH="$HOME/.local/bin/transcribe"
HF_HUB_DIR="${HF_HOME:-$HOME/.cache/huggingface}/hub"

rm -f "$WRAPPER_PATH"

shopt -s nullglob
whisper_dirs=("$HF_HUB_DIR"/models--*faster-whisper*)
shopt -u nullglob
if (( ${#whisper_dirs[@]} > 0 )); then
  rm -rf "${whisper_dirs[@]}"
fi

if command -v uv >/dev/null 2>&1; then
  uv cache clean
fi

echo "Removed $WRAPPER_PATH and cleaned Whisper/uv caches."
