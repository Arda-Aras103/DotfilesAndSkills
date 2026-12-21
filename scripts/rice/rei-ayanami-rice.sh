#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

echo "[1/16] Applying KDE Plasma 6 color scheme (ReiAyanami)..."
mkdir -p "$HOME/.local/share/color-schemes"
cp -f "$REPO_ROOT/configs/kde/ReiAyanami.colors" "$HOME/.local/share/color-schemes/ReiAyanami.colors"
plasma-apply-colorscheme ReiAyanami || true
if [[ ! -f "$HOME/.local/share/icons/Bibata-Rei-Ayanami/cursors/default" && -d "$HOME/.local/share/icons/Bibata-Modern-Ice/cursors" ]]; then
  python3 "$SCRIPT_DIR/build-cursors.py" --base "$HOME/.local/share/icons/Bibata-Modern-Ice" --out-dir "$HOME/.local/share/icons" || true
fi
if [[ -d "$HOME/.local/share/icons/Bibata-Rei-Ayanami/cursors" && -f "$SCRIPT_DIR/apply-cursor-theme.sh" ]]; then
  bash "$SCRIPT_DIR/apply-cursor-theme.sh" "Bibata-Rei-Ayanami" 24 || true
fi

echo "[2/16] Applying authentic 4K Rei Ayanami wallpaper..."
WP_DIR="$HOME/Pictures/Wallpapers/Static"
WP_DST="$WP_DIR/ReiAyanami-Crimson.png"
WP_ALT="$WP_DIR/ReiAyanami-IceDark.png"
PREV_WP_FILE="$HOME/.config/rei-ayanami-prev-wallpaper.txt"
mkdir -p "$WP_DIR" "$HOME/.config"
cp -f "$REPO_ROOT/configs/rei-ayanami/rei-crimson-wallpaper.png" "$WP_DST"
if [[ -f "$REPO_ROOT/configs/rei-ayanami/rei-ice-dark-wallpaper.png" ]]; then
  cp -f "$REPO_ROOT/configs/rei-ayanami/rei-ice-dark-wallpaper.png" "$WP_ALT"
fi

if [[ ! -f "$PREV_WP_FILE" && -f "$HOME/.config/plasma-org.kde.plasma.desktop-appletsrc" ]]; then
  CURR_WP=$(grep -m1 '^Image=' "$HOME/.config/plasma-org.kde.plasma.desktop-appletsrc" | cut -d= -f2- | sed 's|^file://||' || true)
  if [[ -n "$CURR_WP" && "$CURR_WP" != "$WP_DST" && "$CURR_WP" != "$WP_ALT" ]]; then
    printf '%s\n' "$CURR_WP" > "$PREV_WP_FILE"
  fi
fi
if command -v plasma-apply-wallpaperimage >/dev/null 2>&1; then
  plasma-apply-wallpaperimage "$WP_DST" || true
fi

echo "[3/16] Applying Rei Ayanami KDE Lock Screen wallpaper..."
LOCK_CFG="$HOME/.config/kscreenlockerrc"
if [[ -f "$LOCK_CFG" && ! -f "$LOCK_CFG.rei.bak" ]]; then
  cp -f "$LOCK_CFG" "$LOCK_CFG.rei.bak"
fi
if command -v kwriteconfig6 >/dev/null 2>&1; then
  kwriteconfig6 --file kscreenlockerrc --group Greeter --key WallpaperPlugin "org.kde.image" || true
  kwriteconfig6 --file kscreenlockerrc --group Greeter --group Wallpaper --group org.kde.image --group General --key Image "file://$WP_DST" || true
  kwriteconfig6 --file kscreenlockerrc --group Greeter --group Wallpaper --group org.kde.image --group General --key PreviewImage "file://$WP_DST" || true
fi

echo "[4/16] Creating & applying Panel Colorizer preset (ReiAyanami)..."
PRESET_DIR="$HOME/.config/panel-colorizer/presets/ReiAyanami"
BASE_JSON="$HOME/.config/panel-colorizer/presets/TokyoNight/settings.json"
if [[ ! -f "$BASE_JSON" ]]; then
  BASE_JSON=$(find "$HOME/.local/share/plasma/plasmoids/luisbocanegra.panel.colorizer" /usr/share/plasma/plasmoids/luisbocanegra.panel.colorizer -type f -name "settings.json" 2>/dev/null | grep -Ei 'island|pill|waybar|float|blur' | head -n1 || true)
