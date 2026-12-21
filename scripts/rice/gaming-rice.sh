#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HEROIC_CSS_SRC="$SCRIPT_DIR/../../configs/heroic/tokyo-night.css"
STEAM_CSS_SRC="$SCRIPT_DIR/../../configs/steam/tokyo-night-custom.css"
ADWAITA_CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/adwaita-for-steam"

echo "[1/2] Applying Tokyo Night theme to Heroic Games Launcher..."
python3 - "$HEROIC_CSS_SRC" <<'PY'
import json, os, pathlib, shutil, sys

css_src = pathlib.Path(sys.argv[1])
candidates = [
    pathlib.Path.home() / ".var/app/com.heroicgameslauncher.hgl/config/heroic",
    pathlib.Path.home() / ".config/heroic",
]

applied = False
for hdir in candidates:
    if not hdir.is_dir():
        continue
    themes_dir = hdir / "themes"
    themes_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(css_src, themes_dir / "tokyo-night.css")

    cfg_path = hdir / "config.json"
    if cfg_path.is_file():
        bak = cfg_path.with_suffix(".json.rice.bak")
        if not bak.exists():
            shutil.copy2(cfg_path, bak)
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
        data.setdefault("defaultSettings", {})["customThemesPath"] = str(themes_dir)
        cfg_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    store_path = hdir / "store/config.json"
    if store_path.is_file():
        bak = store_path.with_suffix(".json.rice.bak")
        if not bak.exists():
            shutil.copy2(store_path, bak)
        data = json.loads(store_path.read_text(encoding="utf-8"))
        data.setdefault("settings", {})["customThemesPath"] = str(themes_dir)
        data["theme"] = "tokyo-night.css"
        store_path.write_text(json.dumps(data, indent="\t") + "\n", encoding="utf-8")

    print(f"  Applied Heroic Tokyo Night in {hdir}")
    applied = True

if not applied:
    print("  [Skip] Heroic config directory not found; launch Heroic once then re-run.")
PY

echo "[2/2] Applying Tokyo Night theme to Steam (Adwaita-for-Steam)..."
STEAM_DIRS=()
[[ -d "$HOME/.local/share/Steam/steamui" ]] && STEAM_DIRS+=("$HOME/.local/share/Steam")
[[ -d "$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamui" ]] && STEAM_DIRS+=("$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam")

if [[ ${#STEAM_DIRS[@]} -eq 0 ]]; then
  echo "  [Skip] Steam installation not found."
  exit 0
fi

if [[ ! -f "$ADWAITA_CACHE/install.py" ]]; then
  rm -rf "$ADWAITA_CACHE"
  git clone --depth 1 https://github.com/tkashkin/Adwaita-for-Steam.git "$ADWAITA_CACHE"
elif [[ -d "$ADWAITA_CACHE/.git" ]]; then
  git -C "$ADWAITA_CACHE" fetch --depth 1 origin >/dev/null 2>&1 \
    && git -C "$ADWAITA_CACHE" reset --hard origin/HEAD >/dev/null 2>&1 \
    || echo "  [Warn] Could not update Adwaita-for-Steam (offline?); using cached copy."
fi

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
    --custom-css "$STEAM_CSS_SRC"
)

echo "Done! Restart Steam and Heroic Games Launcher to see the Tokyo Night theme."
