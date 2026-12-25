#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_SCRIPT="$SCRIPT_DIR/transcribe_videos.py"
BIN_DIR="$HOME/.local/bin"
WRAPPER_PATH="$BIN_DIR/transcribe"

if [[ ! -f "$TARGET_SCRIPT" ]]; then
  echo "Error: $TARGET_SCRIPT not found." >&2
  exit 1
fi

mkdir -p "$BIN_DIR"

cat > "$WRAPPER_PATH" <<EOF
#!/usr/bin/env bash
set -euo pipefail

TARGET_SCRIPT="$TARGET_SCRIPT"
HF_HUB_DIR="\${HF_HOME:-\$HOME/.cache/huggingface}/hub"
UV_CACHE_DIR="\${UV_CACHE_DIR:-\$HOME/.cache/uv}"

case "\${1:-}" in
  --clean)
    shopt -s nullglob
    whisper_dirs=("\$HF_HUB_DIR"/models--*faster-whisper*)
    shopt -u nullglob
    if (( \${#whisper_dirs[@]} > 0 )); then
      rm -rf "\${whisper_dirs[@]}"
      echo "Removed Whisper model cache (\${#whisper_dirs[@]} dir(s))."
    else
      echo "No Whisper model cache found."
    fi
    if command -v uv >/dev/null 2>&1; then
      uv cache clean
    fi
    exit 0
    ;;
  --status)
    echo "Wrapper : \$0"
    echo "Script  : \$TARGET_SCRIPT"
    shopt -s nullglob
    whisper_dirs=("\$HF_HUB_DIR"/models--*faster-whisper*)
    shopt -u nullglob
    if (( \${#whisper_dirs[@]} > 0 )); then
      du -sh "\${whisper_dirs[@]}"
    else
      echo "Whisper cache : 0B (not cached)"
    fi
    if [[ -d "\$UV_CACHE_DIR" ]]; then
      du -sh "\$UV_CACHE_DIR"
    else
      echo "uv cache      : 0B (not cached)"
    fi
    exit 0
    ;;
esac

export UV_PYTHON_DOWNLOADS=automatic
exec uv run "\$TARGET_SCRIPT" "\$@"
EOF

chmod 0755 "$WRAPPER_PATH"
echo "Installed on-demand transcribe command -> $WRAPPER_PATH"

case ":$PATH:" in
  *":$BIN_DIR:"*)
    echo "Ready: run 'transcribe --status' or 'transcribe <video|dir>'."
    ;;
  *)
    echo "Note: add $BIN_DIR to PATH (export PATH=\"\$HOME/.local/bin:\$PATH\") to call 'transcribe' directly."
    ;;
esac
