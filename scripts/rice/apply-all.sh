#!/usr/bin/env bash
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "=== [1/5] KDE Desktop, KWin, Shortcuts & Settings ==="
bash "$DIR/kde-hyprland-rice.sh"
bash "$DIR/theme-toggle.sh" tokyo
bash "$DIR/windows-rice.sh"
bash "$DIR/ergonomics-rice.sh"
bash "$DIR/settings-clean-rice.sh"
bash "$DIR/workflow-polish-rice.sh"
bash "$DIR/extras-rice.sh"
bash "$DIR/krunner-rice.sh"

echo "=== [2/5] Top Panel Island Mode, Cursor & Lock/SDDM ==="
bash "$DIR/panel-rice.sh"
bash "$DIR/panel-colorizer-tokyo.sh"
bash "$DIR/desktop-clean.sh"
bash "$DIR/desktop-widgets-rice.sh"
bash "$DIR/music-rice.sh"
bash "$DIR/panel-dropdown-rice.sh"
bash "$DIR/icons-cursor-rice.sh"
bash "$DIR/lock-sddm-rice.sh"

echo "=== [3/5] GTK, Zen Browser, Zed, Obsidian & Gaming ==="
bash "$DIR/gtk-rice.sh"
bash "$DIR/zen-rice.sh" || echo "[Warn] Zen profile not found; launch Zen once and run zen-rice.sh."
bash "$DIR/zed-rice.sh"
bash "$DIR/obsidian-rice.sh" "$DIR/../../notes" || echo "[Warn] Obsidian vault not ready; run obsidian-rice.sh later."
bash "$DIR/gaming-rice.sh" || echo "[Warn] Steam gaming theme partially skipped."
bash "$DIR/gui-extras-rice.sh"
bash "$DIR/panel-hiding-toggle.sh" install-shortcut
bash "$DIR/wallpaper-cycle.sh" install-shortcut

echo "=== [4/5] Terminal, CLI & TUI Tools ==="
bash "$DIR/terminal-rice.sh"
bash "$DIR/fastfetch-rice.sh"
bash "$DIR/cli-rice.sh"
bash "$DIR/tui-rice.sh"
bash "$DIR/dev-input-rice.sh"
# Optional (archived in configs/archive/yazi/): bash "$DIR/yazi-rice.sh"

echo "=== [5/5] Projects (KQuickLook, KZapret, Zen Extensions) ==="
bash "$DIR/projects-rice.sh"

echo ""
echo "All setup complete. Run to reload your shell: exec bash"
echo "(Note: environment.d and SDDM take full effect on next login; restart Zen Browser.)"
