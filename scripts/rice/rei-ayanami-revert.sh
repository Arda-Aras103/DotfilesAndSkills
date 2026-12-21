#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

echo "[1/16] Restoring KDE Plasma 6 color scheme (TokyoNight)..."
if [[ -f "$REPO_ROOT/configs/kde/TokyoNight.colors" ]]; then
  mkdir -p "$HOME/.local/share/color-schemes"
  cp -f "$REPO_ROOT/configs/kde/TokyoNight.colors" "$HOME/.local/share/color-schemes/TokyoNight.colors"
fi
plasma-apply-colorscheme TokyoNight || true
if [[ ! -f "$HOME/.local/share/icons/Bibata-Tokyo-Night/cursors/default" && -d "$HOME/.local/share/icons/Bibata-Modern-Ice/cursors" ]]; then
  python3 "$SCRIPT_DIR/build-cursors.py" --base "$HOME/.local/share/icons/Bibata-Modern-Ice" --out-dir "$HOME/.local/share/icons" || true
fi
if [[ -d "$HOME/.local/share/icons/Bibata-Tokyo-Night/cursors" && -f "$SCRIPT_DIR/apply-cursor-theme.sh" ]]; then
  bash "$SCRIPT_DIR/apply-cursor-theme.sh" "Bibata-Tokyo-Night" 24 || true
fi

echo "[2/16] Restoring previous wallpaper..."
PREV_WP_FILE="$HOME/.config/rei-ayanami-prev-wallpaper.txt"
DEFAULT_TOKYO_WP="/home/ardaaras/Pictures/Wallpapers/Static/Bana Ne Kadar Gurur Duyduğunu Söyle!-00:11:51.983-01.png"
TARGET_WP=""
if [[ -f "$PREV_WP_FILE" ]]; then
  TARGET_WP=$(cat "$PREV_WP_FILE" || true)
  rm -f "$PREV_WP_FILE"
fi
if [[ -z "$TARGET_WP" || ! -f "$TARGET_WP" ]]; then
  TARGET_WP="$DEFAULT_TOKYO_WP"
fi
if [[ -f "$TARGET_WP" ]] && command -v plasma-apply-wallpaperimage >/dev/null 2>&1; then
  plasma-apply-wallpaperimage "$TARGET_WP" || true
fi

echo "[3/16] Restoring KDE Lock Screen config..."
LOCK_CFG="$HOME/.config/kscreenlockerrc"
if [[ -f "$LOCK_CFG.rei.bak" ]]; then
  mv -f "$LOCK_CFG.rei.bak" "$LOCK_CFG"
elif command -v kwriteconfig6 >/dev/null 2>&1 && [[ -f "$HOME/.local/share/wallpapers/cyber-lockscreen.png" ]]; then
  kwriteconfig6 --file kscreenlockerrc --group Greeter --key WallpaperPlugin "org.kde.image" || true
  kwriteconfig6 --file kscreenlockerrc --group Greeter --group Wallpaper --group org.kde.image --group General --key Image "file://$HOME/.local/share/wallpapers/cyber-lockscreen.png" || true
  kwriteconfig6 --file kscreenlockerrc --group Greeter --group Wallpaper --group org.kde.image --group General --key PreviewImage "file://$HOME/.local/share/wallpapers/cyber-lockscreen.png" || true
fi

echo "[4/16] Restoring Panel Colorizer preset (TokyoNight)..."
TOKYO_PRESET="$HOME/.config/panel-colorizer/presets/TokyoNight"
if [[ -d "$TOKYO_PRESET" ]]; then
  dbus-send --session --type=signal /preset luisbocanegra.panel.colorizer.all.preset string:"$TOKYO_PRESET" || true
fi

echo "[5/16] Restoring GTK3 & GTK4 Tokyo Night overrides..."
for ver in gtk-3.0 gtk-4.0; do
  DIR="$HOME/.config/$ver"
  if [[ -f "$DIR/gtk.css.rei.bak" ]]; then
    mv -f "$DIR/gtk.css.rei.bak" "$DIR/gtk.css"
  fi
done

echo "[6/16] Restoring Kitty Tokyo Night config..."
if [[ -f "$HOME/.config/kitty/kitty.conf.rei.bak" ]]; then
  mv -f "$HOME/.config/kitty/kitty.conf.rei.bak" "$HOME/.config/kitty/kitty.conf"
