#!/usr/bin/env bash
set -euo pipefail

echo "[1/4] Reverting Kitty config..."
if [[ -f "$HOME/.config/kitty/kitty.conf.rice.bak" ]]; then
  mv -f "$HOME/.config/kitty/kitty.conf.rice.bak" "$HOME/.config/kitty/kitty.conf"
elif [[ -f "$HOME/.config/kitty/kitty.conf" ]]; then
  sed -i '/^include tokyo-night\.conf$/d' "$HOME/.config/kitty/kitty.conf"
fi
rm -f "$HOME/.config/kitty/tokyo-night.conf"

echo "[2/4] Removing Starship config and bashrc lines..."
rm -f "$HOME/.config/starship.toml"
if [[ -f "$HOME/.bashrc" ]]; then
  sed -i '/starship init bash/d; /alias ssh="kitten ssh"/d' "$HOME/.bashrc"
fi

echo "[3/4] Removing JetBrainsMono Nerd Font..."
rm -rf "$HOME/.local/share/fonts/JetBrainsMonoNerd"
fc-cache -f

echo "[4/4] Removing Starship package and COPR..."
sudo dnf remove -y starship || true
sudo dnf copr disable -y atim/starship || true
sudo dnf autoremove -y

pkill -USR1 -x kitty 2>/dev/null || true
echo "Cleanup complete. (Run exec bash to reload your current shell.)"
