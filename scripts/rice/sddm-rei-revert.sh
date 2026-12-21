#!/usr/bin/env bash
set -euo pipefail

THEME_DST="/usr/share/sddm/themes/cyber-wireframe"

echo "[1/2] Restoring previous SDDM cyber-wireframe theme..."
if sudo test -f "$THEME_DST/theme.conf.user.rei.bak"; then
  sudo mv -f "$THEME_DST/theme.conf.user.rei.bak" "$THEME_DST/theme.conf.user"
else
  sudo rm -f "$THEME_DST/theme.conf.user"
fi
sudo rm -f "$THEME_DST/rei-login.png"

echo "[2/2] Done! SDDM login screen restored."
