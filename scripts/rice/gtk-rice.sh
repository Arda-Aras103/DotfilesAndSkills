#!/usr/bin/env bash
set -euo pipefail

echo "[1/4] Installing adw-gtk3-theme (Fedora + Flatpak)..."
sudo dnf install -y adw-gtk3-theme
if command -v flatpak >/dev/null 2>&1; then
  flatpak install -y --noninteractive flathub org.gtk.Gtk3theme.adw-gtk3-dark || true
fi

echo "[2/4] Configuring GTK dark theme and KDE gtkTheme sync..."
if command -v gsettings >/dev/null 2>&1; then
  gsettings set org.gnome.desktop.interface gtk-theme "adw-gtk3-dark" || true
  gsettings set org.gnome.desktop.interface color-scheme "prefer-dark" || true
fi
if command -v kwriteconfig6 >/dev/null 2>&1; then
  kwriteconfig6 --file kdeglobals --group General --key gtkTheme "adw-gtk3-dark" || true
fi

echo "[3/4] Writing GTK3 & GTK4 Tokyo Night color overrides and settings.ini..."
for ver in gtk-3.0 gtk-4.0; do
  DIR="$HOME/.config/$ver"
  mkdir -p "$DIR"
  if [[ -f "$DIR/gtk.css" && ! -f "$DIR/gtk.css.rice.bak" ]]; then
    cp -f "$DIR/gtk.css" "$DIR/gtk.css.rice.bak"
  fi
  cat <<'EOF' > "$DIR/gtk.css"
@define-color accent_color #7aa2f7;
@define-color accent_bg_color #7aa2f7;
@define-color accent_fg_color #1a1b26;
@define-color destructive_color #f7768e;
@define-color destructive_bg_color #f7768e;
@define-color destructive_fg_color #16161e;
@define-color window_bg_color #1a1b26;
@define-color window_fg_color #c0caf5;
@define-color view_bg_color #1a1b26;
@define-color view_fg_color #c0caf5;
@define-color headerbar_bg_color #16161e;
@define-color headerbar_fg_color #c0caf5;
@define-color card_bg_color #24283b;
@define-color card_fg_color #c0caf5;
@define-color popover_bg_color #16161e;
@define-color popover_fg_color #c0caf5;
@define-color sidebar_bg_color #16161e;
@define-color sidebar_fg_color #c0caf5;
@define-color dialog_bg_color #16161e;
@define-color dialog_fg_color #c0caf5;
@define-color shade_color rgba(0, 0, 0, 0.36);
EOF

  if [[ -f "$DIR/settings.ini" && ! -f "$DIR/settings.ini.rice.bak" ]]; then
    cp -f "$DIR/settings.ini" "$DIR/settings.ini.rice.bak"
  fi
  python3 - "$DIR/settings.ini" <<'PY'
import sys
from pathlib import Path

ini_path = Path(sys.argv[1])
updates = {
    "gtk-application-prefer-dark-theme": "1",
    "gtk-theme-name": "adw-gtk3-dark",
}
lines = ini_path.read_text(encoding="utf-8").splitlines() if ini_path.exists() else []
out = []
seen = set()
in_settings = False
found_settings = False

for line in lines:
    stripped = line.strip()
    if stripped.startswith("[") and stripped.endswith("]"):
        if in_settings:
            for k, v in updates.items():
                if k not in seen:
                    out.append(f"{k}={v}")
                    seen.add(k)
        in_settings = stripped == "[Settings]"
        if in_settings:
            found_settings = True
        out.append(line)
        continue
    if in_settings and "=" in line and not stripped.startswith(("#", ";")):
        key = line.split("=", 1)[0].strip()
        if key in updates:
            out.append(f"{key}={updates[key]}")
            seen.add(key)
            continue
    out.append(line)

if not found_settings:
    if out and out[-1].strip():
        out.append("")
    out.append("[Settings]")
if in_settings or not found_settings:
    for k, v in updates.items():
        if k not in seen:
            out.append(f"{k}={v}")

ini_path.write_text("\n".join(out) + "\n", encoding="utf-8")
PY
done

echo "[4/4] Granting Flatpak apps GTK theme access..."
if command -v flatpak >/dev/null 2>&1; then
  flatpak override --user --env=GTK_THEME=adw-gtk3-dark
  flatpak override --user --filesystem=xdg-config/gtk-3.0:ro
  flatpak override --user --filesystem=xdg-config/gtk-4.0:ro
fi

echo "Done. Restart open GTK/Flatpak apps to apply Tokyo Night dark theme."