fi
if [[ -n "$BASE_JSON" && -f "$BASE_JSON" ]]; then
  mkdir -p "$PRESET_DIR"
  cp -f "$BASE_JSON" "$PRESET_DIR/settings.json"
  python3 - "$PRESET_DIR/settings.json" <<'PY'
import json, sys

path = sys.argv[1]
with open(path, "r", encoding="utf-8") as f:
    data = json.load(f)

def patch_section(obj, bg="#0a0e16", border="#385173", fg="#e6edf7"):
    if not isinstance(obj, dict):
        return
    if "nativePanelBackground" in obj and isinstance(obj["nativePanelBackground"], dict):
        obj["nativePanelBackground"]["enabled"] = False
        if "opacity" in obj["nativePanelBackground"]:
            obj["nativePanelBackground"]["opacity"] = 0
    for key in ("widgets", "panel"):
        sec = obj.get(key)
        if not isinstance(sec, dict):
            continue
        norm = sec.get("normal") if isinstance(sec.get("normal"), dict) else sec
        if not isinstance(norm, dict):
            continue
        if "enabled" in norm:
            norm["enabled"] = (key == "widgets")
        if "backgroundColor" in norm and isinstance(norm["backgroundColor"], dict):
            bc = norm["backgroundColor"]
            bc["enabled"] = (key == "widgets")
            if "alpha" in bc:
                bc["alpha"] = 0.90 if key == "widgets" else 0.0
            if "custom" in bc:
                bc["custom"] = bg
            if "sourceType" in bc:
                bc["sourceType"] = 1
        if "foregroundColor" in norm and isinstance(norm["foregroundColor"], dict):
            fc = norm["foregroundColor"]
            fc["enabled"] = (key == "widgets")
            if "alpha" in fc:
                fc["alpha"] = 1.0
            if "custom" in fc:
                fc["custom"] = fg
            if "sourceType" in fc:
                fc["sourceType"] = 1
        if "border" in norm and isinstance(norm["border"], dict):
            bd = norm["border"]
            bd["enabled"] = (key == "widgets")
            if "width" in bd:
                bd["width"] = 1
            if isinstance(bd.get("color"), dict):
                bd["color"]["enabled"] = True
                if "alpha" in bd["color"]:
                    bd["color"]["alpha"] = 0.92
                if "custom" in bd["color"]:
                    bd["color"]["custom"] = border
                if "sourceType" in bd["color"]:
                    bd["color"]["sourceType"] = 1
        if key == "widgets" and "radius" in norm and isinstance(norm["radius"], dict):
            norm["radius"]["enabled"] = True
            if "corner" in norm["radius"] and isinstance(norm["radius"]["corner"], dict):
                for c in norm["radius"]["corner"]:
                    norm["radius"]["corner"][c] = 10

if "globalSettings" in data and isinstance(data["globalSettings"], dict):
    patch_section(data["globalSettings"])
else:
    patch_section(data)

with open(path, "w", encoding="utf-8") as f:
    json.dump(data, f, indent=2)
PY
  dbus-send --session --type=signal /preset luisbocanegra.panel.colorizer.all.preset string:"$PRESET_DIR" || true
fi

echo "[5/16] Applying GTK3 & GTK4 Rei Ice Dark overrides..."
for ver in gtk-3.0 gtk-4.0; do
  DIR="$HOME/.config/$ver"
  mkdir -p "$DIR"
  if [[ -f "$DIR/gtk.css" && ! -f "$DIR/gtk.css.rei.bak" ]]; then
    cp -f "$DIR/gtk.css" "$DIR/gtk.css.rei.bak"
  fi
  cat <<'EOF' > "$DIR/gtk.css"
