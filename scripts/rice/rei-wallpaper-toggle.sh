#!/usr/bin/env bash
set -euo pipefail

WP_DIR="$HOME/Pictures/Wallpapers/Static"
WP_CRIMSON="$WP_DIR/ReiAyanami-Crimson.png"
WP_ICE="$WP_DIR/ReiAyanami-IceDark.png"
ICON="$HOME/.local/share/icons/nerv-rei.svg"

CURR=$(grep -m1 '^Image=' "$HOME/.config/plasma-org.kde.plasma.desktop-appletsrc" 2>/dev/null | cut -d= -f2- | sed 's|^file://||' || true)

if [[ "$CURR" == "$WP_CRIMSON" && -f "$WP_ICE" ]]; then
  TARGET="$WP_ICE"
  LABEL="Rei Ice-Blue 4K"
else
  TARGET="$WP_CRIMSON"
  LABEL="Rei Crimson 4K"
fi

if [[ ! -f "$TARGET" ]]; then
  echo "Error: Wallpaper not found: $TARGET" >&2
  exit 1
fi

plasma-apply-wallpaperimage "$TARGET" || true
if command -v kwriteconfig6 >/dev/null 2>&1; then
  kwriteconfig6 --file kscreenlockerrc --group Greeter --group Wallpaper --group org.kde.image --group General --key Image "file://$TARGET" || true
  kwriteconfig6 --file kscreenlockerrc --group Greeter --group Wallpaper --group org.kde.image --group General --key PreviewImage "file://$TARGET" || true
fi

command -v notify-send >/dev/null 2>&1 && notify-send -t 2000 -i "$ICON" "EVA-00 // Wallpaper" "$LABEL" || true
echo "Active Rei wallpaper: $LABEL ($TARGET)"
