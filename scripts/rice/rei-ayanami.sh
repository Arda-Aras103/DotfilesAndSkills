#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
TOGGLE_DESKTOP="$HOME/.local/share/applications/rei-tokyo-toggle.desktop"
LOCK_FILE="${XDG_RUNTIME_DIR:-/tmp}/rei-tokyo-toggle.lock"

WP_DIR="$HOME/Pictures/Wallpapers/Static"
WP_CRIMSON="$WP_DIR/ReiAyanami-Crimson.png"
WP_ICE="$WP_DIR/ReiAyanami-IceDark.png"
PREV_WP_FILE="$HOME/.config/rei-ayanami-prev-wallpaper.txt"
DEFAULT_TOKYO_WP="$WP_DIR/Bana Ne Kadar Gurur Duyduğunu Söyle!-00:11:51.983-01.png"

PLYMOUTH_THEME_SRC="$REPO_ROOT/configs/plymouth/rei-ayanami"
PLYMOUTH_THEME_DST="/usr/share/plymouth/themes/rei-ayanami"
PLYMOUTH_STATE_FILE="/etc/plymouth/.rei-ayanami-state"

SDDM_THEME_DST="/usr/share/sddm/themes/cyber-wireframe"
SDDM_IMG_SRC="$REPO_ROOT/configs/rei-ayanami/rei-crimson-wallpaper.png"

install_toggle_shortcut() {
  mkdir -p "$HOME/.local/share/applications"
  cat <<EOF > "$TOGGLE_DESKTOP"
[Desktop Entry]
Exec=$SCRIPT_DIR/rei-ayanami.sh toggle
Name=Toggle Theme (Rei Ayanami / Tokyo Night)
NoDisplay=true
StartupNotify=false
Type=Application
X-KDE-GlobalAccel-CommandShortcut=true
EOF
}