@define-color accent_color #88c9f2;
@define-color accent_bg_color #88c9f2;
@define-color accent_fg_color #0d111a;
@define-color destructive_color #e03e52;
@define-color destructive_bg_color #e03e52;
@define-color destructive_fg_color #f4f8ff;
@define-color window_bg_color #0d111a;
@define-color window_fg_color #e6edf7;
@define-color view_bg_color #0d111a;
@define-color view_fg_color #e6edf7;
@define-color headerbar_bg_color #0a0e16;
@define-color headerbar_fg_color #e6edf7;
@define-color card_bg_color #151c2c;
@define-color card_fg_color #e6edf7;
@define-color popover_bg_color #0a0e16;
@define-color popover_fg_color #e6edf7;
@define-color sidebar_bg_color #0a0e16;
@define-color sidebar_fg_color #e6edf7;
@define-color dialog_bg_color #0a0e16;
@define-color dialog_fg_color #e6edf7;
@define-color shade_color rgba(0, 0, 0, 0.42);
EOF
done

echo "[6/16] Applying Kitty Rei Ayanami theme..."
mkdir -p "$HOME/.config/kitty"
cp -f "$REPO_ROOT/configs/kitty/rei-ayanami.conf" "$HOME/.config/kitty/rei-ayanami.conf"
touch "$HOME/.config/kitty/kitty.conf"
if [[ ! -f "$HOME/.config/kitty/kitty.conf.rei.bak" ]]; then
  cp -f "$HOME/.config/kitty/kitty.conf" "$HOME/.config/kitty/kitty.conf.rei.bak"
fi
python3 - "$HOME/.config/kitty/kitty.conf" <<'PY'
import sys
from pathlib import Path
p = Path(sys.argv[1])
lines = [l for l in p.read_text(encoding="utf-8").splitlines() if l.strip() not in ("include tokyo-night.conf", "include rei-ayanami.conf")]
lines.append("include rei-ayanami.conf")
p.write_text("\n".join(lines).lstrip("\n") + "\n", encoding="utf-8")
PY
pkill -USR1 -x kitty 2>/dev/null || true

echo "[7/16] Applying Starship prompt & btop++ theme..."
mkdir -p "$HOME/.config"
if [[ -f "$HOME/.config/starship.toml" && ! -f "$HOME/.config/starship.toml.rei.bak" ]]; then
  cp -f "$HOME/.config/starship.toml" "$HOME/.config/starship.toml.rei.bak"
fi
cp -f "$REPO_ROOT/configs/starship/starship-rei.toml" "$HOME/.config/starship.toml"

mkdir -p "$HOME/.config/btop/themes"
cp -f "$REPO_ROOT/configs/btop/rei-ayanami.theme" "$HOME/.config/btop/themes/rei-ayanami.theme"
if [[ -f "$HOME/.config/btop/btop.conf" ]]; then
  if [[ ! -f "$HOME/.config/btop/btop.conf.rei.bak" ]]; then
    cp -f "$HOME/.config/btop/btop.conf" "$HOME/.config/btop/btop.conf.rei.bak"
  fi
  sed -i 's|^color_theme = .*|color_theme = "rei-ayanami"|' "$HOME/.config/btop/btop.conf"
fi

echo "[8/16] Applying Fastfetch Rei Ayanami config & artwork..."
mkdir -p "$HOME/.config/fastfetch/logos"
if [[ -f "$HOME/.config/fastfetch/config.jsonc" && ! -f "$HOME/.config/fastfetch/config.jsonc.rei.bak" ]]; then
  cp -f "$HOME/.config/fastfetch/config.jsonc" "$HOME/.config/fastfetch/config.jsonc.rei.bak"
fi
cp -f "$REPO_ROOT/configs/fastfetch/config-rei.jsonc" "$HOME/.config/fastfetch/config.jsonc"
cp -f "$REPO_ROOT/configs/fastfetch/logos/rei-ayanami.png" "$HOME/.config/fastfetch/logos/rei-ayanami.png"

if [[ -f "$HOME/.config/fastfetch/fastfetch-rotate.sh" && ! -f "$HOME/.config/fastfetch/fastfetch-rotate.sh.rei.bak" ]]; then
  cp -f "$HOME/.config/fastfetch/fastfetch-rotate.sh" "$HOME/.config/fastfetch/fastfetch-rotate.sh.rei.bak"
