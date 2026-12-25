#!/usr/bin/env bash
set -euo pipefail

SCRIPT_PATH="$(readlink -f "${BASH_SOURCE[0]}")"
RUNTIME_DIR="${XDG_RUNTIME_DIR:-/tmp}"
LOCK_FILE="$RUNTIME_DIR/panel-hiding-toggle.lock"
STATE_FILE="${XDG_STATE_HOME:-$HOME/.local/state}/panel-hiding.state"
DESKTOP_FILE="$HOME/.local/share/applications/panel-hiding-toggle.desktop"

set_hiding() {
  local mode="$1"
  dbus-send --session --type=method_call --dest=org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell.evaluateScript \
    "string:panels().forEach(function(p){ p.hiding = \"$mode\"; });" >/dev/null 2>&1 || true
  mkdir -p "$(dirname "$STATE_FILE")"
  echo "$mode" > "$STATE_FILE"
}

cmd_toggle() {
  exec 9>"$LOCK_FILE"
  flock -n 9 || exit 0
  local cur="none"
  [[ -f "$STATE_FILE" ]] && cur="$(cat "$STATE_FILE" 2>/dev/null || echo none)"
  if [[ "$cur" == "autohide" ]]; then
    set_hiding "none"
    echo "Panel hiding: none"
  else
    set_hiding "autohide"
    echo "Panel hiding: autohide"
  fi
}

cmd_install_shortcut() {
  mkdir -p "$(dirname "$DESKTOP_FILE")"
  cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=Toggle Panel Auto-Hide
Exec=$SCRIPT_PATH toggle
Icon=view-fullscreen
NoDisplay=true
StartupNotify=false
X-KDE-GlobalAccel-CommandShortcut=true
EOF
  kbuildsycoca6 --noincremental >/dev/null 2>&1 || true
  # flags=6: SetPresent|NoAutoloading; Qt::META|Qt::SHIFT|Qt::Key_P = 301989968
  busctl --user call org.kde.kglobalaccel /component/panel_hiding_toggle_desktop org.kde.kglobalaccel.Component cleanUp >/dev/null 2>&1 || true
  busctl --user call org.kde.kglobalaccel /kglobalaccel org.kde.KGlobalAccel doRegister as 4 "panel-hiding-toggle.desktop" "_launch" "Toggle Panel Auto-Hide" "Toggle Panel Auto-Hide" >/dev/null 2>&1 || true
  busctl --user call org.kde.kglobalaccel /kglobalaccel org.kde.KGlobalAccel setShortcut asaiu 4 "panel-hiding-toggle.desktop" "_launch" "Toggle Panel Auto-Hide" "Toggle Panel Auto-Hide" 1 301989968 6 >/dev/null 2>&1 || true
  kwriteconfig6 --file kglobalshortcutsrc --group "services" --group "panel-hiding-toggle.desktop" --key "_launch" "Meta+Shift+P"
  echo "Installed Meta+Shift+P shortcut -> $SCRIPT_PATH toggle"
}

cmd_remove_shortcut() {
  set_hiding "none"
  busctl --user call org.kde.kglobalaccel /kglobalaccel org.kde.KGlobalAccel unregister ss "panel-hiding-toggle.desktop" "_launch" >/dev/null 2>&1 || true
  rm -f "$DESKTOP_FILE" "$STATE_FILE"
  kwriteconfig6 --file kglobalshortcutsrc --group "services" --group "panel-hiding-toggle.desktop" --key "_launch" --delete 2>/dev/null || true
  kbuildsycoca6 --noincremental >/dev/null 2>&1 || true
  echo "Removed Meta+Shift+P shortcut."
}

case "${1:-toggle}" in
  toggle) cmd_toggle ;;
  show|none) set_hiding "none"; echo "Panel hiding: none" ;;
  hide|autohide) set_hiding "autohide"; echo "Panel hiding: autohide" ;;
  status) echo "Panel hiding: $(cat "$STATE_FILE" 2>/dev/null || echo none)" ;;
  install-shortcut) cmd_install_shortcut ;;
  remove-shortcut) cmd_remove_shortcut ;;
  *) echo "Usage: $(basename "$0") {toggle|show|hide|status|install-shortcut|remove-shortcut}" >&2; exit 1 ;;
esac