cmd_apply() {
  echo "[1/19] Applying KDE Plasma 6 color scheme (ReiAyanami) & cursor..."
  mkdir -p "$HOME/.local/share/color-schemes"
  cp -f "$REPO_ROOT/configs/kde/ReiAyanami.colors" "$HOME/.local/share/color-schemes/ReiAyanami.colors"
  plasma-apply-colorscheme ReiAyanami || true
  if [[ ! -f "$HOME/.local/share/icons/Bibata-Rei-Ayanami/cursors/default" && -d "$HOME/.local/share/icons/Bibata-Modern-Ice/cursors" ]]; then
    python3 "$SCRIPT_DIR/build-cursors.py" --base "$HOME/.local/share/icons/Bibata-Modern-Ice" --out-dir "$HOME/.local/share/icons" || true
  fi
  if [[ -d "$HOME/.local/share/icons/Bibata-Rei-Ayanami/cursors" && -f "$SCRIPT_DIR/apply-cursor-theme.sh" ]]; then
    bash "$SCRIPT_DIR/apply-cursor-theme.sh" "Bibata-Rei-Ayanami" 24 || true
  fi

  echo "[2/19] Applying authentic 4K Rei Ayanami wallpaper..."
  mkdir -p "$WP_DIR" "$HOME/.config"
  cp -f "$REPO_ROOT/configs/rei-ayanami/rei-crimson-wallpaper.png" "$WP_CRIMSON"
  if [[ -f "$REPO_ROOT/configs/rei-ayanami/rei-ice-dark-wallpaper.png" ]]; then
    cp -f "$REPO_ROOT/configs/rei-ayanami/rei-ice-dark-wallpaper.png" "$WP_ICE"
  fi
  if [[ ! -f "$PREV_WP_FILE" && -f "$HOME/.config/plasma-org.kde.plasma.desktop-appletsrc" ]]; then
    CURR_WP=$(grep -m1 '^Image=' "$HOME/.config/plasma-org.kde.plasma.desktop-appletsrc" | cut -d= -f2- | sed 's|^file://||' || true)
    if [[ -n "$CURR_WP" && "$CURR_WP" != "$WP_CRIMSON" && "$CURR_WP" != "$WP_ICE" ]]; then
      printf '%s\n' "$CURR_WP" > "$PREV_WP_FILE"
    fi
  fi
  if command -v plasma-apply-wallpaperimage >/dev/null 2>&1; then
    plasma-apply-wallpaperimage "$WP_CRIMSON" || true
  fi

  echo "[3/19] Applying Rei Ayanami KDE Lock Screen wallpaper..."
  LOCK_CFG="$HOME/.config/kscreenlockerrc"
  if [[ -f "$LOCK_CFG" && ! -f "$LOCK_CFG.rei.bak" ]]; then
    cp -f "$LOCK_CFG" "$LOCK_CFG.rei.bak"
  fi
  if command -v kwriteconfig6 >/dev/null 2>&1; then
    kwriteconfig6 --file kscreenlockerrc --group Greeter --key WallpaperPlugin "org.kde.image" || true
    kwriteconfig6 --file kscreenlockerrc --group Greeter --group Wallpaper --group org.kde.image --group General --key Image "file://$WP_CRIMSON" || true
    kwriteconfig6 --file kscreenlockerrc --group Greeter --group Wallpaper --group org.kde.image --group General --key PreviewImage "file://$WP_CRIMSON" || true
  fi

  echo "[4/19] Creating & applying Panel Colorizer preset (ReiAyanami)..."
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

  echo "[5/19] Applying GTK3 & GTK4 Rei Ice Dark overrides..."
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
@define-color destructive_fg_color #e6edf7;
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

  echo "[6/19] Applying Kitty Rei Ayanami theme..."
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

  echo "[7/19] Applying Starship prompt & btop++ theme..."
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

  echo "[8/19] Applying Fastfetch Rei Ayanami config & artwork..."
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

  echo "[9/19] Applying Zed Rei Ice Dark overrides..."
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

  echo "[10/19] Applying Zen Browser Rei Ice Dark theme..."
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

  echo "[11/19] Applying Obsidian Rei Ice Dark CSS snippet..."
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

  echo "[12/19] Swapping desktop widgets (cyberclock -> TOKYO-3 MAGI clock + MAGI sysmon)..."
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

  echo "[13/19] Setting minimalist NERV Kickoff launcher icon..."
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

  echo "[14/19] Applying Yazi Rei Ice Dark theme..."
  if [[ -d "$HOME/.config/yazi" ]]; then
    if [[ -f "$HOME/.config/yazi/theme.toml" && ! -f "$HOME/.config/yazi/theme.toml.rei.bak" ]]; then
      cp -f "$HOME/.config/yazi/theme.toml" "$HOME/.config/yazi/theme.toml.rei.bak"
    fi
    cp -f "$REPO_ROOT/configs/yazi/rei-ayanami.toml" "$HOME/.config/yazi/theme.toml"
  fi

  echo "[15/19] Applying FZF, micro & lazygit Rei Ice Dark themes..."
  mkdir -p "$HOME/.config/fzf"
  if [[ -f "$HOME/.config/fzf/theme.sh" && ! -f "$HOME/.config/fzf/theme.sh.rei.bak" ]]; then
    cp -f "$HOME/.config/fzf/theme.sh" "$HOME/.config/fzf/theme.sh.rei.bak"
  fi
  cat <<'EOF' > "$HOME/.config/fzf/theme.sh"
# Rei Ayanami (Ice Dark) FZF theme
export FZF_DEFAULT_OPTS="${FZF_DEFAULT_OPTS:+$FZF_DEFAULT_OPTS }--color=fg:#e6edf7,bg:#0d111a,hl:#88c9f2,fg+:#e6edf7,bg+:#1e334f,hl+:#a6dcff,info:#637794,prompt:#88c9f2,pointer:#e03e52,marker:#6fd6c8,spinner:#f0b35c,header:#637794,border:#385173"
EOF

  MICRO_CFG="$HOME/.config/micro/settings.json"
  if [[ -d "$HOME/.config/micro" || -f "$MICRO_CFG" ]]; then
    mkdir -p "$HOME/.config/micro"
    if [[ -f "$MICRO_CFG" && ! -f "$MICRO_CFG.rei.bak" ]]; then
      cp -f "$MICRO_CFG" "$MICRO_CFG.rei.bak"
    fi
    python3 - "$MICRO_CFG" <<'PY'
import json, pathlib, sys
p = pathlib.Path(sys.argv[1])
data = {}
if p.is_file():
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        data = {}
data["colorscheme"] = "simple"
p.write_text(json.dumps(data, indent=4) + "\n", encoding="utf-8")
PY
  fi

  LAZYGIT_CFG="$HOME/.config/lazygit/config.yml"
  mkdir -p "$HOME/.config/lazygit"
  if [[ -f "$LAZYGIT_CFG" && ! -f "$LAZYGIT_CFG.rei.bak" ]]; then
    cp -f "$LAZYGIT_CFG" "$LAZYGIT_CFG.rei.bak"
  fi
  cat <<'EOF' > "$LAZYGIT_CFG"
gui:
  nerdFontsVersion: "3"
  border: rounded
  showFileTree: true
  showRandomTip: false
  theme:
    activeBorderColor:
      - "#88c9f2"
      - bold
    inactiveBorderColor:
      - "#385173"
    searchingActiveBorderColor:
      - "#f0b35c"
      - bold
    optionsTextColor:
      - "#a6dcff"
    selectedLineBgColor:
      - "#1e334f"
    cherryPickedCommitFgColor:
      - "#e6edf7"
    cherryPickedCommitBgColor:
      - "#385173"
    markedBaseCommitFgColor:
      - "#a6dcff"
    markedBaseCommitBgColor:
      - "#f0b35c"
    unstagedChangesColor:
      - "#e03e52"
    defaultFgColor:
      - "#e6edf7"
git:
  autoFetch: false
  diffRenderers:
    - colorArg: always
      command: delta --dark --paging=never --line-numbers
EOF

  echo "[16/19] Installing/updating Meta+Shift+T toggle shortcut..."
  install_toggle_shortcut

  echo "[17/19] Applying Heroic Games Launcher Rei Ice Dark theme..."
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

  echo "[18/19] Applying Steam (Adwaita-for-Steam) Rei Ice Dark theme in background..."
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
    ) &
  fi

  echo "[19/19] Sending desktop notification..."
  command -v notify-send >/dev/null 2>&1 && notify-send -t 2500 -i "$HOME/.local/share/icons/nerv-rei.svg" "EVA-00 // Rei Ayanami" "Rei Ice Dark theme active." || true
  echo "Done! Rei Ayanami (Ice Dark) full theme is active."
}