elif [[ -f "$HOME/.config/kitty/kitty.conf" ]]; then
  sed -i 's|^include rei-ayanami.conf$|include tokyo-night.conf|' "$HOME/.config/kitty/kitty.conf"
fi
rm -f "$HOME/.config/kitty/rei-ayanami.conf"
pkill -USR1 -x kitty 2>/dev/null || true

echo "[7/16] Restoring Starship & btop++ configs..."
if [[ -f "$HOME/.config/starship.toml.rei.bak" ]]; then
  mv -f "$HOME/.config/starship.toml.rei.bak" "$HOME/.config/starship.toml"
elif [[ -f "$REPO_ROOT/configs/starship/starship.toml" ]]; then
  cp -f "$REPO_ROOT/configs/starship/starship.toml" "$HOME/.config/starship.toml"
fi

if [[ -f "$HOME/.config/btop/btop.conf.rei.bak" ]]; then
  mv -f "$HOME/.config/btop/btop.conf.rei.bak" "$HOME/.config/btop/btop.conf"
elif [[ -f "$HOME/.config/btop/btop.conf" ]]; then
  sed -i 's|^color_theme = "rei-ayanami"|color_theme = "tokyo-night"|' "$HOME/.config/btop/btop.conf"
fi
rm -f "$HOME/.config/btop/themes/rei-ayanami.theme"

echo "[8/16] Restoring Fastfetch Tokyo Night setup..."
if [[ -f "$HOME/.config/fastfetch/config.jsonc.rei.bak" ]]; then
  mv -f "$HOME/.config/fastfetch/config.jsonc.rei.bak" "$HOME/.config/fastfetch/config.jsonc"
elif [[ -f "$REPO_ROOT/configs/fastfetch/config.jsonc" ]]; then
  cp -f "$REPO_ROOT/configs/fastfetch/config.jsonc" "$HOME/.config/fastfetch/config.jsonc"
fi
if [[ -f "$HOME/.config/fastfetch/fastfetch-rotate.sh.rei.bak" ]]; then
  mv -f "$HOME/.config/fastfetch/fastfetch-rotate.sh.rei.bak" "$HOME/.config/fastfetch/fastfetch-rotate.sh"
  chmod +x "$HOME/.config/fastfetch/fastfetch-rotate.sh"
elif [[ -f "$REPO_ROOT/configs/fastfetch/fastfetch-rotate.sh" ]]; then
  cp -f "$REPO_ROOT/configs/fastfetch/fastfetch-rotate.sh" "$HOME/.config/fastfetch/fastfetch-rotate.sh"
  chmod +x "$HOME/.config/fastfetch/fastfetch-rotate.sh"
fi

echo "[9/16] Restoring Zed Tokyo Night overrides..."
ZED_CFG="$HOME/.config/zed/settings.json"
if [[ -f "$ZED_CFG.rei.bak" ]]; then
  mv -f "$ZED_CFG.rei.bak" "$ZED_CFG"
elif [[ -x "$SCRIPT_DIR/zed-rice.sh" ]]; then
  bash "$SCRIPT_DIR/zed-rice.sh" >/dev/null 2>&1 || true
fi

echo "[10/16] Restoring Zen Browser Tokyo Night theme..."
if [[ -x "$SCRIPT_DIR/zen-rice.sh" ]]; then
  bash "$SCRIPT_DIR/zen-rice.sh" >/dev/null 2>&1 || true
fi

echo "[11/16] Restoring Obsidian Tokyo Night CSS snippet..."
python3 - "$REPO_ROOT/notes" <<'PY'
import json, os, sys

default_vault = sys.argv[1]
vaults = set()
if os.path.isdir(default_vault):
    vaults.add(os.path.abspath(default_vault))
for p in (
    os.path.expanduser("~/.var/app/md.obsidian.Obsidian/config/obsidian/obsidian.json"),
    os.path.expanduser("~/.config/obsidian/obsidian.json"),
):
    if os.path.isfile(p):
        try:
            for v in json.load(open(p, encoding="utf-8")).get("vaults", {}).values():
                vp = v.get("path")
                if vp and os.path.isdir(vp):
                    vaults.add(os.path.abspath(vp))
        except Exception:
            pass

