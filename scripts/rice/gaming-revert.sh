#!/usr/bin/env bash
set -euo pipefail

ADWAITA_CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/adwaita-for-steam"

echo "[1/1] Reverting Steam theme (Adwaita-for-Steam)..."
STEAM_DIRS=()
[[ -d "$HOME/.local/share/Steam/steamui" ]] && STEAM_DIRS+=("$HOME/.local/share/Steam")
[[ -d "$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamui" ]] && STEAM_DIRS+=("$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam")

if [[ ${#STEAM_DIRS[@]} -gt 0 && -f "$ADWAITA_CACHE/install.py" ]]; then
  (
    cd "$ADWAITA_CACHE"
    python3 install.py -t "${STEAM_DIRS[@]}" --uninstall
  )
else
  echo "  [Skip] Steam or Adwaita-for-Steam cache not found."
fi

echo "Steam theme reverted. Restart Steam."
