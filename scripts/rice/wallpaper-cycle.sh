#!/usr/bin/env bash
set -euo pipefail

SCRIPT_PATH="$(readlink -f "${BASH_SOURCE[0]}")"
REPO_ROOT="$(cd "$(dirname "$SCRIPT_PATH")/../.." && pwd)"
WALL_ROOT="${WALLPAPER_ROOT:-$HOME/Pictures/Wallpapers}"
STATIC_DIR="$WALL_ROOT/Static"
LIVE_DIR="$WALL_ROOT/Live"
RUNTIME_DIR="${XDG_RUNTIME_DIR:-/tmp}"
LOCK_FILE="$RUNTIME_DIR/wallpaper-cycle.lock"
STATE_FILE="${XDG_STATE_HOME:-$HOME/.local/state}/wallpaper-cycle.state"
DESKTOP_FILE="$HOME/.local/share/applications/wallpaper-cycle.desktop"

apply_accent() {
  local accent="$1"
  local panel_border="${2:-$accent}"
  python3 - "$accent" "$panel_border" "$REPO_ROOT" <<'PY'
import json, pathlib, re, shutil, subprocess, sys

accent = sys.argv[1]
panel_border = sys.argv[2]
repo_root = pathlib.Path(sys.argv[3])
home = pathlib.Path.home()

# 1. KDE Plasma accent on top of TokyoNight (keeps dark canvas intact)
subprocess.run(
    ["plasma-apply-colorscheme", "--accent-color", accent, "TokyoNight"],
    check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
)

# 2. Kitty accent override + live reload
kitty_dir = home / ".config/kitty"
if kitty_dir.exists():
    (kitty_dir / "accent.conf").write_text(
        f"# Dynamic wallpaper accent\nactive_tab_background {accent}\ncursor {accent}\n"
    )
    kconf = kitty_dir / "kitty.conf"
    if kconf.exists():
        ktxt = kconf.read_text()
        if "include accent.conf" not in ktxt:
            kconf.write_text(ktxt.rstrip() + "\ninclude accent.conf\n")
    subprocess.run(["pkill", "-USR1", "-x", "kitty"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

# 3. FZF accent
fzf_theme = home / ".config/fzf/theme.sh"
if fzf_theme.parent.exists():
    fzf_theme.write_text(
        f'export FZF_DEFAULT_OPTS="--color=bg+:#283457,bg:#1a1b26,spinner:#9ece6a,hl:{accent},fg:#c0caf5,header:{accent},info:#7dcfff,pointer:{accent},marker:#9ece6a,fg+:#c0caf5,prompt:{accent},hl+:#7dcfff,border:{panel_border}"\n'
    )

# 4. lazygit active border
lg = home / ".config/lazygit/config.yml"
if lg.exists():
    ltxt = lg.read_text()
    ltxt = re.sub(r'(activeBorderColor:\s*\n\s*-\s*)"#[0-9a-fA-F]{6}"', rf'\1"{accent}"', ltxt)
    ltxt = re.sub(r'(optionsTextColor:\s*\n\s*-\s*)"#[0-9a-fA-F]{6}"', rf'\1"{accent}"', ltxt)
    lg.write_text(ltxt)

# 5. Obsidian accentColor
obs = repo_root / "notes/.obsidian/appearance.json"
if obs.exists():
    try:
        data = json.loads(obs.read_text())
        data["accentColor"] = accent
        obs.write_text(json.dumps(data, indent=2) + "\n")
    except Exception:
        pass

# 6. Panel Colorizer border tint
pc_json = home / ".config/panel-colorizer/presets/TokyoNight/settings.json"
if pc_json.exists():
    try:
        data = json.loads(pc_json.read_text())
        def patch_border(obj):
            if not isinstance(obj, dict):
                return
            for k, v in obj.items():
                if k == "border" and isinstance(v, dict) and isinstance(v.get("color"), dict):
                    v["color"]["list"] = [panel_border]
                else:
                    patch_border(v)
        patch_border(data)
        pc_json.write_text(json.dumps(data, indent=2) + "\n")
        subprocess.run(
            ["dbus-send", "--session", "--type=method_call",
             "--dest=luisbocanegra.panel.colorizer.c28.w60", "/preset",
             "luisbocanegra.panel.colorizer.preset",
             f"string:{pc_json.parent}"],
            check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
    except Exception:
        pass

# 7. ASUS TUF keyboard RGB sync (asusctl aura static)
if shutil.which("asusctl"):
    rgb_hex = accent.lstrip("#")
    if re.fullmatch(r"[0-9a-fA-F]{6}", rgb_hex):
        subprocess.run(
            ["asusctl", "aura", "effect", "static", "-c", rgb_hex],
            check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
PY
}

extract_accent() {
  local chosen="$1"
  python3 - "$chosen" <<'PY'
import colorsys, pathlib, subprocess, sys

path = pathlib.Path(sys.argv[1]).resolve()
ext = path.suffix.lower()
cmd = ["ffmpeg", "-v", "error"]
if ext in (".webm", ".mp4", ".mkv", ".mov"):
    cmd += ["-ss", "1"]
cmd += ["-i", str(path), "-frames:v", "1", "-vf", "scale=64:36", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]

try:
    raw = subprocess.check_output(cmd, stderr=subprocess.DEVNULL)
except Exception:
    print("#7aa2f7")
    sys.exit(0)

# Bucket hues (24 bins) weighted by saturation & value to pick vibrant dominant accent
bins = [0.0] * 24
bin_rgb = [[0.0, 0.0, 0.0] for _ in range(24)]
for i in range(0, len(raw) - 2, 3):
    r, g, b = raw[i] / 255.0, raw[i + 1] / 255.0, raw[i + 2] / 255.0
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    if s < 0.22 or v < 0.20 or v > 0.97:
        continue
    w = (s ** 1.6) * (v ** 0.8)
    idx = int(h * 24) % 24
    bins[idx] += w
    bin_rgb[idx][0] += r * w
    bin_rgb[idx][1] += g * w
    bin_rgb[idx][2] += b * w

best = max(range(24), key=lambda i: bins[i])
if bins[best] <= 0.0:
    print("#7aa2f7")
    sys.exit(0)

r, g, b = [c / bins[best] for c in bin_rgb[best]]
h, s, v = colorsys.rgb_to_hsv(r, g, b)
# Clamp into crisp, readable Tokyo-Night-compatible accent range (never muddy or neon-glare)
s = max(0.45, min(0.75, s))
v = max(0.80, min(0.95, v))
rr, gg, bb = colorsys.hsv_to_rgb(h, s, v)
print(f"#{int(rr*255):02x}{int(gg*255):02x}{int(bb*255):02x}")
PY
}

apply_wallpaper() {
  local chosen="$1"
  python3 - "$chosen" <<'PY'
import json, pathlib, subprocess, sys, urllib.parse

path = pathlib.Path(sys.argv[1]).resolve()
ext = path.suffix.lower()
file_url = "file://" + urllib.parse.quote(str(path), safe="/:")

if ext in (".webm", ".mp4", ".mkv", ".mov"):
    video_urls = json.dumps([{
        "filename": file_url,
        "enabled": True,
        "duration": 0,
        "customDuration": 0,
        "playbackRate": 0,
        "alternativePlaybackRate": 0,
        "loop": True,
        "dayNightPhase": 4,
    }], separators=(",", ":"))
    js = (
        'desktops().forEach(function(d){'
        'd.wallpaperPlugin="luisbocanegra.smart.video.wallpaper.reborn";'
        'd.currentConfigGroup=["Wallpaper","luisbocanegra.smart.video.wallpaper.reborn","General"];'
        f'd.writeConfig("VideoUrls",{json.dumps(video_urls)});'
        f'd.writeConfig("LastVideo",{json.dumps(file_url)});'
        'd.writeConfig("EffectsPauseVideo","overview,windowview");'
        'd.writeConfig("ScreenOffPausesVideo","true");'
        'd.writeConfig("PauseBatteryLevel","20");'
        '});'
    )
    subprocess.run(
        ["dbus-send", "--session", "--type=method_call",
         "--dest=org.kde.plasmashell", "/PlasmaShell",
         "org.kde.PlasmaShell.evaluateScript", f"string:{js}"],
        check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
else:
    js = (
        'desktops().forEach(function(d){'
        'd.wallpaperPlugin="org.kde.image";'
        'd.currentConfigGroup=["Wallpaper","org.kde.image","General"];'
        f'd.writeConfig("Image",{json.dumps(file_url)});'
        '});'
    )
    subprocess.run(
        ["dbus-send", "--session", "--type=method_call",
         "--dest=org.kde.plasmashell", "/PlasmaShell",
         "org.kde.PlasmaShell.evaluateScript", f"string:{js}"],
        check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    # Keep KDE Lock Screen wallpaper in sync with static desktop wallpaper
    subprocess.run(
        ["kwriteconfig6", "--file", "kscreenlockerrc",
         "--group", "Greeter", "--group", "Wallpaper", "--group", "org.kde.image", "--group", "General",
         "--key", "Image", file_url],
        check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    subprocess.run(
        ["kwriteconfig6", "--file", "kscreenlockerrc",
         "--group", "Greeter", "--key", "WallpaperPlugin", "org.kde.image"],
        check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
PY
}

cmd_cycle() {
  local dir="${1:-next}"
  exec 9>"$LOCK_FILE"
  flock -n 9 || exit 0

  local -a WALLS=()
  if [[ -d "$STATIC_DIR" ]]; then
    while IFS= read -r f; do WALLS+=("$f"); done < <(
      find "$STATIC_DIR" -maxdepth 1 -type f \( -iname '*.png' -o -iname '*.jpg' -o -iname '*.jpeg' -o -iname '*.webp' \) ! -iname 'ReiAyanami-*' | sort
    )
  fi
  if [[ -d "$LIVE_DIR" ]]; then
    while IFS= read -r f; do WALLS+=("$f"); done < <(
      find "$LIVE_DIR" -maxdepth 1 -type f \( -iname '*.webm' -o -iname '*.mp4' -o -iname '*.mkv' -o -iname '*.mov' \) | sort
    )
  fi

  if [[ ${#WALLS[@]} -eq 0 ]]; then
    echo "No wallpapers found under $WALL_ROOT/{Static,Live}" >&2
    exit 1
  fi

  local cur=""
  [[ -f "$STATE_FILE" ]] && cur="$(cat "$STATE_FILE" 2>/dev/null || true)"
  local idx=-1
  for i in "${!WALLS[@]}"; do
    if [[ "${WALLS[$i]}" == "$cur" ]]; then
      idx="$i"
      break
    fi
  done

  local next_idx
  if [[ "$dir" == "prev" ]]; then
    next_idx=$(( (idx - 1 + ${#WALLS[@]}) % ${#WALLS[@]} ))
  else
    next_idx=$(( (idx + 1) % ${#WALLS[@]} ))
  fi

  local chosen="${WALLS[$next_idx]}"
  apply_wallpaper "$chosen"
  local accent
  accent="$(extract_accent "$chosen")"
  apply_accent "$accent"
  mkdir -p "$(dirname "$STATE_FILE")"
  echo "$chosen" > "$STATE_FILE"
  local kind="Statik"
  [[ "$chosen" == "$LIVE_DIR/"* ]] && kind="Canlı Video"
  echo "Applied [$kind] ($accent): $chosen"
}

cmd_reset_accent() {
  rm -f "$HOME/.config/kitty/accent.conf"
  if [[ -f "$HOME/.config/kitty/kitty.conf" ]]; then
    sed -i '/^include accent\.conf$/d' "$HOME/.config/kitty/kitty.conf"
  fi
  apply_accent "#7aa2f7" "#414868"
  echo "Accent reset to default Tokyo Night (#7aa2f7)."
}

cmd_install_shortcut() {
  mkdir -p "$(dirname "$DESKTOP_FILE")"
  cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=Cycle Wallpaper
Exec=$SCRIPT_PATH next
Icon=preferences-desktop-wallpaper
NoDisplay=true
StartupNotify=false
X-KDE-GlobalAccel-CommandShortcut=true
EOF
  kbuildsycoca6 --noincremental >/dev/null 2>&1 || true
  # flags=6: SetPresent|NoAutoloading; Qt::META|Qt::SHIFT|Qt::Key_W = 301989975
  busctl --user call org.kde.kglobalaccel /component/wallpaper_cycle_desktop org.kde.kglobalaccel.Component cleanUp >/dev/null 2>&1 || true
  busctl --user call org.kde.kglobalaccel /kglobalaccel org.kde.KGlobalAccel doRegister as 4 "wallpaper-cycle.desktop" "_launch" "Cycle Wallpaper" "Cycle Wallpaper" >/dev/null 2>&1 || true
  busctl --user call org.kde.kglobalaccel /kglobalaccel org.kde.KGlobalAccel setShortcut asaiu 4 "wallpaper-cycle.desktop" "_launch" "Cycle Wallpaper" "Cycle Wallpaper" 1 301989975 6 >/dev/null 2>&1 || true
  kwriteconfig6 --file kglobalshortcutsrc --group "services" --group "wallpaper-cycle.desktop" --key "_launch" "Meta+Shift+W"
  echo "Installed Meta+Shift+W shortcut -> $SCRIPT_PATH next"
}

cmd_remove_shortcut() {
  busctl --user call org.kde.kglobalaccel /kglobalaccel org.kde.KGlobalAccel unregister ss "wallpaper-cycle.desktop" "_launch" >/dev/null 2>&1 || true
  rm -f "$DESKTOP_FILE" "$STATE_FILE"
  kwriteconfig6 --file kglobalshortcutsrc --group "services" --group "wallpaper-cycle.desktop" --key "_launch" --delete 2>/dev/null || true
  kbuildsycoca6 --noincremental >/dev/null 2>&1 || true
  echo "Removed Meta+Shift+W shortcut."
}

case "${1:-next}" in
  next) cmd_cycle next ;;
  prev) cmd_cycle prev ;;
  reset-accent) cmd_reset_accent ;;
  install-shortcut) cmd_install_shortcut ;;
  remove-shortcut) cmd_remove_shortcut ;;
  *) echo "Usage: $(basename "$0") {next|prev|reset-accent|install-shortcut|remove-shortcut}" >&2; exit 1 ;;
esac
