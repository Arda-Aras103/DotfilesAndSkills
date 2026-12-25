#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

echo "[1/2] Applying mpv uosc Tokyo Night theme..."
MPV_OPTS="$HOME/.config/mpv/script-opts"
mkdir -p "$MPV_OPTS"
if [[ -f "$MPV_OPTS/uosc.conf" && ! -f "$MPV_OPTS/uosc.conf.rice.bak" ]]; then
  cp -f "$MPV_OPTS/uosc.conf" "$MPV_OPTS/uosc.conf.rice.bak"
fi
cp -f "$REPO_ROOT/configs/mpv/uosc.conf" "$MPV_OPTS/uosc.conf"

echo "[2/2] Checking qBittorrent Qt6 native theme inheritance..."
# qBittorrent inherits KDE Plasma's active TokyoNight.colors Qt6 palette automatically
# when UseCustomUITheme is false (compiling a .qbtheme archive requires qt6-qtbase-devel rcc).
QBIT_CONF="$HOME/.config/qBittorrent/qBittorrent.conf"
if [[ -f "$QBIT_CONF" ]]; then
  if [[ ! -f "$QBIT_CONF.rice.bak" ]]; then
    cp -f "$QBIT_CONF" "$QBIT_CONF.rice.bak"
  fi
fi

echo "Done. mpv uosc Tokyo Night theme applied."
