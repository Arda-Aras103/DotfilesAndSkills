#!/usr/bin/env bash
set -euo pipefail

ADWAITA_CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/adwaita-for-steam"

echo "[1/2] Reverting Heroic Games Launcher theme..."
python3 - <<'PY'
import json, pathlib

candidates = [
    pathlib.Path.home() / ".var/app/com.heroicgameslauncher.hgl/config/heroic",
    pathlib.Path.home() / ".config/heroic",
]

for hdir in candidates:
    if not hdir.is_dir():
        continue
    css_file = hdir / "themes/tokyo-night.css"
    if css_file.exists():
        css_file.unlink()

    cfg_path = hdir / "config.json"
    if cfg_path.is_file():
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
        ds = data.get("defaultSettings", {})
        if ds.get("customThemesPath") == str(hdir / "themes"):
            ds["customThemesPath"] = ""
        cfg_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    store_path = hdir / "store/config.json"
    if store_path.is_file():
        data = json.loads(store_path.read_text(encoding="utf-8"))
        s = data.get("settings", {})
        if s.get("customThemesPath") == str(hdir / "themes"):
            s["customThemesPath"] = ""
        if data.get("theme") == "tokyo-night.css":
            data["theme"] = "midnightMirage"
        store_path.write_text(json.dumps(data, indent="\t") + "\n", encoding="utf-8")

    print(f"  Reverted Heroic theme in {hdir}")
PY

echo "[2/2] Reverting Steam theme (Adwaita-for-Steam)..."
STEAM_DIRS=()
[[ -d "$HOME/.local/share/Steam/steamui" ]] && STEAM_DIRS+=("$HOME/.local/share/Steam")
[[ -d "$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamui" ]] && STEAM_DIRS+=("$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam")

if [[ ${#STEAM_DIRS[@]} -gt 0 && -f "$ADWAITA_CACHE/install.py" ]]; then
  (
    cd "$ADWAITA_CACHE"
    python3 install.py -t "${STEAM_DIRS[@]}" --uninstall
  )
else
  echo "  [Skip] Steam or Adwaita-for-Steam cache not found."
fi

echo "Gaming themes reverted. Restart Steam and Heroic Games Launcher."
