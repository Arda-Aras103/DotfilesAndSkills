#!/usr/bin/env bash
set -euo pipefail

ICON_DIR="$HOME/.local/share/icons"
LEGACY_DIR="$HOME/.icons"
STATE_FILE="$HOME/.config/.rice-icons-prev"

PREV_CURSOR="breeze_cursors"
if [[ -f "$STATE_FILE" ]]; then
  # shellcheck disable=SC1090
  source "$STATE_FILE"
fi
if [[ -z "${PREV_CURSOR:-}" || "$PREV_CURSOR" == "breeze" ]]; then
  PREV_CURSOR="breeze_cursors"
fi

echo "[1/3] Removing custom Bibata cursor themes (and Papirus-Dark if present)..."
REMOVED_PAPIRUS=0
if rpm -q papirus-icon-theme >/dev/null 2>&1; then
  sudo dnf remove -y papirus-icon-theme
  sudo dnf autoremove -y
  REMOVED_PAPIRUS=1
fi
for theme in Bibata-Tokyo-Night Bibata-Rei-Ayanami Bibata-Tokyo-Katana Bibata-Rei-Longinus Bibata-Modern-Ice; do
  rm -rf "$ICON_DIR/$theme" "$LEGACY_DIR/$theme"
done
# Also remove dynamic wallpaper-cycle accent cursor caches
for dyn in "$ICON_DIR"/Bibata-Tokyo-[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f] \
           "$LEGACY_DIR"/Bibata-Tokyo-[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]; do
  [[ -e "$dyn" || -L "$dyn" ]] && rm -rf "$dyn"
done
rm -f "$LEGACY_DIR/default/index.theme"
rmdir "$LEGACY_DIR/default" 2>/dev/null || true

echo "[2/3] Restoring previous KDE and GTK cursor settings..."
if command -v plasma-apply-cursortheme >/dev/null 2>&1; then
  plasma-apply-cursortheme "$PREV_CURSOR" --size 24 || true
else
  kwriteconfig6 --file kcminputrc --group Mouse --key cursorTheme "$PREV_CURSOR" --notify
  kwriteconfig6 --file kcminputrc --group Mouse --key cursorSize 24 --notify
fi

if command -v gsettings >/dev/null 2>&1; then
  gsettings set org.gnome.desktop.interface cursor-theme "$PREV_CURSOR" || true
  gsettings set org.gnome.desktop.interface cursor-size 24 || true
fi

for ver in gtk-3.0 gtk-4.0; do
  INI="$HOME/.config/$ver/settings.ini"
  if [[ -f "$INI.cursor.bak" ]]; then
    mv -f "$INI.cursor.bak" "$INI"
  elif [[ -f "$INI.icons.bak" ]]; then
    mv -f "$INI.icons.bak" "$INI"
  else
    rm -f "$INI"
  fi
done
rm -f "$STATE_FILE"

echo "[3/3] Finalizing cursor revert..."
if [[ "$REMOVED_PAPIRUS" -eq 1 ]]; then
  rm -f "$HOME/.cache/icon-cache.kcache"
  systemctl --user restart plasma-plasmashell.service
fi
echo "Cursor settings reverted."
