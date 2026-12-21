#!/usr/bin/env bash
set -euo pipefail

THEME="${1:-}"
SIZE="${2:-24}"

if [[ -z "$THEME" ]]; then
  echo "Usage: $(basename "$0") <THEME_NAME> [SIZE]" >&2
  exit 1
fi

DATA_ICONS="$HOME/.local/share/icons"
LEGACY_ICONS="$HOME/.icons"

mkdir -p "$LEGACY_ICONS"
if [[ -d "$DATA_ICONS/$THEME" && ! -e "$LEGACY_ICONS/$THEME" ]]; then
  ln -sfn "$DATA_ICONS/$THEME" "$LEGACY_ICONS/$THEME"
fi

if command -v kwriteconfig6 >/dev/null 2>&1; then
  kwriteconfig6 --file kcminputrc --group Mouse --key cursorSize "$SIZE" --notify
fi

if command -v plasma-apply-cursortheme >/dev/null 2>&1; then
  plasma-apply-cursortheme "$THEME" --size "$SIZE" >/dev/null 2>&1 || {
    kwriteconfig6 --file kcminputrc --group Mouse --key cursorTheme "$THEME" --notify
    kwriteconfig6 --file kcminputrc --group Mouse --key cursorSize "$SIZE" --notify
  }
elif command -v kwriteconfig6 >/dev/null 2>&1; then
  kwriteconfig6 --file kcminputrc --group Mouse --key cursorTheme "$THEME" --notify
  kwriteconfig6 --file kcminputrc --group Mouse --key cursorSize "$SIZE" --notify
fi

if command -v gsettings >/dev/null 2>&1; then
  gsettings set org.gnome.desktop.interface cursor-theme "$THEME" || true
  gsettings set org.gnome.desktop.interface cursor-size "$SIZE" || true
fi

for ver in gtk-3.0 gtk-4.0; do
  INI="$HOME/.config/$ver/settings.ini"
  mkdir -p "$HOME/.config/$ver"
  if [[ -f "$INI" && ! -f "$INI.cursor.bak" ]]; then
    cp -f "$INI" "$INI.cursor.bak"
  fi
  kwriteconfig6 --file "$INI" --group Settings --key gtk-cursor-theme-name "$THEME"
  kwriteconfig6 --file "$INI" --group Settings --key gtk-cursor-theme-size "$SIZE"
done

mkdir -p "$LEGACY_ICONS/default"
printf '[Icon Theme]\nInherits=%s\n' "$THEME" > "$LEGACY_ICONS/default/index.theme"

if command -v flatpak >/dev/null 2>&1; then
  flatpak override --user --filesystem=xdg-data/icons:ro --filesystem="$HOME/.icons:ro" >/dev/null 2>&1 || true
fi
