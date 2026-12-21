#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

echo "[1/4] Installing Starship..."
if ! command -v starship >/dev/null 2>&1; then
  sudo dnf copr enable -y atim/starship
  sudo dnf install -y starship
fi

echo "[2/4] Checking JetBrainsMono Nerd Font..."
FONT_DIR="$HOME/.local/share/fonts/JetBrainsMonoNerd"
if [[ ! -d "$FONT_DIR" ]]; then
  mkdir -p "$FONT_DIR"
  TMP_ZIP="$(mktemp --suffix=.zip)"
  trap 'rm -f "$TMP_ZIP"' EXIT
  curl -fLo "$TMP_ZIP" "https://github.com/ryanoasis/nerd-fonts/releases/latest/download/JetBrainsMono.zip"
  unzip -oq "$TMP_ZIP" -d "$FONT_DIR"
  rm -f "$TMP_ZIP"
  fc-cache -f
fi

echo "[3/4] Applying Kitty Tokyo Night config..."
mkdir -p "$HOME/.config/kitty"
if [[ -f "$HOME/.config/kitty/kitty.conf" && ! -f "$HOME/.config/kitty/kitty.conf.rice.bak" ]]; then
  cp -f "$HOME/.config/kitty/kitty.conf" "$HOME/.config/kitty/kitty.conf.rice.bak"
fi
cp -f "$REPO_ROOT/configs/kitty/tokyo-night.conf" "$HOME/.config/kitty/tokyo-night.conf"
touch "$HOME/.config/kitty/kitty.conf"
if ! grep -qxF "include tokyo-night.conf" "$HOME/.config/kitty/kitty.conf"; then
  printf '\ninclude tokyo-night.conf\n' >> "$HOME/.config/kitty/kitty.conf"
fi

echo "[4/4] Adding Starship config and bashrc integration..."
mkdir -p "$HOME/.config"
cp -f "$REPO_ROOT/configs/starship/starship.toml" "$HOME/.config/starship.toml"
if ! grep -q 'starship init bash' "$HOME/.bashrc"; then
  printf '\neval "$(starship init bash)"\n' >> "$HOME/.bashrc"
fi
if ! grep -q 'alias ssh="kitten ssh"' "$HOME/.bashrc"; then
  printf '[ "$TERM" = "xterm-kitty" ] && alias ssh="kitten ssh"\n' >> "$HOME/.bashrc"
fi

pkill -USR1 -x kitty 2>/dev/null || true
echo "Done. New Kitty tabs/windows will open with Tokyo Night (or run: source ~/.bashrc)."
