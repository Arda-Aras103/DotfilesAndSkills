#!/usr/bin/env bash
set -euo pipefail

SCRIPT_PATH="$(readlink -f "${BASH_SOURCE[0]}")"
REPO_ROOT="$(cd "$(dirname "$SCRIPT_PATH")/../.." && pwd)"
WALL_ROOT="${WALLPAPER_ROOT:-$HOME/Pictures/Wallpapers}"
RUNTIME_DIR="${XDG_RUNTIME_DIR:-/tmp}"
LOCK_FILE="$RUNTIME_DIR/wallpaper-cycle.lock"
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}"
STATE_FILE="$STATE_DIR/wallpaper-cycle.state"
CACHE_FILE="${XDG_CACHE_HOME:-$HOME/.cache}/wallpaper-cycle-accents.json"
OVERRIDES_FILE="$WALL_ROOT/accents.json"
DESKTOP_FILE="$HOME/.local/share/applications/wallpaper-cycle.desktop"

run_engine() {
  python3 - "$REPO_ROOT" "$WALL_ROOT" "$STATE_FILE" "$CACHE_FILE" "$@" <<'PY'
import colorsys
import concurrent.futures
import configparser
import json
import os
import pathlib
import re
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import urllib.parse
import zlib

USE_PYDBUS = os.environ.get("WALLPAPER_CYCLE_CLI_DBUS", "0") != "1"
if USE_PYDBUS:
    try:
        import dbus
        import dbus.lowlevel
    except Exception:
        USE_PYDBUS = False

ALGO_VERSION = 2
STATIC_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
LIVE_EXTS = {".webm", ".mp4", ".mkv", ".mov"}
MONO_FALLBACK_ACCENT = "#9aa5ce"
DEFAULT_ACCENT = "#7aa2f7"
DEFAULT_BORDER = "#414868"

ACCENT_SECTIONS = {
    "Colors:Button",
    "Colors:Complementary",
    "Colors:Header",
    "Colors:Selection",
    "Colors:Tooltip",
    "Colors:View",
    "Colors:Window",
}

NOTIFY_SECTIONS = (
    "Colors:Button",
    "Colors:Complementary",
    "Colors:Header",
    "Colors:Header Inactive",
    "Colors:Selection",
    "Colors:Tooltip",
    "Colors:View",
    "Colors:Window",
)

NOTIFY_KEYS = (
    "BackgroundAlternate",
    "BackgroundNormal",
    "DecorationFocus",
    "DecorationHover",
    "ForegroundActive",
    "ForegroundInactive",
    "ForegroundLink",
    "ForegroundNormal",
)

repo_root = pathlib.Path(sys.argv[1])
wall_root = pathlib.Path(sys.argv[2])
state_file = pathlib.Path(sys.argv[3])
cache_file = pathlib.Path(sys.argv[4])
action = sys.argv[5]
extra_args = sys.argv[6:]
home = pathlib.Path.home()

_session_bus = None
_system_bus = None


def log_warn(msg: str) -> None:
    print(f"[wallpaper-cycle] WARN: {msg}", file=sys.stderr)


def get_session_bus():
    global _session_bus
    if not USE_PYDBUS:
        return None
    if _session_bus is None:
        try:
            _session_bus = dbus.SessionBus()
        except Exception:
            return None
    return _session_bus


def get_system_bus():
    global _system_bus
    if not USE_PYDBUS:
        return None
    if _system_bus is None:
        try:
            _system_bus = dbus.SystemBus()
        except Exception:
            return None
    return _system_bus


def run_cmd(cmd: list[str], label: str) -> int:
    try:
        res = subprocess.run(
            cmd,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if res.returncode != 0:
            err = (res.stderr or res.stdout or "").strip()
            log_warn(f"{label} exited {res.returncode}" + (f": {err}" if err else ""))
        return res.returncode
    except FileNotFoundError:
        log_warn(f"{label}: command not found ({cmd[0]})")
        return 127
    except Exception as exc:
        log_warn(f"{label}: {exc}")
        return 1


def discover_wallpapers() -> list[pathlib.Path]:
    walls: list[pathlib.Path] = []
    static_dir = wall_root / "Static"
    live_dir = wall_root / "Live"
    if static_dir.is_dir():
        for p in sorted(static_dir.iterdir(), key=lambda x: x.name):
            if p.is_file() and p.suffix.lower() in STATIC_EXTS and not p.name.lower().startswith("reiayanami-"):
                walls.append(p)
    if live_dir.is_dir():
        for p in sorted(live_dir.iterdir(), key=lambda x: x.name):
            if p.is_file() and p.suffix.lower() in LIVE_EXTS:
                walls.append(p)
    return walls


def load_cache() -> dict:
    try:
        if cache_file.exists():
            data = json.loads(cache_file.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("version") == ALGO_VERSION:
                return data
    except Exception:
        pass
    return {"version": ALGO_VERSION, "entries": {}}


def normalize_hex(val: str) -> str | None:
    if not isinstance(val, str):
        return None
    s = val.strip()
    if s.startswith("#"):
        s = s[1:]
    if re.fullmatch(r"[0-9a-fA-F]{6}", s):
        return f"#{s.lower()}"
    return None


def overrides_path() -> pathlib.Path:
    return wall_root / "accents.json"


def load_overrides() -> dict[str, str]:
    p = overrides_path()
    if not p.exists():
        return {}
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            log_warn(f"accents.json must be a JSON object ({p})")
            return {}
        clean: dict[str, str] = {}
        for k, v in raw.items():
            if not isinstance(k, str) or k.startswith("_"):
                continue
            hx = normalize_hex(v)
            if hx is None:
                log_warn(f"accents.json invalid hex for '{k}': {v!r}")
                continue
            clean[k] = hx
        return clean
    except Exception as exc:
        log_warn(f"failed to parse {p}: {exc}")
        return {}


def save_overrides(overrides: dict[str, str]) -> None:
    p = overrides_path()
    write_text_atomic(p, json.dumps(overrides, indent=2, sort_keys=True) + "\n")
    try:
        os.chmod(p, 0o644)
    except OSError:
        pass


def lookup_override(path: pathlib.Path, overrides: dict[str, str]) -> str | None:
    if not overrides:
        return None
    resolved = path.resolve()
    try:
        rel = str(resolved.relative_to(wall_root.resolve()))
        if rel in overrides:
            return overrides[rel]
    except ValueError:
        pass
    if path.name in overrides:
        return overrides[path.name]
    return None


def save_cache(data: dict) -> None:
    try:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = cache_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        tmp.replace(cache_file)
    except Exception:
        pass


def probe_video_seek(path: pathlib.Path) -> float:
    try:
        out = subprocess.check_output(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(path),
            ],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        dur = float(out)
        if dur > 0:
            return min(2.0, max(0.2, dur * 0.25))
    except Exception:
        pass
    return 1.0


def extract_frame_rgb(path: pathlib.Path) -> bytes | None:
    ext = path.suffix.lower()
    attempts: list[list[str]] = []
    if ext in LIVE_EXTS:
        seek = probe_video_seek(path)
        attempts.append(["ffmpeg", "-v", "error", "-ss", f"{seek:.2f}", "-i", str(path)])
        attempts.append(["ffmpeg", "-v", "error", "-i", str(path)])
    else:
        attempts.append(["ffmpeg", "-v", "error", "-i", str(path)])

    for base in attempts:
        cmd = base + ["-frames:v", "1", "-vf", "scale=96:54", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        try:
            raw = subprocess.check_output(cmd, stderr=subprocess.DEVNULL)
            if len(raw) >= 3:
                return raw
        except Exception:
            continue
    return None


def compute_accent_from_rgb(raw: bytes) -> str:
    total_px = len(raw) // 3
    if total_px == 0:
        return DEFAULT_ACCENT

    num_bins = 36
    bins = [0.0] * num_bins
    bin_rgb = [[0.0, 0.0, 0.0] for _ in range(num_bins)]
    colored_px = 0

    for i in range(0, total_px * 3, 3):
        r, g, b = raw[i] / 255.0, raw[i + 1] / 255.0, raw[i + 2] / 255.0
        h, s, v = colorsys.rgb_to_hsv(r, g, b)
        if s < 0.18 or v < 0.12 or v > 0.99:
            continue
        colored_px += 1
        w = (s ** 1.25) * (v ** 0.55)
        idx = int(h * num_bins) % num_bins
        bins[idx] += w
        bin_rgb[idx][0] += r * w
        bin_rgb[idx][1] += g * w
        bin_rgb[idx][2] += b * w

    if colored_px < max(12, int(total_px * 0.015)):
        return MONO_FALLBACK_ACCENT

    smoothed = [
        bins[(i - 1) % num_bins] * 0.25 + bins[i] + bins[(i + 1) % num_bins] * 0.25
        for i in range(num_bins)
    ]
    best = max(range(num_bins), key=lambda i: smoothed[i])
    if bins[best] <= 0.0:
        return MONO_FALLBACK_ACCENT

    r, g, b = [c / bins[best] for c in bin_rgb[best]]
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    s = max(0.48, min(0.78, s))
    v = max(0.80, min(0.96, v))
    rr, gg, bb = colorsys.hsv_to_rgb(h, s, v)
    return f"#{int(rr * 255):02x}{int(gg * 255):02x}{int(bb * 255):02x}"


def extract_accent(
    path: pathlib.Path,
    cache: dict,
    overrides: dict[str, str] | None = None,
    force: bool = False,
) -> tuple[str, bool, bool]:
    override = lookup_override(path, overrides or {})
    if override is not None:
        return override, False, True

    resolved = path.resolve()
    key = str(resolved)
    try:
        st = resolved.stat()
        sig = [st.st_mtime_ns, st.st_size]
    except OSError:
        return DEFAULT_ACCENT, False, False

    entries = cache.setdefault("entries", {})
    if not force:
        cached = entries.get(key)
        if isinstance(cached, dict) and cached.get("sig") == sig and isinstance(cached.get("accent"), str):
            return cached["accent"], False, False

    raw = extract_frame_rgb(resolved)
    accent = compute_accent_from_rgb(raw) if raw else DEFAULT_ACCENT
    entries[key] = {"sig": sig, "accent": accent}
    return accent, True, False


def plasmashell_eval(js: str, label: str) -> None:
    bus = get_session_bus()
    if bus is not None:
        try:
            obj = bus.get_object("org.kde.plasmashell", "/PlasmaShell")
            iface = dbus.Interface(obj, "org.kde.PlasmaShell")
            iface.evaluateScript(js)
            return
        except Exception as exc:
            log_warn(f"{label} pydbus fallback: {exc}")
    run_cmd(
        ["dbus-send", "--session", "--type=method_call",
         "--dest=org.kde.plasmashell", "/PlasmaShell",
         "org.kde.PlasmaShell.evaluateScript", f"string:{js}"],
        label,
    )


def apply_wallpaper(path: pathlib.Path) -> None:
    resolved = path.resolve()
    ext = resolved.suffix.lower()
    file_url = "file://" + urllib.parse.quote(str(resolved), safe="/:")

    if ext in LIVE_EXTS:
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
            'var p="luisbocanegra.smart.video.wallpaper.reborn";'
            'var switched=(d.wallpaperPlugin!==p);'
            'if(switched){d.wallpaperPlugin=p;}'
            'd.currentConfigGroup=["Wallpaper",p,"General"];'
            f'd.writeConfig("VideoUrls",{json.dumps(video_urls)});'
            f'd.writeConfig("LastVideo",{json.dumps(file_url)});'
            'if(switched){'
            'd.writeConfig("EffectsPauseVideo","overview,windowview");'
            'd.writeConfig("ScreenOffPausesVideo","true");'
            'd.writeConfig("PauseBatteryLevel","20");'
            '}'
            '});'
        )
        plasmashell_eval(js, "plasmashell(video)")
    else:
        js = (
            'desktops().forEach(function(d){'
            'if(d.wallpaperPlugin!=="org.kde.image"){d.wallpaperPlugin="org.kde.image";}'
            'd.currentConfigGroup=["Wallpaper","org.kde.image","General"];'
            f'd.writeConfig("Image",{json.dumps(file_url)});'
            '});'
        )
        plasmashell_eval(js, "plasmashell(static)")


def sync_lockscreen(path: pathlib.Path) -> None:
    resolved = path.resolve()
    if resolved.suffix.lower() in LIVE_EXTS:
        return
    file_url = "file://" + urllib.parse.quote(str(resolved), safe="/:")
    rc = home / ".config/kscreenlockerrc"
    try:
        if rc.exists():
            txt = rc.read_text(encoding="utf-8")
            sec_hdr = "[Greeter][Wallpaper][org.kde.image][General]"
            if sec_hdr in txt:
                lines = txt.splitlines()
                out = []
                in_greeter = False
                in_img = False
                wrote_img = False
                wrote_plug = False
                for ln in lines:
                    s = ln.strip()
                    if s.startswith("[") and s.endswith("]"):
                        if in_img and not wrote_img:
                            out.append(f"Image={file_url}")
                            wrote_img = True
                        if in_greeter and not wrote_plug:
                            out.append("WallpaperPlugin=org.kde.image")
                            wrote_plug = True
                        in_greeter = (s == "[Greeter]")
                        in_img = (s == sec_hdr)
                        out.append(ln)
                        continue
                    if in_img and ln.startswith("Image="):
                        out.append(f"Image={file_url}")
                        wrote_img = True
                        continue
                    if in_greeter and ln.startswith("WallpaperPlugin="):
                        out.append("WallpaperPlugin=org.kde.image")
                        wrote_plug = True
                        continue
                    out.append(ln)
                if in_img and not wrote_img:
                    out.append(f"Image={file_url}")
                if in_greeter and not wrote_plug:
                    out.append("WallpaperPlugin=org.kde.image")
                tmp = rc.with_suffix(".tmp")
                tmp.write_text("\n".join(out) + "\n", encoding="utf-8")
                tmp.replace(rc)
                return
    except Exception:
        pass
    run_cmd(
        ["kwriteconfig6", "--file", "kscreenlockerrc",
         "--group", "Greeter", "--group", "Wallpaper", "--group", "org.kde.image", "--group", "General",
         "--key", "Image", file_url],
        "kscreenlockerrc(Image)",
    )
    run_cmd(
        ["kwriteconfig6", "--file", "kscreenlockerrc",
         "--group", "Greeter", "--key", "WallpaperPlugin", "org.kde.image"],
        "kscreenlockerrc(Plugin)",
    )


def emit_kde_color_signals() -> bool:
    """Emit BOTH KGlobalSettings.notifyChange (Qt Widgets/Dolphin) AND kconfig.notify.ConfigChanged (PlasmaShell/Kirigami)."""
    bus = get_session_bus()
    if bus is not None:
        try:
            m1 = dbus.lowlevel.SignalMessage("/KGlobalSettings", "org.kde.KGlobalSettings", "notifyChange")
            m1.append(dbus.Int32(0), dbus.Int32(0), signature="ii")
            bus.send_message(m1)

            m2 = dbus.lowlevel.SignalMessage("/kdeglobals", "org.kde.kconfig.notify", "ConfigChanged")
            key_arr = [dbus.ByteArray(k.encode()) for k in NOTIFY_KEYS]
            payload = dbus.Dictionary(
                {sec: dbus.Array(key_arr, signature="ay") for sec in NOTIFY_SECTIONS},
                signature="saay",
            )
            m2.append(payload, signature="a{saay}")
            bus.send_message(m2)
            bus.flush()
            return True
        except Exception as exc:
            log_warn(f"pydbus kde signals: {exc}")

    rc = run_cmd(
        ["dbus-send", "--session", "--type=signal",
         "/KGlobalSettings", "org.kde.KGlobalSettings.notifyChange",
         "int32:0", "int32:0"],
        "KGlobalSettings.notifyChange",
    )
    return rc == 0


def apply_kde_accent_fast(accent: str) -> bool:
    """Patch ~/.config/kdeglobals directly and emit full KDE color signals (~2ms vs ~200ms plasma-apply-colorscheme)."""
    kg = home / ".config/kdeglobals"
    if not kg.exists():
        return False
    txt = kg.read_text(encoding="utf-8")
    if "ColorScheme=TokyoNight" not in txt or "[Colors:Selection]" not in txt:
        return False

    h = accent.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    acc_str = f"{r},{g},{b}"

    sel_rgb = (int(0.70 * r + 0.30 * 26), int(0.70 * g + 0.30 * 27), int(0.70 * b + 0.30 * 38))
    btn_rgb = (int(0.70 * r + 0.30 * 36), int(0.70 * g + 0.30 * 40), int(0.70 * b + 0.30 * 59))
    lnk_rgb = (int(0.55 * r + 0.45 * 255), int(0.55 * g + 0.45 * 255), int(0.55 * b + 0.45 * 255))
    sel_str = f"{sel_rgb[0]},{sel_rgb[1]},{sel_rgb[2]}"
    btn_str = f"{btn_rgb[0]},{btn_rgb[1]},{btn_rgb[2]}"
    lnk_str = f"{lnk_rgb[0]},{lnk_rgb[1]},{lnk_rgb[2]}"
    lum = (0.299 * sel_rgb[0] + 0.587 * sel_rgb[1] + 0.114 * sel_rgb[2]) / 255.0
    sel_fg = "0,0,0" if lum > 0.55 else "255,255,255"

    out_lines: list[str] = []
    sec = ""
    for line in txt.splitlines():
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            sec = s[1:-1]
            out_lines.append(line)
            continue
        if sec in ACCENT_SECTIONS and "=" in line:
            key = line.split("=", 1)[0]
            if key in ("DecorationFocus", "DecorationHover", "ForegroundActive"):
                out_lines.append(f"{key}={acc_str}")
                continue
            if key == "ForegroundLink":
                out_lines.append(f"{key}={lnk_str}")
                continue
            if sec == "Colors:Selection" and key in ("BackgroundNormal", "BackgroundAlternate"):
                out_lines.append(f"{key}={sel_str}")
                continue
            if sec == "Colors:Selection" and key in ("ForegroundNormal", "ForegroundInactive"):
                out_lines.append(f"{key}={sel_fg}")
                continue
            if sec == "Colors:Button" and key == "BackgroundAlternate":
                out_lines.append(f"{key}={btn_str}")
                continue
        out_lines.append(line)

    tmp = kg.with_suffix(".tmp")
    tmp.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    tmp.replace(kg)
    return emit_kde_color_signals()


def sync_asus_rgb(accent: str) -> None:
    rgb_hex = accent.lstrip("#")
    if not re.fullmatch(r"[0-9a-fA-F]{6}", rgb_hex):
        return
    r, g, b = int(rgb_hex[0:2], 16), int(rgb_hex[2:4], 16), int(rgb_hex[4:6], 16)
    sys_bus = get_system_bus()
    if sys_bus is not None:
        try:
            obj = sys_bus.get_object("xyz.ljones.Asusd", "/xyz/ljones/aura/tuf")
            props = dbus.Interface(obj, "org.freedesktop.DBus.Properties")
            val = dbus.Struct((
                dbus.UInt32(0),
                dbus.UInt32(0),
                dbus.Struct((dbus.Byte(r), dbus.Byte(g), dbus.Byte(b)), signature="yyy"),
                dbus.Struct((dbus.Byte(0), dbus.Byte(0), dbus.Byte(0)), signature="yyy"),
                dbus.String("Med"),
                dbus.String("Right"),
            ), signature="uu(yyy)(yyy)ss")
            props.Set("xyz.ljones.Aura", "LedModeData", val)
            return
        except Exception:
            pass
    if shutil.which("asusctl"):
        run_cmd(["asusctl", "aura", "effect", "static", "-c", rgb_hex], "asusctl")


def signal_proc_by_comm(comm_name: str, sig: int) -> bool:
    """Send a signal to user-owned processes matching /proc/<pid>/comm without spawning pkill."""
    uid = os.getuid()
    sent = False
    try:
        for entry in os.scandir("/proc"):
            if not entry.name.isdigit():
                continue
            try:
                if os.stat(entry.path).st_uid != uid:
                    continue
                comm = pathlib.Path(entry.path, "comm").read_text(encoding="utf-8").strip()
                if comm == comm_name:
                    os.kill(int(entry.name), sig)
                    sent = True
            except OSError:
                continue
    except OSError:
        pass
    return sent


def signal_kitty_reload() -> None:
    """Send SIGUSR1 to kitty processes via /proc without spawning pkill."""
    sent = signal_proc_by_comm("kitty", signal.SIGUSR1)
    if not sent and not USE_PYDBUS and shutil.which("pkill"):
        subprocess.run(["pkill", "-USR1", "-x", "kitty"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def sync_panel_colorizer(panel_border: str, use_system_focus: bool) -> None:
    """Bind Panel Colorizer border to Kirigami focusColor once; zero disk/D-Bus work on steady-state cycles."""
    pc_json = home / ".config/panel-colorizer/presets/TokyoNight/settings.json"
    if not pc_json.exists():
        return

    try:
        data = json.loads(pc_json.read_text(encoding="utf-8"))
        gs = data.get("globalSettings", data)
        w_border = gs.get("widgets", {}).get("normal", {}).get("border", {}).get("color", {})
        if isinstance(w_border, dict):
            if use_system_focus:
                if (
                    w_border.get("sourceType") == 1
                    and w_border.get("systemColor") == "focusColor"
                    and w_border.get("systemColorSet") == "View"
                ):
                    return
            else:
                if w_border.get("sourceType") == 0 and w_border.get("custom") == panel_border:
                    return

        desired_source = 1 if use_system_focus else 0

        def patch_border(obj):
            if not isinstance(obj, dict):
                return
            for k, v in obj.items():
                if k == "border" and isinstance(v, dict) and isinstance(v.get("color"), dict):
                    c = v["color"]
                    c["sourceType"] = desired_source
                    c["custom"] = panel_border
                    c["list"] = [panel_border]
                    if use_system_focus:
                        c["systemColor"] = "focusColor"
                        c["systemColorSet"] = "View"
                else:
                    patch_border(v)

        patch_border(data)
        pc_json.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        target_color_obj = gs.get("widgets", {}).get("normal", {}).get("border", {}).get("color")
        if isinstance(target_color_obj, dict):
            payload = json.dumps(target_color_obj, separators=(",", ":"))
            prop_str = f"widgets.normal.border.color {payload}"
            bus = get_session_bus()
            if bus is not None:
                try:
                    msg = dbus.lowlevel.SignalMessage("/preset", "luisbocanegra.panel.colorizer.all", "property")
                    msg.append(dbus.String(prop_str), signature="s")
                    bus.send_message(msg)
                    bus.flush()
                    return
                except Exception:
                    pass
            run_cmd(
                ["dbus-send", "--session", "--type=signal", "/preset",
                 "luisbocanegra.panel.colorizer.all.property",
                 f"string:{prop_str}"],
                "panel-colorizer(border.color)",
            )
    except Exception as exc:
        log_warn(f"panel-colorizer settings.json: {exc}")


def hex_to_rgb(accent: str) -> tuple[int, int, int]:
    h = accent.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def blend_hex(c1: tuple[int, int, int], c2: tuple[int, int, int], weight1: float) -> str:
    w2 = 1.0 - weight1
    r = max(0, min(255, int(round(c1[0] * weight1 + c2[0] * w2))))
    g = max(0, min(255, int(round(c1[1] * weight1 + c2[1] * w2))))
    b = max(0, min(255, int(round(c1[2] * weight1 + c2[2] * w2))))
    return f"#{r:02x}{g:02x}{b:02x}"


def accent_light_hex(accent: str, is_reset: bool = False) -> str:
    if is_reset:
        return "#7dcfff"
    return blend_hex(hex_to_rgb(accent), (255, 255, 255), 0.55)


def accent_muted_border_hex(accent: str, is_reset: bool = False) -> str:
    if is_reset:
        return DEFAULT_BORDER
    return blend_hex(hex_to_rgb(accent), (36, 40, 59), 0.45)


def strip_jsonc(text: str) -> str:
    out: list[str] = []
    i, n = 0, len(text)
    in_str = False
    esc = False
    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
        elif ch == "/" and i + 1 < n and text[i + 1] == "/":
            i += 2
            while i < n and text[i] != "\n":
                i += 1
        elif ch == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i += 2
        else:
            out.append(ch)
            i += 1
    return re.sub(r",(\s*[}\]])", r"\1", "".join(out))


def ensure_symlink(target: pathlib.Path, link_path: pathlib.Path) -> None:
    link_path.parent.mkdir(parents=True, exist_ok=True)
    if link_path.is_symlink():
        try:
            if pathlib.Path(os.readlink(link_path)) == target:
                return
        except OSError:
            pass
        link_path.unlink()
    elif link_path.exists():
        shutil.rmtree(link_path)
    link_path.symlink_to(target)


def read_kde_cursor_cfg() -> tuple[str, int]:
    rc = home / ".config/kcminputrc"
    theme = ""
    size = 24
    if not rc.exists():
        return theme, size
    in_mouse = False
    try:
        for raw_ln in rc.read_text(encoding="utf-8").splitlines():
            s = raw_ln.strip()
            if s.startswith("[") and s.endswith("]"):
                in_mouse = (s == "[Mouse]")
                continue
            if in_mouse and "=" in raw_ln:
                k, v = raw_ln.split("=", 1)
                k = k.strip()
                v = v.strip()
                if k == "cursorTheme":
                    theme = v
                elif k == "cursorSize" and v.isdigit():
                    size = int(v)
    except Exception:
        pass
    return theme, size


def ensure_cursor_theme_built(accent: str, is_reset: bool = False) -> str | None:
    icon_dir = home / ".local/share/icons"
    legacy_dir = home / ".icons"
    base_dir = icon_dir / "Bibata-Modern-Ice"
    builder = repo_root / "scripts/rice/build-cursors.py"

    if is_reset or accent.lower() == DEFAULT_ACCENT:
        theme_name = "Bibata-Tokyo-Night"
        theme_dir = icon_dir / theme_name
        if not (theme_dir / "cursors").is_dir():
            if not (base_dir / "cursors").is_dir() or not builder.is_file():
                return None
            rc = run_cmd(
                [sys.executable, str(builder), "--base", str(base_dir), "--out-dir", str(icon_dir),
                 "--legacy-dir", str(legacy_dir), "--skip-custom"],
                "build-cursors(default)",
            )
            if rc != 0 or not (theme_dir / "cursors").is_dir():
                return None
        ensure_symlink(theme_dir, legacy_dir / theme_name)
        return theme_name

    slug = accent.lstrip("#").lower()
    theme_name = f"Bibata-Tokyo-{slug}"
    theme_dir = icon_dir / theme_name
    if not (theme_dir / "cursors").is_dir():
        if not (base_dir / "cursors").is_dir() or not builder.is_file():
            return None
        rc = run_cmd(
            [sys.executable, str(builder), "--base", str(base_dir), "--out-dir", str(icon_dir),
             "--legacy-dir", str(legacy_dir), "--accent", accent, "--theme-name", theme_name,
             "--max-size", "48", "--skip-custom"],
            f"build-cursors({theme_name})",
        )
        if rc != 0 or not (theme_dir / "cursors").is_dir():
            return None
    ensure_symlink(theme_dir, legacy_dir / theme_name)
    return theme_name


def sync_cursor(accent: str, is_reset: bool = False) -> None:
    theme_name = ensure_cursor_theme_built(accent, is_reset=is_reset)
    if not theme_name:
        return

    cur_theme, cur_size = read_kde_cursor_cfg()
    if cur_theme != theme_name:
        if shutil.which("plasma-apply-cursortheme"):
            rc = run_cmd(["plasma-apply-cursortheme", theme_name, "--size", str(cur_size)], "plasma-apply-cursortheme")
            if rc != 0:
                run_cmd(
                    ["kwriteconfig6", "--file", "kcminputrc", "--group", "Mouse", "--key", "cursorTheme", theme_name, "--notify"],
                    "kcminputrc(cursorTheme)",
                )
        else:
            run_cmd(
                ["kwriteconfig6", "--file", "kcminputrc", "--group", "Mouse", "--key", "cursorTheme", theme_name, "--notify"],
                "kcminputrc(cursorTheme)",
            )

    if shutil.which("gsettings"):
        subprocess.run(
            ["gsettings", "set", "org.gnome.desktop.interface", "cursor-theme", theme_name],
            check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

    for ver in ("gtk-3.0", "gtk-4.0"):
        ini = home / ".config" / ver / "settings.ini"
        if ini.exists():
            try:
                txt = ini.read_text(encoding="utf-8")
                if re.search(r"(?m)^gtk-cursor-theme-name=", txt):
                    new_txt = re.sub(r"(?m)^gtk-cursor-theme-name=.*$", f"gtk-cursor-theme-name={theme_name}", txt)
                elif "[Settings]" in txt:
                    new_txt = txt.replace("[Settings]", f"[Settings]\ngtk-cursor-theme-name={theme_name}", 1)
                else:
                    new_txt = txt.rstrip() + f"\n[Settings]\ngtk-cursor-theme-name={theme_name}\n"
                if new_txt != txt:
                    write_text_atomic(ini, new_txt)
            except Exception as exc:
                log_warn(f"{ver}/settings.ini cursor: {exc}")

    default_idx = home / ".icons/default/index.theme"
    try:
        want = f"[Icon Theme]\nInherits={theme_name}\n"
        if not default_idx.exists() or default_idx.read_text(encoding="utf-8") != want:
            write_text_atomic(default_idx, want)
    except Exception as exc:
        log_warn(f"~/.icons/default/index.theme: {exc}")


def sync_starship(accent: str, accent_light: str) -> None:
    p = home / ".config/starship.toml"
    if not p.exists():
        return
    try:
        txt = p.read_text(encoding="utf-8")
        out: list[str] = []
        sec = ""
        for ln in txt.splitlines():
            s = ln.strip()
            if s.startswith("[") and s.endswith("]"):
                sec = s[1:-1].strip()
                out.append(ln)
                continue
            if sec == "directory" and s.startswith("style"):
                ln = re.sub(r'#[0-9a-fA-F]{6}', accent, ln, count=1)
            elif sec == "character" and s.startswith("success_symbol"):
                ln = re.sub(r'#[0-9a-fA-F]{6}', accent_light, ln, count=1)
            out.append(ln)
        new_txt = "\n".join(out) + "\n"
        if new_txt != txt:
            write_text_atomic(p, new_txt)
    except Exception as exc:
        log_warn(f"starship.toml: {exc}")


def sync_btop(accent: str, accent_light: str, div_border: str) -> None:
    p = home / ".config/btop/themes/tokyo-night.theme"
    if not p.exists():
        return
    primary_keys = {"hi_fg", "cpu_box", "cpu_start", "cached_mid", "used_start", "download_mid", "process_start"}
    light_keys = {"selected_fg", "graph_text", "proc_misc", "proc_box", "cpu_mid", "cached_start", "download_start", "process_mid"}
    try:
        txt = p.read_text(encoding="utf-8")
        out: list[str] = []
        for ln in txt.splitlines():
            m = re.match(r'^(theme\[([^\]]+)\]=")#[0-9a-fA-F]{6}(".*)$', ln)
            if m:
                prefix, key, suffix = m.group(1), m.group(2), m.group(3)
                if key in primary_keys:
                    ln = f"{prefix}{accent}{suffix}"
                elif key in light_keys:
                    ln = f"{prefix}{accent_light}{suffix}"
                elif key == "div_line":
                    ln = f"{prefix}{div_border}{suffix}"
            out.append(ln)
        new_txt = "\n".join(out) + "\n"
        if new_txt != txt:
            write_text_atomic(p, new_txt)
        signal_proc_by_comm("btop", signal.SIGUSR2)
    except Exception as exc:
        log_warn(f"btop theme: {exc}")


def sync_mpv(accent: str) -> None:
    p = home / ".config/mpv/script-opts/uosc.conf"
    if not p.exists():
        return
    try:
        txt = p.read_text(encoding="utf-8")
        new_txt = re.sub(r"(\bforeground=)[0-9a-fA-F]{6}\b", rf"\g<1>{accent.lstrip('#')}", txt)
        if new_txt != txt:
            write_text_atomic(p, new_txt)
    except Exception as exc:
        log_warn(f"mpv uosc.conf: {exc}")


def sync_steam(accent: str, accent_light: str) -> None:
    candidates = [
        home / ".local/share/Steam/steamui/adwaita/custom.css",
        home / ".var/app/com.valvesoftware.Steam/.local/share/Steam/steamui/adwaita/custom.css",
    ]
    for p in candidates:
        if not p.exists():
            continue
        try:
            txt = p.read_text(encoding="utf-8")
            new_txt = re.sub(
                r"(--adw-accent-bg-(?:light|dark):\s*)#[0-9a-fA-F]{6}",
                rf"\g<1>{accent}",
                txt,
            )
            new_txt = re.sub(
                r"(--adw-user-online:\s*)#[0-9a-fA-F]{6}",
                rf"\g<1>{accent_light}",
                new_txt,
            )
            if new_txt != txt:
                write_text_atomic(p, new_txt)
        except Exception as exc:
            log_warn(f"steam custom.css ({p}): {exc}")


def discover_zen_profiles() -> list[pathlib.Path]:
    bases = [
        home / ".zen",
        home / ".var/app/app.zen_browser.zen/.zen",
        home / ".var/app/io.github.zen_browser.zen/.zen",
    ]
    found: list[pathlib.Path] = []
    seen: set[pathlib.Path] = set()
    for base in bases:
        if not base.is_dir():
            continue
        ini = base / "profiles.ini"
        if ini.is_file():
            try:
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
                    full = (base / p) if is_rel else pathlib.Path(p).expanduser()
                    if full.is_dir():
                        res = full.resolve()
                        if res not in seen:
                            seen.add(res)
                            found.append(full)
            except Exception:
                pass
        for child in sorted(base.iterdir()):
            if child.is_dir() and ((child / "chrome/userChrome.css").is_file() or (child / "user.js").is_file()):
                res = child.resolve()
                if res not in seen:
                    seen.add(res)
                    found.append(child)
    return found


def sync_zen(accent: str) -> None:
    r, g, b = hex_to_rgb(accent)
    for prof in discover_zen_profiles():
        uc = prof / "chrome/userChrome.css"
        if uc.is_file():
            try:
                txt = uc.read_text(encoding="utf-8")
                new_txt = re.sub(
                    r"(--zen-(?:primary-color|colors-primary):\s*)#[0-9a-fA-F]{6}",
                    rf"\g<1>{accent}",
                    txt,
                )
                new_txt = re.sub(
                    r'(#urlbar\[focused="true"\]\s*>\s*#urlbar-background\s*\{\s*border-color:\s*)#[0-9a-fA-F]{6}',
                    rf"\g<1>{accent}",
                    new_txt,
                )
                new_txt = re.sub(
                    r"(outline:\s*1px solid rgba\()\d+,\s*\d+,\s*\d+(,\s*0\.55\))",
                    rf"\g<1>{r}, {g}, {b}\g<2>",
                    new_txt,
                )
                if new_txt != txt:
                    write_text_atomic(uc, new_txt)
            except Exception as exc:
                log_warn(f"zen userChrome.css ({uc}): {exc}")

        ujs = prof / "user.js"
        if ujs.is_file():
            try:
                txt = ujs.read_text(encoding="utf-8")
                new_txt = re.sub(
                    r'(user_pref\("zen\.theme\.accent-color",\s*")#[0-9a-fA-F]{6}("\);)',
                    rf"\g<1>{accent}\g<2>",
                    txt,
                )
                if new_txt != txt:
                    write_text_atomic(ujs, new_txt)
            except Exception as exc:
                log_warn(f"zen user.js ({ujs}): {exc}")


def discover_thunderbird_profiles() -> list[pathlib.Path]:
    bases = [
        home / ".config/thunderbird",
        home / ".thunderbird",
    ]
    found: list[pathlib.Path] = []
    seen: set[pathlib.Path] = set()
    for base in bases:
        if not base.is_dir():
            continue
        for child in base.iterdir():
            if child.is_dir() and (child / "chrome/userChrome.css").is_file():
                res = child.resolve()
                if res not in seen:
                    seen.add(res)
                    found.append(child)
    return found


def sync_thunderbird(accent: str) -> None:
    r, g, b = hex_to_rgb(accent)
    for prof in discover_thunderbird_profiles():
        uc = prof / "chrome/userChrome.css"
        try:
            txt = uc.read_text(encoding="utf-8")
            new_txt = re.sub(
                r"(--tn-accent:\s*)#[0-9a-fA-F]{6}",
                rf"\g<1>{accent}",
                txt,
            )
            new_txt = re.sub(
                r"(--tn-accent-rgb:\s*)\d+,\s*\d+,\s*\d+",
                rf"\g<1>{r}, {g}, {b}",
                new_txt,
            )
            if new_txt != txt:
                write_text_atomic(uc, new_txt)
        except Exception as exc:
            log_warn(f"thunderbird userChrome.css ({uc}): {exc}")


def sync_zed(accent: str) -> None:
    p = home / ".config/zed/settings.json"
    if not p.exists():
        return
    try:
        raw = p.read_text(encoding="utf-8").strip()
        if not raw:
            return
        data = json.loads(strip_jsonc(raw))
        if not isinstance(data, dict):
            return
        overrides = data.get("experimental.theme_overrides")
        if not isinstance(overrides, dict):
            return
        changed = False
        for k in ("text.accent", "border.focused", "icon.accent"):
            if overrides.get(k) != accent:
                overrides[k] = accent
                changed = True
        if changed:
            write_text_atomic(p, json.dumps(data, indent=2) + "\n")
    except Exception as exc:
        log_warn(f"zed settings.json: {exc}")


def make_solid_png_bytes(rgb: tuple[int, int, int]) -> bytes:
    r, g, b = rgb
    row = b"\x00" + bytes((r, g, b)) * 2
    raw = row * 2

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def sync_boot_themes(accent: str, do_sddm: bool = True, do_plymouth: bool = True, is_reset: bool = False) -> list[str]:
    use_sudo = os.environ.get("WALLPAPER_CYCLE_NO_SUDO", "0") != "1"
    sddm_dir = pathlib.Path(os.environ.get("SDDM_THEME_DIR", "/usr/share/sddm/themes/cyber-wireframe"))
    ply_dir = pathlib.Path(os.environ.get("PLYMOUTH_THEME_DIR", "/usr/share/plymouth/themes/cyber-tokyo"))
    updated: list[str] = []

    def install_file(src: pathlib.Path, dst: pathlib.Path) -> None:
        if use_sudo:
            subprocess.run(["sudo", "install", "-m", "644", str(src), str(dst)], check=True)
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)

    if do_sddm and sddm_dir.is_dir():
        user_conf = sddm_dir / "theme.conf.user"
        bak_conf = sddm_dir / "theme.conf.user.rice.bak"
        existing = user_conf.read_text(encoding="utf-8") if user_conf.is_file() else "[General]\n"
        if user_conf.is_file() and not bak_conf.exists():
            if use_sudo:
                subprocess.run(["sudo", "cp", "-f", str(user_conf), str(bak_conf)], check=True)
            else:
                shutil.copyfile(user_conf, bak_conf)

        lines = existing.splitlines()
        if not any(ln.strip() == "[General]" for ln in lines):
            lines.insert(0, "[General]")
        found_wire = False
        new_lines: list[str] = []
        for ln in lines:
            if ln.strip().startswith("WireframeColor="):
                new_lines.append(f"WireframeColor={accent}")
                found_wire = True
            else:
                new_lines.append(ln)
        if not found_wire:
            new_lines.append(f"WireframeColor={accent}")

        with tempfile.TemporaryDirectory() as td:
            tmp_conf = pathlib.Path(td) / "theme.conf.user"
            tmp_conf.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
            install_file(tmp_conf, user_conf)
        if use_sudo and shutil.which("restorecon"):
            subprocess.run(["sudo", "restorecon", str(user_conf)], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        updated.append(f"SDDM ({user_conf}: WireframeColor={accent})")

    if do_plymouth and ply_dir.is_dir():
        fill_rgb = (193, 156, 123) if is_reset else hex_to_rgb(accent)
        border_rgb = hex_to_rgb(DEFAULT_ACCENT) if is_reset else hex_to_rgb(accent_light_hex(accent, is_reset=False))
        r, g, b = hex_to_rgb(accent)
        rf, gf, bf = r / 255.0, g / 255.0, b / 255.0

        with tempfile.TemporaryDirectory() as td:
            td_path = pathlib.Path(td)
            fill_png = td_path / "bar-fill.png"
            border_png = td_path / "bar-border.png"
            fill_png.write_bytes(make_solid_png_bytes(fill_rgb))
            border_png.write_bytes(make_solid_png_bytes(border_rgb))
            install_file(fill_png, ply_dir / "bar-fill.png")
            install_file(border_png, ply_dir / "bar-border.png")

            script_dst = ply_dir / "cyber-tokyo.script"
            if script_dst.is_file():
                stxt = script_dst.read_text(encoding="utf-8")
                new_stxt = re.sub(
                    r'(Image\.Text\(prompt,\s*)[0-9.]+,\s*[0-9.]+,\s*[0-9.]+(,\s*1\.0)',
                    rf"\g<1>{rf:.3f}, {gf:.3f}, {bf:.3f}\g<2>",
                    stxt,
                )
                if new_stxt != stxt:
                    tmp_sc = td_path / "cyber-tokyo.script"
                    tmp_sc.write_text(new_stxt, encoding="utf-8")
                    install_file(tmp_sc, script_dst)

        if shutil.which("plymouth-set-default-theme"):
            cmd = (["sudo"] if use_sudo else []) + ["plymouth-set-default-theme", "cyber-tokyo", "-R"]
            run_cmd(cmd, "plymouth-set-default-theme")
        updated.append(f"Plymouth ({ply_dir}: {accent})")

    return updated


def apply_accent(
    accent: str,
    panel_border: str | None = None,
    use_system_focus: bool = True,
    exact_plasma: bool = False,
    is_reset: bool = False,
) -> None:
    if not panel_border:
        panel_border = accent
    acc_light = accent_light_hex(accent, is_reset=is_reset)
    div_border = accent_muted_border_hex(accent, is_reset=is_reset)

    # 1. KDE Plasma + Kirigami + Portal + CyberClock (~2ms in-process; fallback to plasma-apply-colorscheme)
    if exact_plasma or not apply_kde_accent_fast(accent):
        run_cmd(["plasma-apply-colorscheme", "--accent-color", accent, "TokyoNight"], "plasma-apply-colorscheme")

    # 2. Panel Colorizer one-time binding check (0ms in steady state)
    sync_panel_colorizer(panel_border, use_system_focus=use_system_focus)

    # 3. ASUS TUF keyboard RGB (~5ms in-process system D-Bus)
    sync_asus_rgb(accent)

    # 4. XCursor (Bibata-Tokyo-<hex> cached per accent; Bibata-Tokyo-Night on default/reset)
    sync_cursor(accent, is_reset=is_reset)

    # 5. Kitty instant reload
    kitty_dir = home / ".config/kitty"
    if kitty_dir.exists():
        (kitty_dir / "accent.conf").write_text(
            f"# Dynamic wallpaper accent\nactive_tab_background {accent}\ncursor {accent}\n",
            encoding="utf-8",
        )
        kconf = kitty_dir / "kitty.conf"
        if kconf.exists():
            ktxt = kconf.read_text(encoding="utf-8")
            if "include accent.conf" not in ktxt:
                kconf.write_text(ktxt.rstrip() + "\ninclude accent.conf\n", encoding="utf-8")
        signal_kitty_reload()

    # 6. Terminal & TUI: Starship, btop, FZF, Lazygit
    sync_starship(accent, acc_light)
    sync_btop(accent, acc_light, div_border)

    fzf_theme = home / ".config/fzf/theme.sh"
    if fzf_theme.parent.exists():
        fzf_theme.write_text(
            f'export FZF_DEFAULT_OPTS="--color=bg+:#283457,bg:#1a1b26,spinner:#9ece6a,hl:{accent},fg:#c0caf5,header:{accent},info:#7dcfff,pointer:{accent},marker:#9ece6a,fg+:#c0caf5,prompt:{accent},hl+:#7dcfff,border:{panel_border}"\n',
            encoding="utf-8",
        )

    lg = home / ".config/lazygit/config.yml"
    if lg.exists():
        ltxt = lg.read_text(encoding="utf-8")
        ltxt = re.sub(r'(\bactiveBorderColor:\s*\n\s*-\s*)"#[0-9a-fA-F]{6}"', rf'\1"{accent}"', ltxt)
        ltxt = re.sub(r'(\boptionsTextColor:\s*\n\s*-\s*)"#[0-9a-fA-F]{6}"', rf'\1"{accent}"', ltxt)
        lg.write_text(ltxt, encoding="utf-8")

    # 7. GTK3/GTK4, Obsidian, Zen Browser, mpv/uosc, Steam, Zed
    for ver in ("gtk-3.0", "gtk-4.0"):
        gcss = home / ".config" / ver / "gtk.css"
        if gcss.exists():
            try:
                txt = gcss.read_text(encoding="utf-8")
                txt = re.sub(
                    r"(@define-color\s+accent_(?:color|bg_color)\s+)#[0-9a-fA-F]{6};",
                    rf"\g<1>{accent};",
                    txt,
                )
                gcss.write_text(txt, encoding="utf-8")
            except Exception as exc:
                log_warn(f"{ver}/gtk.css: {exc}")

    obs = repo_root / "notes/.obsidian/appearance.json"
    if obs.exists():
        try:
            data = json.loads(obs.read_text(encoding="utf-8"))
            data["accentColor"] = accent
            obs.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        except Exception as exc:
            log_warn(f"obsidian appearance.json: {exc}")

    sync_zen(accent)
    sync_thunderbird(accent)
    sync_mpv(accent)
    sync_steam(accent, acc_light)
    sync_zed(accent)


def write_text_atomic(path: pathlib.Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(path)


def resolve_target_wallpaper(query: str, walls: list[pathlib.Path]) -> pathlib.Path | None:
    cand = pathlib.Path(query).expanduser()
    if cand.is_file():
        return cand.resolve()
    rel = (wall_root / query).expanduser()
    if rel.is_file():
        return rel.resolve()
    exact = [w for w in walls if w.name == query]
    if len(exact) == 1:
        return exact[0].resolve()
    lower = query.lower()
    partial = [w for w in walls if lower in w.name.lower()]
    if len(partial) == 1:
        return partial[0].resolve()
    return None


if action in ("next", "prev", "sync", "set"):
    walls = discover_wallpapers()
    if not walls and action != "set":
        print(f"No wallpapers found under {wall_root}/{{Static,Live}}", file=sys.stderr)
        sys.exit(1)

    cur = state_file.read_text(encoding="utf-8").strip() if state_file.exists() else ""
    if action == "set":
        if not extra_args:
            print("Missing wallpaper path for 'set'", file=sys.stderr)
            sys.exit(1)
        chosen = resolve_target_wallpaper(extra_args[0], walls)
        if chosen is None or not chosen.is_file():
            print(f"Wallpaper not found: {extra_args[0]}", file=sys.stderr)
            sys.exit(1)
    elif action == "sync":
        chosen = pathlib.Path(cur) if cur and pathlib.Path(cur).is_file() else walls[0]
    else:
        idx = next((i for i, w in enumerate(walls) if str(w) == cur), -1)
        if action == "prev":
            next_idx = (idx - 1) % len(walls) if idx >= 0 else len(walls) - 1
        else:
            next_idx = (idx + 1) % len(walls)
        chosen = walls[next_idx]

    cache = load_cache()
    overrides = load_overrides()
    accent, cache_dirty, is_override = extract_accent(chosen, cache, overrides=overrides, force=(action == "sync"))
    if cache_dirty:
        save_cache(cache)

    if action != "sync":
        apply_wallpaper(chosen)
        write_text_atomic(state_file, str(chosen) + "\n")

    apply_accent(accent, use_system_focus=True, exact_plasma=(action == "sync"))
    sync_lockscreen(chosen)

    kind = "Canlı Video" if chosen.parent.name == "Live" else "Statik"
    suffix = " [override]" if is_override else ""
    print(f"Applied [{kind}] ({accent}{suffix}): {chosen}")

elif action == "set-accent":
    if not extra_args:
        print("Usage: wallpaper-cycle.sh set-accent <#rrggbb|auto> [wallpaper-name]", file=sys.stderr)
        sys.exit(1)
    raw_val = extra_args[0].strip()
    is_auto = raw_val.lower() == "auto"
    norm_hex = None if is_auto else normalize_hex(raw_val)
    if not is_auto and norm_hex is None:
        print(f"Invalid hex color: {raw_val!r} (expected #rrggbb or auto)", file=sys.stderr)
        sys.exit(1)

    walls = discover_wallpapers()
    cur_str = state_file.read_text(encoding="utf-8").strip() if state_file.exists() else ""
    cur_path = pathlib.Path(cur_str).resolve() if cur_str and pathlib.Path(cur_str).is_file() else None

    if len(extra_args) >= 2:
        target = resolve_target_wallpaper(extra_args[1], walls)
        if target is None:
            print(f"Wallpaper not found (or ambiguous): {extra_args[1]}", file=sys.stderr)
            sys.exit(1)
    else:
        if cur_path is None:
            print("No active wallpaper in state; specify a wallpaper name.", file=sys.stderr)
            sys.exit(1)
        target = cur_path

    overrides = load_overrides()
    rel_key = None
    try:
        rel_key = str(target.relative_to(wall_root.resolve()))
    except ValueError:
        pass

    if is_auto:
        removed = False
        for k in (target.name, rel_key):
            if k and k in overrides:
                del overrides[k]
                removed = True
        save_overrides(overrides)
        cache = load_cache()
        accent, cache_dirty, _ = extract_accent(target, cache, overrides=overrides, force=False)
        if cache_dirty:
            save_cache(cache)
        msg = f"Removed override for {target.name} (auto: {accent})" if removed else f"No override set for {target.name} (auto: {accent})"
    else:
        if rel_key and rel_key in overrides:
            del overrides[rel_key]
        overrides[target.name] = norm_hex
        save_overrides(overrides)
        accent = norm_hex
        msg = f"Set override for {target.name} -> {accent} ({overrides_path()})"

    if cur_path is not None and target == cur_path:
        apply_accent(accent, use_system_focus=True)
        print(f"{msg} [applied live]")
    else:
        print(msg)

elif action == "list":
    walls = discover_wallpapers()
    cache = load_cache()
    overrides = load_overrides()
    dirty = False
    for w in walls:
        accent, d, is_override = extract_accent(w, cache, overrides=overrides)
        dirty = dirty or d
        kind = "Live" if w.parent.name == "Live" else "Static"
        tag = f"[{kind}*]" if is_override else f"[{kind}]"
        print(f"{accent}  {tag:<9}  {w.name}")
    if dirty:
        save_cache(cache)

elif action == "prebuild-cursors":
    walls = discover_wallpapers()
    cache = load_cache()
    overrides = load_overrides()
    dirty = False
    accents: list[str] = []
    for w in walls:
        acc, d, _ = extract_accent(w, cache, overrides=overrides)
        dirty = dirty or d
        if acc not in accents:
            accents.append(acc)
    if dirty:
        save_cache(cache)

    icon_dir = home / ".local/share/icons"
    missing = [a for a in accents if a.lower() != DEFAULT_ACCENT and not (icon_dir / f"Bibata-Tokyo-{a.lstrip('#').lower()}" / "cursors").is_dir()]
    if not missing:
        print(f"All {len(accents)} cursor accent themes already cached.")
    else:
        workers = max(1, min(4, os.cpu_count() or 2, len(missing)))
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            built = [r for r in pool.map(ensure_cursor_theme_built, missing) if r]
        print(f"Prebuilt {len(built)} cursor theme(s): {', '.join(built)}")

elif action == "prune-cursors":
    walls = discover_wallpapers()
    cache = load_cache()
    overrides = load_overrides()
    keep = {f"Bibata-Tokyo-{extract_accent(w, cache, overrides=overrides)[0].lstrip('#').lower()}" for w in walls}
    cur_theme, _ = read_kde_cursor_cfg()
    if cur_theme:
        keep.add(cur_theme)
    pat = re.compile(r"^Bibata-Tokyo-[0-9a-f]{6}$")
    removed: list[str] = []
    for root_dir in (home / ".local/share/icons", home / ".icons"):
        if not root_dir.is_dir():
            continue
        for entry in sorted(root_dir.iterdir()):
            if pat.match(entry.name) and entry.name not in keep:
                if entry.is_symlink() or entry.is_file():
                    entry.unlink()
                else:
                    shutil.rmtree(entry)
                if entry.name not in removed:
                    removed.append(entry.name)
    print(f"Pruned {len(removed)} unused cursor theme(s)" + (f": {', '.join(removed)}" if removed else "."))

elif action == "sync-boot":
    do_sddm = True
    do_plymouth = True
    is_reset = False
    explicit_hex: str | None = None
    for tok in extra_args:
        if tok == "--sddm-only":
            do_plymouth = False
        elif tok == "--plymouth-only":
            do_sddm = False
        elif tok == "--reset":
            is_reset = True
            explicit_hex = DEFAULT_ACCENT
        else:
            hx = normalize_hex(tok)
            if hx is None:
                print(f"Usage: wallpaper-cycle.sh sync-boot [--sddm-only|--plymouth-only|--reset|<#rrggbb>]", file=sys.stderr)
                sys.exit(1)
            explicit_hex = hx

    if explicit_hex is not None:
        accent = explicit_hex
    else:
        walls = discover_wallpapers()
        cur = state_file.read_text(encoding="utf-8").strip() if state_file.exists() else ""
        chosen = pathlib.Path(cur) if cur and pathlib.Path(cur).is_file() else (walls[0] if walls else None)
        if chosen is not None:
            cache = load_cache()
            overrides = load_overrides()
            accent, dirty, _ = extract_accent(chosen, cache, overrides=overrides)
            if dirty:
                save_cache(cache)
        else:
            accent = DEFAULT_ACCENT

    updated = sync_boot_themes(accent, do_sddm=do_sddm, do_plymouth=do_plymouth, is_reset=is_reset)
    if updated:
        print("Synced boot themes: " + "; ".join(updated))
    else:
        print("No SDDM/Plymouth cyber themes found to update.")

elif action == "reset-accent":
    accent_conf = home / ".config/kitty/accent.conf"
    if accent_conf.exists():
        accent_conf.unlink()
    kconf = home / ".config/kitty/kitty.conf"
    if kconf.exists():
        lines = [ln for ln in kconf.read_text(encoding="utf-8").splitlines() if ln.strip() != "include accent.conf"]
        kconf.write_text("\n".join(lines) + "\n", encoding="utf-8")
    apply_accent(DEFAULT_ACCENT, DEFAULT_BORDER, use_system_focus=False, exact_plasma=True, is_reset=True)
    print(f"Accent reset to default Tokyo Night ({DEFAULT_ACCENT}).")
PY
}

cmd_locked() {
  exec 9>"$LOCK_FILE"
  flock -w 1 9 || exit 0
  run_engine "$@"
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
  rm -f "$DESKTOP_FILE" "$STATE_FILE" "$CACHE_FILE"
  kwriteconfig6 --file kglobalshortcutsrc --group "services" --group "wallpaper-cycle.desktop" --key "_launch" --delete 2>/dev/null || true
  kbuildsycoca6 --noincremental >/dev/null 2>&1 || true
  echo "Removed Meta+Shift+W shortcut."
}

case "${1:-next}" in
  next|prev|sync|reset-accent|prebuild-cursors|prune-cursors) cmd_locked "$1" ;;
  set) shift; cmd_locked set "$@" ;;
  set-accent) shift; cmd_locked set-accent "$@" ;;
  sync-boot) shift; cmd_locked sync-boot "$@" ;;
  list) run_engine list ;;
  install-shortcut) cmd_install_shortcut ;;
  remove-shortcut) cmd_remove_shortcut ;;
  *) echo "Usage: $(basename "$0") {next|prev|sync|set <path|name>|set-accent <#hex|auto> [name]|list|prebuild-cursors|prune-cursors|sync-boot [--sddm-only|--plymouth-only|--reset|<#hex>]|reset-accent|install-shortcut|remove-shortcut}" >&2; exit 1 ;;
esac
