#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STEAM_CSS_SRC="$SCRIPT_DIR/../../configs/steam/tokyo-night-custom.css"
ADWAITA_CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/adwaita-for-steam"

echo "[1/1] Applying Tokyo Night theme to Steam (Adwaita-for-Steam)..."
STEAM_DIRS=()
[[ -d "$HOME/.local/share/Steam/steamui" ]] && STEAM_DIRS+=("$HOME/.local/share/Steam")
[[ -d "$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamui" ]] && STEAM_DIRS+=("$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam")

if [[ ${#STEAM_DIRS[@]} -eq 0 ]]; then
  echo "  [Skip] Steam installation not found."
  exit 0
fi

if [[ ! -f "$ADWAITA_CACHE/install.py" ]]; then
  rm -rf "$ADWAITA_CACHE"
  git clone --depth 1 https://github.com/tkashkin/Adwaita-for-Steam.git "$ADWAITA_CACHE"
elif [[ -d "$ADWAITA_CACHE/.git" ]]; then
  git -C "$ADWAITA_CACHE" fetch --depth 1 origin >/dev/null 2>&1 \
    && git -C "$ADWAITA_CACHE" reset --hard origin/HEAD >/dev/null 2>&1 \
    || echo "  [Warn] Could not update Adwaita-for-Steam (offline?); using cached copy."
fi

(
  cd "$ADWAITA_CACHE"
  python3 install.py \
    -t "${STEAM_DIRS[@]}" \
    -c tokyo-night \
    -a '#7aa2f7' \
    -s dark \
    --windowcontrols-theme breeze \
    --windowcontrols-layout kde \
    -e general/cursor-pointer \
    --custom-css "$STEAM_CSS_SRC"
)

echo "Done! Restart Steam to see the Tokyo Night theme."
