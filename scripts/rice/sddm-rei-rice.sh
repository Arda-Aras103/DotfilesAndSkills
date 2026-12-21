#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
THEME_DST="/usr/share/sddm/themes/cyber-wireframe"
IMG_SRC="$REPO_ROOT/configs/rei-ayanami/rei-crimson-wallpaper.png"

if [[ ! -d "$THEME_DST" ]]; then
  echo "Error: $THEME_DST not found. Run sddm-cyber-rice.sh first." >&2
  exit 1
fi

echo "[1/2] Backing up existing SDDM cyber-wireframe user overrides..."
if sudo test -f "$THEME_DST/theme.conf.user" && ! sudo test -f "$THEME_DST/theme.conf.user.rei.bak"; then
  sudo cp -f "$THEME_DST/theme.conf.user" "$THEME_DST/theme.conf.user.rei.bak"
fi

echo "[2/2] Applying Rei Ayanami (NERV // EVA-00) SDDM login theme..."
sudo install -m 644 "$IMG_SRC" "$THEME_DST/rei-login.png"
sudo tee "$THEME_DST/theme.conf.user" >/dev/null <<'EOF'
[General]
BackgroundColor=#05070c
ForegroundColor=#e6edf7
PillColor=#121826
AccentShade=#1e334f
WireframeColor=#88c9f2
ErrorColor=#e03e52
FontFamily=JetBrainsMono Nerd Font
CustomImage=rei-login.png
ImageAlign=center
Clock24Hour=true
ShowDayHeader=true
FrameTitle=NERV // EVA-00 ACCESS
EOF

echo "Done! Rei Ayanami (NERV // EVA-00) SDDM login screen is active."
echo "Revert cleanly at any time with:"
echo "  $SCRIPT_DIR/sddm-rei-revert.sh"