fi
cat <<'EOF' > "$HOME/.config/fastfetch/fastfetch-rotate.sh"
#!/usr/bin/env bash
set -euo pipefail
exec /usr/bin/fastfetch --config "$HOME/.config/fastfetch/config.jsonc" "$@"
EOF
chmod +x "$HOME/.config/fastfetch/fastfetch-rotate.sh"

echo "[9/16] Applying Zed Rei Ice Dark overrides..."
ZED_CFG="$HOME/.config/zed/settings.json"
if [[ -d "$HOME/.config/zed" || -f "$ZED_CFG" ]]; then
  mkdir -p "$HOME/.config/zed"
  if [[ -f "$ZED_CFG" && ! -f "$ZED_CFG.rei.bak" ]]; then
    cp -f "$ZED_CFG" "$ZED_CFG.rei.bak"
  fi
  python3 - "$ZED_CFG" <<'PY'
import json, os, re, sys

path = sys.argv[1]
def strip_jsonc(text):
    out, i, n, in_str, esc = [], 0, len(text), False, False
    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if esc: esc = False
            elif ch == "\\": esc = True
            elif ch == '"': in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True; out.append(ch); i += 1
        elif ch == "/" and i + 1 < n and text[i + 1] == "/":
            i += 2
            while i < n and text[i] != "\n": i += 1
        elif ch == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"): i += 1
            i += 2
        else:
            out.append(ch); i += 1
    return re.sub(r",(\s*[}\]])", r"\1", "".join(out))

data = {}
if os.path.exists(path):
    raw = open(path, "r", encoding="utf-8").read().strip()
    if raw:
        data = json.loads(strip_jsonc(raw))

overrides = data.get("experimental.theme_overrides", {})
if not isinstance(overrides, dict):
    overrides = {}
overrides.update({
    "background": "#0d111a",
    "surface.background": "#0a0e16",
    "elevated_surface.background": "#0a0e16",
    "title_bar.background": "#0a0e16",
    "tab_bar.background": "#0a0e16",
    "tab.active_background": "#0d111a",
    "tab.inactive_background": "#0a0e16",
    "toolbar.background": "#0d111a",
    "status_bar.background": "#0a0e16",
    "panel.background": "#0a0e16",
    "editor.background": "#0d111a",
    "editor.gutter.background": "#0d111a",
    "editor.active_line.background": "#151c2c",
    "element.hover": "#151c2c",
    "element.selected": "#1e334f",
    "border": "#26354d",
    "border.variant": "#26354d",
    "text": "#e6edf7",
    "text.muted": "#637794",
    "text.accent": "#88c9f2",
})
data["experimental.theme_overrides"] = overrides
with open(path, "w", encoding="utf-8") as f:
    json.dump(data, f, indent=2)
    f.write("\n")
PY
fi

echo "[10/16] Applying Zen Browser Rei Ice Dark theme..."
PROFILES=$(python3 - <<'PY'
import configparser, os
bases = [
    os.path.expanduser("~/.zen"),
    os.path.expanduser("~/.var/app/app.zen_browser.zen/.zen"),
    os.path.expanduser("~/.var/app/io.github.zen_browser.zen/.zen"),
]
found = []
for base in bases:
    ini = os.path.join(base, "profiles.ini")
    if not os.path.isfile(ini):
        continue
    cfg = configparser.ConfigParser(interpolation=None, strict=False)
    cfg.optionxform = str
    cfg.read(ini, encoding="utf-8")
    for sec in cfg.sections():
        if not sec.startswith("Profile"):
            continue
        p = cfg.get(sec, "Path", fallback="").strip()
        if not p:
            continue
        is_rel = cfg.get(sec, "IsRelative", fallback="1").strip() == "1"
        full = os.path.join(base, p) if is_rel else os.path.expanduser(p)
        if os.path.isdir(full) and full not in found:
            found.append(full)
for p in found:
    print(p)
PY
)
if [[ -n "$PROFILES" ]]; then
  while IFS= read -r prof; do
    [[ -n "$prof" ]] || continue
    USER_JS="$prof/user.js"
    touch "$USER_JS"
    python3 - "$USER_JS" <<'PY'
