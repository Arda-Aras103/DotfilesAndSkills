#!/usr/bin/env bash
# Idempotent Fedora setup/revert for fast Rust builds (mold linker + sccache).
# Supports --dry-run and --revert.
set -euo pipefail

DRY_RUN=0
REVERT=0
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=1 ;;
    --revert) REVERT=1 ;;
    -h|--help)
      echo "Usage: $0 [--dry-run] [--revert]"
      exit 0
      ;;
    *)
      echo "Unknown flag: $arg" >&2
      exit 2
      ;;
  esac
done

CARGO_CFG="$HOME/.cargo/config.toml"
BACKUP_CFG="$HOME/.cargo/config.toml.pre-fastbuild.bak"
MARKER="# Managed by scripts/system/setup-rust-fastbuild.sh"

run_cmd() {
  if (( DRY_RUN )); then
    printf '[dry-run] %s\n' "$*"
  else
    "$@"
  fi
}

if (( REVERT )); then
  if [ -f "$CARGO_CFG" ] && grep -qF "$MARKER" "$CARGO_CFG"; then
    if [ -f "$BACKUP_CFG" ]; then
      run_cmd mv -f "$BACKUP_CFG" "$CARGO_CFG"
    else
      run_cmd rm -f "$CARGO_CFG"
    fi
  fi
  run_cmd sudo dnf remove -y mold sccache
  run_cmd sudo dnf autoremove -y
  echo "Reverted Rust fast-build setup."
  exit 0
fi

if ! command -v mold >/dev/null 2>&1 || ! command -v sccache >/dev/null 2>&1; then
  run_cmd sudo dnf install -y mold sccache
fi

if (( DRY_RUN )); then
  printf '[dry-run] write %s (mold + sccache)\n' "$CARGO_CFG"
  exit 0
fi

mkdir -p "$(dirname "$CARGO_CFG")"
if [ -f "$CARGO_CFG" ] && ! grep -qF "$MARKER" "$CARGO_CFG" && [ ! -f "$BACKUP_CFG" ]; then
  cp "$CARGO_CFG" "$BACKUP_CFG"
fi

cat > "$CARGO_CFG" <<'EOF'
# Managed by scripts/system/setup-rust-fastbuild.sh
[build]
rustc-wrapper = "sccache"

[target.x86_64-unknown-linux-gnu]
rustflags = ["-C", "link-arg=-fuse-ld=mold"]
EOF

echo "Configured mold + sccache in $CARGO_CFG"
sccache --show-stats >/dev/null 2>&1 || true