cmd_revert() {
  local keep_shortcut=0
  if [[ "${1:-}" == "--keep-shortcut" ]]; then
    keep_shortcut=1
  fi

  echo "[1/19] Restoring KDE Plasma 6 color scheme (TokyoNight) & cursor..."
  if [[ -f "$REPO_ROOT/configs/kde/TokyoNight.colors" ]]; then
    mkdir -p "$HOME/.local/share/color-schemes"
    cp -f "$REPO_ROOT/configs/kde/TokyoNight.colors" "$HOME/.local/share/color-schemes/TokyoNight.colors"
  fi
  plasma-apply-colorscheme TokyoNight || true
  rm -f "$HOME/.local/share/color-schemes/ReiAyanami.colors"
  if [[ ! -f "$HOME/.local/share/icons/Bibata-Tokyo-Night/cursors/default" && -d "$HOME/.local/share/icons/Bibata-Modern-Ice/cursors" ]]; then
    python3 "$SCRIPT_DIR/build-cursors.py" --base "$HOME/.local/share/icons/Bibata-Modern-Ice" --out-dir "$HOME/.local/share/icons" || true
  fi
  if [[ -d "$HOME/.local/share/icons/Bibata-Tokyo-Night/cursors" && -f "$SCRIPT_DIR/apply-cursor-theme.sh" ]]; then
    bash "$SCRIPT_DIR/apply-cursor-theme.sh" "Bibata-Tokyo-Night" 24 || true
  fi

  echo "[2/19] Restoring previous wallpaper..."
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

  echo "[3/19] Restoring KDE Lock Screen config..."
  LOCK_CFG="$HOME/.config/kscreenlockerrc"
  if [[ -f "$LOCK_CFG.rei.bak" ]]; then
    mv -f "$LOCK_CFG.rei.bak" "$LOCK_CFG"
  elif command -v kwriteconfig6 >/dev/null 2>&1 && [[ -f "$HOME/.local/share/wallpapers/cyber-lockscreen.png" ]]; then
    kwriteconfig6 --file kscreenlockerrc --group Greeter --key WallpaperPlugin "org.kde.image" || true
    kwriteconfig6 --file kscreenlockerrc --group Greeter --group Wallpaper --group org.kde.image --group General --key Image "file://$HOME/.local/share/wallpapers/cyber-lockscreen.png" || true
    kwriteconfig6 --file kscreenlockerrc --group Greeter --group Wallpaper --group org.kde.image --group General --key PreviewImage "file://$HOME/.local/share/wallpapers/cyber-lockscreen.png" || true
  fi

  echo "[4/19] Restoring Panel Colorizer preset (TokyoNight)..."
  TOKYO_PRESET="$HOME/.config/panel-colorizer/presets/TokyoNight"
  if [[ -d "$TOKYO_PRESET" ]]; then
    dbus-send --session --type=signal /preset luisbocanegra.panel.colorizer.all.preset string:"$TOKYO_PRESET" || true
  fi
  rm -rf "$HOME/.config/panel-colorizer/presets/ReiAyanami"

  echo "[5/19] Restoring GTK3 & GTK4 Tokyo Night overrides..."
  for ver in gtk-3.0 gtk-4.0; do
    DIR="$HOME/.config/$ver"
    if [[ -f "$DIR/gtk.css.rei.bak" ]]; then
      mv -f "$DIR/gtk.css.rei.bak" "$DIR/gtk.css"
    fi
  done

  echo "[6/19] Restoring Kitty Tokyo Night config..."
  if [[ -f "$HOME/.config/kitty/kitty.conf.rei.bak" ]]; then
    mv -f "$HOME/.config/kitty/kitty.conf.rei.bak" "$HOME/.config/kitty/kitty.conf"
  elif [[ -f "$HOME/.config/kitty/kitty.conf" ]]; then
    sed -i 's|^include rei-ayanami.conf$|include tokyo-night.conf|' "$HOME/.config/kitty/kitty.conf"
  fi
  rm -f "$HOME/.config/kitty/rei-ayanami.conf"
  pkill -USR1 -x kitty 2>/dev/null || true

  echo "[7/19] Restoring Starship & btop++ configs..."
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

  echo "[8/19] Restoring Fastfetch Tokyo Night setup..."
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

  echo "[9/19] Restoring Zed Tokyo Night overrides..."
  ZED_CFG="$HOME/.config/zed/settings.json"
  if [[ -f "$ZED_CFG.rei.bak" ]]; then
    mv -f "$ZED_CFG.rei.bak" "$ZED_CFG"
  elif [[ -x "$SCRIPT_DIR/zed-rice.sh" ]]; then
    bash "$SCRIPT_DIR/zed-rice.sh" >/dev/null 2>&1 || true
  fi

  echo "[10/19] Restoring Zen Browser Tokyo Night theme..."
  if [[ -x "$SCRIPT_DIR/zen-rice.sh" ]]; then
    bash "$SCRIPT_DIR/zen-rice.sh" >/dev/null 2>&1 || true
  fi

  echo "[11/19] Restoring Obsidian Tokyo Night CSS snippet..."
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

  echo "[12/19] Swapping desktop widgets (MAGI clock & sysmon -> cyberclock)..."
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

  echo "[13/19] Restoring default Kickoff launcher icon..."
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

  echo "[14/19] Restoring Yazi Tokyo Night theme..."
  if [[ -f "$HOME/.config/yazi/theme.toml.rei.bak" ]]; then
    mv -f "$HOME/.config/yazi/theme.toml.rei.bak" "$HOME/.config/yazi/theme.toml"
  fi

  echo "[15/19] Restoring FZF, micro & lazygit Tokyo Night themes..."
  if [[ -f "$HOME/.config/fzf/theme.sh.rei.bak" ]]; then
    mv -f "$HOME/.config/fzf/theme.sh.rei.bak" "$HOME/.config/fzf/theme.sh"
  else
    rm -f "$HOME/.config/fzf/theme.sh"
  fi

  MICRO_CFG="$HOME/.config/micro/settings.json"
  if [[ -f "$MICRO_CFG.rei.bak" ]]; then
    mv -f "$MICRO_CFG.rei.bak" "$MICRO_CFG"
  elif [[ -f "$MICRO_CFG" ]]; then
    python3 - "$MICRO_CFG" <<'PY'
import json, pathlib, sys
p = pathlib.Path(sys.argv[1])
try:
    data = json.loads(p.read_text(encoding="utf-8"))
except Exception:
    raise SystemExit(0)
data["colorscheme"] = "tokyo-night"
p.write_text(json.dumps(data, indent=4) + "\n", encoding="utf-8")
PY
  fi

  LAZYGIT_CFG="$HOME/.config/lazygit/config.yml"
  if [[ -f "$LAZYGIT_CFG.rei.bak" ]]; then
    mv -f "$LAZYGIT_CFG.rei.bak" "$LAZYGIT_CFG"
  elif [[ -f "$LAZYGIT_CFG" ]]; then
    cat <<'EOF' > "$LAZYGIT_CFG"
gui:
  nerdFontsVersion: "3"
  border: rounded
  showFileTree: true
  showRandomTip: false
  theme:
    activeBorderColor:
      - "#7aa2f7"
      - bold
    inactiveBorderColor:
      - "#3b4261"
    searchingActiveBorderColor:
      - "#e0af68"
      - bold
    optionsTextColor:
      - "#7dcfff"
    selectedLineBgColor:
      - "#283457"
    cherryPickedCommitFgColor:
      - "#c0caf5"
    cherryPickedCommitBgColor:
      - "#3b4261"
    markedBaseCommitFgColor:
      - "#7dcfff"
    markedBaseCommitBgColor:
      - "#e0af68"
    unstagedChangesColor:
      - "#f7768e"
    defaultFgColor:
      - "#c0caf5"
git:
  autoFetch: false
  diffRenderers:
    - colorArg: always
      command: delta --dark --paging=never --line-numbers
EOF
  fi

  echo "[16/19] Handling toggle shortcut..."
  if [[ "$keep_shortcut" -eq 0 ]]; then
    rm -f "$TOGGLE_DESKTOP"
  else
    install_toggle_shortcut
  fi

  echo "[17/19] Restoring Heroic Games Launcher Tokyo Night theme..."
  python3 - "$REPO_ROOT/configs/heroic/tokyo-night.css" <<'PY'
import json, pathlib, shutil, sys

tokyo_src = pathlib.Path(sys.argv[1])
for hdir in (
    pathlib.Path.home() / ".var/app/com.heroicgameslauncher.hgl/config/heroic",
    pathlib.Path.home() / ".config/heroic",
):
    store_path = hdir / "store/config.json"
    if not store_path.is_file():
        continue
    themes_dir = hdir / "themes"
    tokyo_dst = themes_dir / "tokyo-night.css"
    if not tokyo_dst.is_file() and tokyo_src.is_file():
        themes_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(tokyo_src, tokyo_dst)
    if tokyo_dst.is_file():
        data = json.loads(store_path.read_text(encoding="utf-8"))
        data["theme"] = "tokyo-night.css"
        store_path.write_text(json.dumps(data, indent="\t") + "\n", encoding="utf-8")
PY

  echo "[18/19] Restoring Steam (Adwaita-for-Steam) Tokyo Night theme in background..."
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
    ) &
  fi

  echo "[19/19] Sending desktop notification..."
  command -v notify-send >/dev/null 2>&1 && notify-send -t 2500 "Theme Reverted" "Tokyo Night restored." || true
  echo "Done! Reverted cleanly back to Tokyo Night."
}