for vp in sorted(vaults):
    app_cfg = os.path.join(vp, ".obsidian", "appearance.json")
    if not os.path.isfile(app_cfg):
        continue
    try:
        cfg = json.load(open(app_cfg, encoding="utf-8"))
    except Exception:
        continue
    cfg["accentColor"] = "#7aa2f7"
    snippets = [s for s in cfg.get("enabledCssSnippets", []) if s != "rei-ayanami"]
    if "tokyo-night" not in snippets:
        snippets.append("tokyo-night")
    cfg["enabledCssSnippets"] = snippets
    with open(app_cfg, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
        f.write("\n")
PY

echo "[12/16] Swapping desktop widgets (MAGI clock & sysmon -> cyberclock)..."
MAGI_RM_JS="
desktops().forEach(function(d) {
  if (d.screen < 0) return;
  var hasCyber = false;
  d.widgets().forEach(function(w) {
    if (w.type === 'org.kde.plasma.magiclock' || w.type === 'org.kde.plasma.magisys') {
      w.remove();
    } else if (w.type === 'org.kde.plasma.cyberclock') {
      hasCyber = true;
    }
  });
  if (!hasCyber) {
    var g = screenGeometry(d.screen);
    var cw = 1248, ch = 304;
    var cx = (g && g.width > cw) ? Math.floor((g.width - cw) / 2) : 352;
    d.addWidget('org.kde.plasma.cyberclock', cx, 32, cw, ch);
  }
});
"
dbus-send --session --type=method_call --dest=org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell.evaluateScript "string:$MAGI_RM_JS" >/dev/null 2>&1 || true

echo "[13/16] Restoring default Kickoff launcher icon..."
KICKOFF_RM_JS="
panels().forEach(function(p) {
  p.widgets().forEach(function(w) {
    if (w.type === 'org.kde.plasma.kickoff') {
      w.currentConfigGroup = ['General'];
      w.writeConfig('icon', 'start-here-kde-symbolic');
    }
  });
});
"
dbus-send --session --type=method_call --dest=org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell.evaluateScript "string:$KICKOFF_RM_JS" >/dev/null 2>&1 || true

echo "[14/16] Restoring Yazi Tokyo Night theme..."
if [[ -f "$HOME/.config/yazi/theme.toml.rei.bak" ]]; then
  mv -f "$HOME/.config/yazi/theme.toml.rei.bak" "$HOME/.config/yazi/theme.toml"
fi

echo "[15/16] Restoring Heroic Games Launcher Tokyo Night theme..."
python3 - <<'PY'
import json, pathlib

for hdir in (
    pathlib.Path.home() / ".var/app/com.heroicgameslauncher.hgl/config/heroic",
    pathlib.Path.home() / ".config/heroic",
):
    store_path = hdir / "store/config.json"
    if store_path.is_file():
        data = json.loads(store_path.read_text(encoding="utf-8"))
        data["theme"] = "tokyo-night.css"
        store_path.write_text(json.dumps(data, indent="\t") + "\n", encoding="utf-8")
PY

echo "[16/16] Restoring Steam (Adwaita-for-Steam) Tokyo Night theme..."
ADWAITA_CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/adwaita-for-steam"
STEAM_DIRS=()
[[ -d "$HOME/.local/share/Steam/steamui" ]] && STEAM_DIRS+=("$HOME/.local/share/Steam")
[[ -d "$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamui" ]] && STEAM_DIRS+=("$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam")
if [[ ${#STEAM_DIRS[@]} -gt 0 && -f "$ADWAITA_CACHE/install.py" ]]; then
  (
    cd "$ADWAITA_CACHE"
    python3 install.py \
      -t "${STEAM_DIRS[@]}" \
      -c tokyo-night \
      -a '#7aa2f7' \
      -s dark \
      --windowcontrols-theme breeze \
      --windowcontrols-layout kde \
      -e general/cursor-pointer \
      --custom-css "$REPO_ROOT/configs/steam/tokyo-night-custom.css" >/dev/null 2>&1 || true
  )
fi

command -v notify-send >/dev/null 2>&1 && notify-send -t 2500 "Theme Reverted" "Tokyo Night restored." || true
echo "Done! Reverted cleanly back to Tokyo Night."