import re, sys
from pathlib import Path
p = Path(sys.argv[1])
txt = p.read_text(encoding="utf-8")
txt = re.sub(r"\n*// >>> rice-zen >>>.*?// <<< rice-zen <<<\n*", "\n", txt, flags=re.S).rstrip()
block = """// >>> rice-zen >>>
user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);
user_pref("zen.theme.accent-color", "#88c9f2");
user_pref("toolkit.telemetry.enabled", false);
user_pref("datareporting.healthreport.uploadEnabled", false);
user_pref("browser.newtabpage.activity-stream.feeds.telemetry", false);
user_pref("extensions.pocket.enabled", false);
user_pref("gfx.webrender.all", true);
user_pref("media.ffmpeg.vaapi.enabled", true);
user_pref("widget.wayland.fractional-scale.enabled", true);
// <<< rice-zen <<<"""
p.write_text((txt + "\n\n" + block + "\n") if txt else (block + "\n"), encoding="utf-8")
PY
    mkdir -p "$prof/chrome"
    for pair in "userChrome.css:$REPO_ROOT/configs/zen/userChrome-rei.css" "userContent.css:$REPO_ROOT/configs/zen/userContent-rei.css"; do
      name="${pair%%:*}"
      src="${pair#*:}"
      dst="$prof/chrome/$name"
      touch "$dst"
      python3 - "$dst" "$src" <<'PY'
import re, sys
from pathlib import Path
dst, src = Path(sys.argv[1]), Path(sys.argv[2])
txt = dst.read_text(encoding="utf-8")
txt = re.sub(r"\n*/\* >>> rice-zen >>> \*/.*?/\* <<< rice-zen <<< \*/\n*", "\n", txt, flags=re.S).rstrip()
block = "/* >>> rice-zen >>> */\n" + src.read_text(encoding="utf-8").strip() + "\n/* <<< rice-zen <<< */"
dst.write_text((txt + "\n\n" + block + "\n") if txt else (block + "\n"), encoding="utf-8")
PY
    done
  done <<< "$PROFILES"
fi

echo "[11/16] Applying Obsidian Rei Ice Dark CSS snippet..."
python3 - "$REPO_ROOT/configs/obsidian/rei-ayanami.css" "$REPO_ROOT/notes" <<'PY'
import json, os, shutil, sys

