#!/usr/bin/env bash
# Reinstall Heroic Games Launcher and/or Prism Launcher (Flatpak) and restore
# all backed-up settings, accounts, instances, and Flatpak overrides in one command.
#
# Usage:
#   bash scripts/restore-game-launchers.sh            # Restore both Heroic & Prism
#   bash scripts/restore-game-launchers.sh --heroic   # Restore Heroic only
#   bash scripts/restore-game-launchers.sh --prism    # Restore Prism only
set -euo pipefail

BACKUP_DIR="$HOME/.local/backups/game-launchers"
DO_HEROIC=0
DO_PRISM=0

if [[ $# -eq 0 ]]; then
  DO_HEROIC=1
  DO_PRISM=1
else
  for arg in "$@"; do
    case "$arg" in
      --heroic) DO_HEROIC=1 ;;
      --prism)  DO_PRISM=1 ;;
      --all)    DO_HEROIC=1; DO_PRISM=1 ;;
      -h|--help)
        sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//'
        exit 0
        ;;
      *)
        echo "Unknown option: $arg" >&2
        exit 2
        ;;
    esac
  done
fi

restore_one() {
  local app_id="$1"
  local archive="$BACKUP_DIR/$2"
  if [[ ! -f "$archive" ]]; then
    echo "[ERROR] Backup archive missing: $archive" >&2
    exit 1
  fi
  echo "==> Installing $app_id from Flathub..."
  flatpak install -y flathub "$app_id"
  echo "==> Restoring settings from $archive..."
  tar --zstd -xf "$archive" -C "$HOME"
  echo "[OK] $app_id installed and restored."
}

if [[ "$DO_HEROIC" -eq 1 ]]; then
  restore_one "com.heroicgameslauncher.hgl" "heroic-settings.tar.zst"
fi

if [[ "$DO_PRISM" -eq 1 ]]; then
  restore_one "org.prismlauncher.PrismLauncher" "prism-settings.tar.zst"
fi

kbuildsycoca6 --noincremental 2>/dev/null || true
echo "Done."
