#!/usr/bin/env bash
set -euo pipefail

THEME_DST="/usr/share/plymouth/themes/rei-ayanami"
STATE_FILE="/etc/plymouth/.rei-ayanami-state"

PREV_THEME="bgrt"
if sudo test -f "$STATE_FILE"; then
  PREV_THEME="$(sudo awk -F= '/^PREV_THEME=/{print $2; exit}' "$STATE_FILE" 2>/dev/null || echo bgrt)"
  [[ -z "$PREV_THEME" || "$PREV_THEME" == "rei-ayanami" ]] && PREV_THEME="bgrt"
fi

echo "[1/2] Restoring Plymouth theme ($PREV_THEME) and rebuilding initramfs..."
sudo plymouth-set-default-theme "$PREV_THEME" -R
sudo rm -rf "$THEME_DST" "$STATE_FILE"

echo "[2/2] Done! Plymouth restored to $PREV_THEME (rhgb kept enabled for graphical boot)."
