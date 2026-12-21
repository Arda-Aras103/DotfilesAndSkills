#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ICON_DIR="$HOME/.local/share/icons"
STATE_FILE="$HOME/.config/.rice-icons-prev"

echo "[1/4] Saving current cursor setting..."
PREV_ICON="breeze-dark"
PREV_CURSOR="$(kreadconfig6 --file kcminputrc --group Mouse --key cursorTheme 2>/dev/null || true)"
if [[ -f "$STATE_FILE" ]]; then
  # shellcheck disable=SC1090
  source "$STATE_FILE"
else
  printf 'PREV_CURSOR=%q\n' "${PREV_CURSOR:-breeze_cursors}" > "$STATE_FILE"
fi

echo "[2/4] Ensuring base Bibata-Modern-Ice and building Tokyo Night + Rei Ayanami cursors..."
REMOVED_PAPIRUS=0
if rpm -q papirus-icon-theme >/dev/null 2>&1; then
  sudo dnf remove -y papirus-icon-theme
  sudo dnf autoremove -y
  REMOVED_PAPIRUS=1
fi

mkdir -p "$ICON_DIR"
if [[ ! -d "$ICON_DIR/Bibata-Modern-Ice/cursors" ]]; then
  TMP_TAR="$(mktemp --suffix=.tar.xz)"
  trap 'rm -f "$TMP_TAR"' EXIT
  curl -fsSL "https://github.com/ful1e5/Bibata_Cursor/releases/latest/download/Bibata-Modern-Ice.tar.xz" -o "$TMP_TAR"
  tar -xJf "$TMP_TAR" -C "$ICON_DIR"
  rm -f "$TMP_TAR"
fi

python3 "$SCRIPT_DIR/build-cursors.py" --base "$ICON_DIR/Bibata-Modern-Ice" --out-dir "$ICON_DIR"

echo "[3/4] Preserving Breeze icons and applying active theme cursor..."
if [[ "$(kreadconfig6 --file kdeglobals --group Icons --key Theme 2>/dev/null || true)" == "Papirus-Dark" ]]; then
  kwriteconfig6 --file kdeglobals --group Icons --key Theme "${PREV_ICON:-breeze-dark}"
fi

if command -v gsettings >/dev/null 2>&1; then
  if [[ "$(gsettings get org.gnome.desktop.interface icon-theme 2>/dev/null || true)" == "'Papirus-Dark'" ]]; then
    gsettings set org.gnome.desktop.interface icon-theme "${PREV_ICON:-breeze-dark}" || true
  fi
fi

for ver in gtk-3.0 gtk-4.0; do
  INI="$HOME/.config/$ver/settings.ini"
  if [[ -f "$INI.icons.bak" ]]; then
    mv -f "$INI.icons.bak" "$INI"
  fi
done

CURR_SCHEME="$(kreadconfig6 --file kdeglobals --group General --key ColorScheme 2>/dev/null || true)"
if [[ "$CURR_SCHEME" == "ReiAyanami" ]]; then
  TARGET_CURSOR="Bibata-Rei-Ayanami"
else
  TARGET_CURSOR="Bibata-Tokyo-Night"
fi

bash "$SCRIPT_DIR/apply-cursor-theme.sh" "$TARGET_CURSOR" 24

echo "[4/4] Finalizing cursor configuration..."
if [[ "$REMOVED_PAPIRUS" -eq 1 ]]; then
  rm -f "$HOME/.cache/icon-cache.kcache"
  systemctl --user restart plasma-plasmashell.service
fi

echo "Done. ($TARGET_CURSOR active, Breeze icons preserved.)"