css_src, default_vault = sys.argv[1], sys.argv[2]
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
    obs_dir = os.path.join(vp, ".obsidian")
    if not os.path.isdir(obs_dir):
        continue
    snip_dir = os.path.join(obs_dir, "snippets")
    os.makedirs(snip_dir, exist_ok=True)
    shutil.copy2(css_src, os.path.join(snip_dir, "rei-ayanami.css"))
    app_cfg = os.path.join(obs_dir, "appearance.json")
    cfg = {}
    if os.path.isfile(app_cfg):
        try:
            cfg = json.load(open(app_cfg, encoding="utf-8"))
        except Exception:
            cfg = {}
    cfg["accentColor"] = "#88c9f2"
    snippets = [s for s in cfg.get("enabledCssSnippets", []) if s != "tokyo-night"]
    if "rei-ayanami" not in snippets:
        snippets.append("rei-ayanami")
    cfg["enabledCssSnippets"] = snippets
    with open(app_cfg, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
        f.write("\n")
PY

echo "[12/16] Swapping desktop widgets (cyberclock -> TOKYO-3 MAGI clock + MAGI sysmon)..."
MAGI_SRC="$REPO_ROOT/configs/kde/magi-clock-plasmoid"
MAGI_SYS_SRC="$REPO_ROOT/configs/kde/magi-sysmon-plasmoid"
if command -v kpackagetool6 >/dev/null 2>&1; then
  if [[ -d "$MAGI_SRC" ]] && ! kpackagetool6 --type Plasma/Applet --show org.kde.plasma.magiclock >/dev/null 2>&1; then
    kpackagetool6 --type Plasma/Applet --install "$MAGI_SRC" >/dev/null 2>&1 || true
  fi
  if [[ -d "$MAGI_SYS_SRC" ]] && ! kpackagetool6 --type Plasma/Applet --show org.kde.plasma.magisys >/dev/null 2>&1; then
    kpackagetool6 --type Plasma/Applet --install "$MAGI_SYS_SRC" >/dev/null 2>&1 || true
  fi
  MAGI_JS="
  desktops().forEach(function(d) {
    if (d.screen < 0) return;
    var g = screenGeometry(d.screen);
    var sw = (g && g.width > 0) ? g.width : 1920;
    var hasMagi = false;
    var hasSys = false;
    d.widgets().forEach(function(w) {
      if (w.type === 'org.kde.plasma.cyberclock') {
        w.remove();
      } else if (w.type === 'org.kde.plasma.magiclock') {
        hasMagi = true;
      } else if (w.type === 'org.kde.plasma.magisys') {
        hasSys = true;
      }
    });
    if (!hasMagi) {
      d.addWidget('org.kde.plasma.magiclock', 48, 68, 440, 190);
    }
    if (!hasSys) {
      d.addWidget('org.kde.plasma.magisys', Math.max(0, sw - 408), 68, 360, 190);
    }
  });
  "
  dbus-send --session --type=method_call --dest=org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell.evaluateScript "string:$MAGI_JS" >/dev/null 2>&1 || true
fi

echo "[13/16] Setting minimalist NERV Kickoff launcher icon..."
mkdir -p "$HOME/.local/share/icons"
NERV_ICON="$HOME/.local/share/icons/nerv-rei.svg"
cp -f "$REPO_ROOT/configs/rei-ayanami/nerv-rei.svg" "$NERV_ICON"
KICKOFF_JS="
panels().forEach(function(p) {
  p.widgets().forEach(function(w) {
    if (w.type === 'org.kde.plasma.kickoff') {
      w.currentConfigGroup = ['General'];
      w.writeConfig('icon', '$NERV_ICON');
    }
  });
});
"
dbus-send --session --type=method_call --dest=org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell.evaluateScript "string:$KICKOFF_JS" >/dev/null 2>&1 || true

echo "[14/16] Applying Yazi Rei Ice Dark theme..."
if [[ -d "$HOME/.config/yazi" ]]; then
  if [[ -f "$HOME/.config/yazi/theme.toml" && ! -f "$HOME/.config/yazi/theme.toml.rei.bak" ]]; then
    cp -f "$HOME/.config/yazi/theme.toml" "$HOME/.config/yazi/theme.toml.rei.bak"
  fi
  cp -f "$REPO_ROOT/configs/yazi/rei-ayanami.toml" "$HOME/.config/yazi/theme.toml"
fi

echo "[15/16] Applying Heroic Games Launcher Rei Ice Dark theme..."
python3 - "$REPO_ROOT/configs/heroic/rei-ayanami.css" <<'PY'
import json, pathlib, shutil, sys

css_src = pathlib.Path(sys.argv[1])
if not css_src.is_file():
    raise SystemExit(0)
for hdir in (
    pathlib.Path.home() / ".var/app/com.heroicgameslauncher.hgl/config/heroic",
    pathlib.Path.home() / ".config/heroic",
):
    if not hdir.is_dir():
        continue
    themes_dir = hdir / "themes"
    themes_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(css_src, themes_dir / "rei-ayanami.css")
    store_path = hdir / "store/config.json"
    if store_path.is_file():
        data = json.loads(store_path.read_text(encoding="utf-8"))
        data.setdefault("settings", {})["customThemesPath"] = str(themes_dir)
        data["theme"] = "rei-ayanami.css"
        store_path.write_text(json.dumps(data, indent="\t") + "\n", encoding="utf-8")
PY

echo "[16/16] Applying Steam (Adwaita-for-Steam) Rei Ice Dark theme..."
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
      -a '#e03e52' \
      -s dark \
      --windowcontrols-theme breeze \
      --windowcontrols-layout kde \
      -e general/cursor-pointer \
      --custom-css "$REPO_ROOT/configs/steam/rei-ayanami-custom.css" >/dev/null 2>&1 || true
  )
fi

command -v notify-send >/dev/null 2>&1 && notify-send -t 2500 -i "$HOME/.local/share/icons/nerv-rei.svg" "EVA-00 // Rei Ayanami" "Rei Ice Dark theme active." || true
echo "Done! Rei Ayanami (Ice Dark) full theme is active."