cmd_toggle() {
  exec 9>"$LOCK_FILE"
  flock -n 9 || exit 0

  CURRENT=$(python3 -c '
import configparser, os
c = configparser.ConfigParser(interpolation=None, strict=False)
c.read(os.path.expanduser("~/.config/kdeglobals"))
print(c.get("General", "ColorScheme", fallback=""))
')

  if [[ "$CURRENT" == "ReiAyanami" ]]; then
    cmd_revert --keep-shortcut
  else
    cmd_apply
  fi
}

cmd_wallpaper() {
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
}

cmd_plymouth_apply() {
  echo "[1/5] Checking Plymouth script plugin..."
  if ! rpm -q plymouth-plugin-script >/dev/null 2>&1; then
    sudo dnf install -y plymouth-plugin-script
  fi

  PREV_THEME=""
  if sudo test -f "$PLYMOUTH_STATE_FILE"; then
    PREV_THEME="$(sudo awk -F= '/^PREV_THEME=/{print $2; exit}' "$PLYMOUTH_STATE_FILE" 2>/dev/null || true)"
  fi
  if [[ -z "$PREV_THEME" ]]; then
    PREV_THEME="$(plymouth-set-default-theme 2>/dev/null || echo bgrt)"
    [[ "$PREV_THEME" == "rei-ayanami" ]] && PREV_THEME="bgrt"
  fi

  echo "[2/5] Fixing kernel cmdline (adding rhgb so graphical splash shows instead of [OK] text)..."
  if command -v grubby >/dev/null 2>&1; then
    sudo grubby --update-kernel=ALL --args="rhgb quiet"
  fi
  if [[ -f /etc/default/grub ]] && ! grep -q 'rhgb' /etc/default/grub; then
    if [[ ! -f /etc/default/grub.rei.bak ]]; then
      sudo cp -f /etc/default/grub /etc/default/grub.rei.bak
    fi
    sudo sed -i 's|^GRUB_CMDLINE_LINUX="|GRUB_CMDLINE_LINUX="rhgb |' /etc/default/grub
  fi

  echo "[3/5] Installing rei-ayanami Plymouth theme into $PLYMOUTH_THEME_DST..."
  sudo install -d -m 755 "$PLYMOUTH_THEME_DST" /etc/plymouth
  sudo install -m 644 "$PLYMOUTH_THEME_SRC/rei-ayanami.plymouth" "$PLYMOUTH_THEME_DST/rei-ayanami.plymouth"
  sudo install -m 644 "$PLYMOUTH_THEME_SRC/rei-ayanami.script" "$PLYMOUTH_THEME_DST/rei-ayanami.script"

  TMP_ASSETS="$(mktemp -d)"
  trap 'rm -rf "$TMP_ASSETS"' EXIT
  python3 - "$TMP_ASSETS" <<'PY'
import pathlib, struct, sys, zlib

out = pathlib.Path(sys.argv[1])

def write_solid_png(path: pathlib.Path, r: int, g: int, b: int) -> None:
    row = b"\x00" + bytes((r, g, b)) * 2
    raw = row * 2
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
    path.write_bytes(png)

write_solid_png(out / "bar-bg.png", 10, 14, 22)       # #0a0e16
write_solid_png(out / "bar-fill.png", 136, 201, 242)  # #88c9f2 (Rei ice blue)
write_solid_png(out / "bar-border.png", 224, 62, 82)  # #e03e52 (Rei crimson)
PY
  for img in bar-bg.png bar-fill.png bar-border.png; do
    sudo install -m 644 "$TMP_ASSETS/$img" "$PLYMOUTH_THEME_DST/$img"
  done

  printf 'PREV_THEME=%s\n' "$PREV_THEME" | sudo tee "$PLYMOUTH_STATE_FILE" >/dev/null
  sudo chmod 644 "$PLYMOUTH_STATE_FILE"

  echo "[4/5] Setting Plymouth theme to rei-ayanami and rebuilding initramfs..."
  sudo plymouth-set-default-theme rei-ayanami -R

  echo "[5/5] Done! Rei Ayanami (EVA-00) Plymouth splash is active (rhgb enabled)."
}

cmd_plymouth_revert() {
  PREV_THEME="bgrt"
  if sudo test -f "$PLYMOUTH_STATE_FILE"; then
    PREV_THEME="$(sudo awk -F= '/^PREV_THEME=/{print $2; exit}' "$PLYMOUTH_STATE_FILE" 2>/dev/null || echo bgrt)"
    [[ -z "$PREV_THEME" || "$PREV_THEME" == "rei-ayanami" ]] && PREV_THEME="bgrt"
  fi

  echo "[1/2] Restoring Plymouth theme ($PREV_THEME) and rebuilding initramfs..."
  sudo plymouth-set-default-theme "$PREV_THEME" -R
  sudo rm -rf "$PLYMOUTH_THEME_DST" "$PLYMOUTH_STATE_FILE"

  echo "[2/2] Done! Plymouth restored to $PREV_THEME (rhgb kept enabled for graphical boot)."
}

cmd_sddm_apply() {
  if [[ ! -d "$SDDM_THEME_DST" ]]; then
    echo "Error: $SDDM_THEME_DST not found. Run sddm-cyber-rice.sh first." >&2
    exit 1
  fi

  echo "[1/2] Backing up existing SDDM cyber-wireframe user overrides..."
  if sudo test -f "$SDDM_THEME_DST/theme.conf.user" && ! sudo test -f "$SDDM_THEME_DST/theme.conf.user.rei.bak"; then
    sudo cp -f "$SDDM_THEME_DST/theme.conf.user" "$SDDM_THEME_DST/theme.conf.user.rei.bak"
  fi

  echo "[2/2] Applying Rei Ayanami (NERV // EVA-00) SDDM login theme..."
  sudo install -m 644 "$SDDM_IMG_SRC" "$SDDM_THEME_DST/rei-login.png"
  sudo tee "$SDDM_THEME_DST/theme.conf.user" >/dev/null <<'EOF'
[General]
BackgroundColor=#0d111a
ForegroundColor=#e6edf7
PillColor=#151c2c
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
  echo "  $SCRIPT_DIR/rei-ayanami.sh sddm-revert"
}

cmd_sddm_revert() {
  echo "[1/2] Restoring previous SDDM cyber-wireframe theme..."
  if sudo test -f "$SDDM_THEME_DST/theme.conf.user.rei.bak"; then
    sudo mv -f "$SDDM_THEME_DST/theme.conf.user.rei.bak" "$SDDM_THEME_DST/theme.conf.user"
  else
    sudo rm -f "$SDDM_THEME_DST/theme.conf.user"
  fi
  sudo rm -f "$SDDM_THEME_DST/rei-login.png"

  echo "[2/2] Done! SDDM login screen restored."
}

cmd_status() {
  local desktop_scheme desktop_state sddm_state plymouth_theme plymouth_state

  desktop_scheme=$(python3 -c '
import configparser, os
c = configparser.ConfigParser(interpolation=None, strict=False)
c.read(os.path.expanduser("~/.config/kdeglobals"))
print(c.get("General", "ColorScheme", fallback="Unknown"))
' 2>/dev/null || echo "Unknown")
  if [[ "$desktop_scheme" == "ReiAyanami" ]]; then
    desktop_state="Rei Ayanami ($desktop_scheme)"
  else
    desktop_state="Tokyo Night / Default ($desktop_scheme)"
  fi

  if [[ -f "$SDDM_THEME_DST/theme.conf.user" ]] && grep -q 'CustomImage=rei-login.png' "$SDDM_THEME_DST/theme.conf.user" 2>/dev/null; then
    sddm_state="Rei Ayanami"
  elif [[ -d "$SDDM_THEME_DST" ]]; then
    sddm_state="Default / Cyber-Wireframe"
  else
    sddm_state="Not installed"
  fi

  if command -v plymouth-set-default-theme >/dev/null 2>&1; then
    plymouth_theme="$(plymouth-set-default-theme 2>/dev/null || echo "unknown")"
    if [[ "$plymouth_theme" == "rei-ayanami" ]]; then
      plymouth_state="Rei Ayanami (rei-ayanami)"
    else
      plymouth_state="Default ($plymouth_theme)"
    fi
  else
    plymouth_state="Unavailable"
  fi

  echo "Desktop : $desktop_state"
  echo "SDDM    : $sddm_state"
  echo "Plymouth: $plymouth_state"
}

cmd_help() {
  cat <<EOF
Usage: $(basename "$0") <command> [options]

Consolidated Rei Ayanami (Ice Dark) dual-theme controller.

Commands:
  apply               Apply full user-space Rei Ayanami theme
  revert [--keep-shortcut]
                      Revert cleanly to primary Tokyo Night theme
  toggle              Toggle between Rei Ayanami and Tokyo Night (flock-guarded)
  wallpaper           Toggle Rei Crimson / Ice-Blue 4K wallpaper
  plymouth-apply      Install & activate Rei Plymouth boot splash (requires sudo)
  plymouth-revert     Restore previous Plymouth boot splash (requires sudo)
  sddm-apply          Apply Rei SDDM login screen override (requires sudo)
  sddm-revert         Restore previous SDDM login screen override (requires sudo)
  status              Show active state of Desktop, SDDM, and Plymouth
  help                Show this help message
EOF
}

case "${1:-help}" in
  apply) shift; cmd_apply "$@" ;;
  revert) shift; cmd_revert "$@" ;;
  toggle) shift; cmd_toggle "$@" ;;
  wallpaper) shift; cmd_wallpaper "$@" ;;
  plymouth-apply) shift; cmd_plymouth_apply "$@" ;;
  plymouth-revert) shift; cmd_plymouth_revert "$@" ;;
  sddm-apply) shift; cmd_sddm_apply "$@" ;;
  sddm-revert) shift; cmd_sddm_revert "$@" ;;
  status) shift; cmd_status "$@" ;;
  help|-h|--help) cmd_help ;;
  *)
    echo "Unknown command: $1" >&2
    cmd_help >&2
    exit 1
    ;;
esac
