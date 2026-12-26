#!/usr/bin/env python3
"""Automatic Game Mode controller & low-CPU watcher for Fedora / ASUS TUF A15.

Coordinates:
- Game detection via direct /proc scan (zero subprocess forks per poll)
- EasyEffects preset switching (CMF-Buds-2-Clarity <-> CMF-Buds-2-Cinema-Game)
  only when CMF Buds 2 is the active PipeWire output, syncing easyeffects-panel state
- ASUS power profile (asusctl) and optional CPU boost (cool/quiet mode)
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from typing import Any, Callable, Sequence

VALID_MODES = ("perf", "cool", "audio", "off")
DEFAULT_MODE = "perf"
GAME_AUDIO_PRESET = "CMF-Buds-2-Cinema-Game"
DEFAULT_RESTORE_PRESET = "CMF-Buds-2-Clarity"
CMF_SINK_MATCH = "cmf buds 2"

DEFAULT_POLL_SEC = 6.0
DEFAULT_COOLDOWN_POLLS = 2

_CMDLINE_COMM_PREFIXES = (b"reaper", b"python", b"java", b"umu", b"prismlauncher")

SHORTCUT_DESKTOP_NAME = "game-mode-toggle.desktop"
# Qt::META (0x10000000) | Qt::SHIFT (0x02000000) | Qt::Key_G (0x47) = 301989959
SHORTCUT_QT_KEY = 301989959
SHORTCUT_KEY_STR = "Meta+Shift+G"

_NODE_DESC_RE = re.compile(r'node\.description\s*=\s*"([^"]+)"')
_ACTIVE_PROFILE_RE = re.compile(r"Active profile:\s*(\S+)")


@dataclass(frozen=True)
class GameModePaths:
    state_dir: Path
    ee_state_path: Path
    ac_online_path: Path
    cpu_boost_path: Path
    proc_root: Path

    @property
    def config_path(self) -> Path:
        return self.state_dir / "config.json"

    @property
    def runtime_path(self) -> Path:
        return self.state_dir / "runtime.json"


def default_paths() -> GameModePaths:
    home = Path.home()
    xdg_state = Path(os.environ.get("XDG_STATE_HOME") or (home / ".local" / "state"))
    return GameModePaths(
        state_dir=Path(os.environ.get("GAME_MODE_STATE_DIR") or (xdg_state / "game-mode")),
        ee_state_path=Path(
            os.environ.get("EASYEFFECTS_PANEL_STATE_DIR") or (xdg_state / "easyeffects-panel")
        )
        / "state.json",
        ac_online_path=Path("/sys/class/power_supply/ACAD/online"),
        cpu_boost_path=Path("/sys/devices/system/cpu/cpufreq/boost"),
        proc_root=Path("/proc"),
    )


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def _read_json(path: Path) -> dict[str, Any]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def detect_activity(
    proc_root: Path = Path("/proc"), self_pid: int | None = None
) -> tuple[str | None, str | None]:
    """Scan /proc once for running games or media players (zero subprocess forks).

    Returns ("game", label), ("media", label), or (None, None).
    Games always take precedence over media players (mpv).
    Only opens /proc/<pid>/cmdline for candidate comms (reaper/python/java/umu/prismlauncher).
    """
    ignore_pid = os.getpid() if self_pid is None else self_pid
    proc_str = str(proc_root)
    try:
        entries = os.scandir(proc_str)
    except OSError:
        return None, None

    media_match: str | None = None
    with entries:
        for entry in entries:
            name = entry.name
            if not name.isdigit():
                continue
            pid = int(name)
            if pid == ignore_pid:
                continue
            try:
                with open(f"{proc_str}/{name}/comm", "rb") as fh:
                    comm = fh.read(32).strip()
            except OSError:
                continue
            if comm == b"wineserver":
                return "game", f"wineserver (pid {pid})"
            if comm == b"mpv":
                if media_match is None:
                    media_match = f"mpv (pid {pid})"
                continue
            if not comm.startswith(_CMDLINE_COMM_PREFIXES):
                continue
            try:
                with open(f"{proc_str}/{name}/cmdline", "rb") as fh:
                    raw_cmd = fh.read(4096)
            except OSError:
                continue
            if not raw_cmd:
                continue
            cmdline = raw_cmd.replace(b"\x00", b" ")
            if b"reaper SteamLaunch" in cmdline:
                return "game", f"SteamLaunch (pid {pid})"
            if b"umu-run" in cmdline:
                return "game", f"umu-run (pid {pid})"
            if b"net.minecraft" in cmdline or (b"org.prismlauncher" in cmdline and b"java" in cmdline):
                return "game", f"Minecraft (pid {pid})"

    if media_match is not None:
        return "media", media_match
    return None, None


def detect_running_game(proc_root: Path = Path("/proc"), self_pid: int | None = None) -> str | None:
    """Backward-compatible helper returning only a running game label."""
    kind, label = detect_activity(proc_root, self_pid=self_pid)
    return label if kind == "game" else None


@dataclass
class SessionSnapshot:
    active: bool = False
    applied_mode: str | None = None
    game_label: str | None = None
    prev_audio_preset: str | None = None
    switched_audio: bool = False
    switched_power: bool = False
    prev_cpu_boost: str | None = None
    switched_boost: bool = False
    actions: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "active": self.active,
            "applied_mode": self.applied_mode,
            "game_label": self.game_label,
            "prev_audio_preset": self.prev_audio_preset,
            "switched_audio": self.switched_audio,
            "switched_power": self.switched_power,
            "prev_cpu_boost": self.prev_cpu_boost,
            "switched_boost": self.switched_boost,
            "actions": list(self.actions),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SessionSnapshot":
        return cls(
            active=bool(data.get("active", False)),
            applied_mode=data.get("applied_mode"),
            game_label=data.get("game_label"),
            prev_audio_preset=data.get("prev_audio_preset"),
            switched_audio=bool(data.get("switched_audio", False)),
            switched_power=bool(data.get("switched_power", False)),
            prev_cpu_boost=data.get("prev_cpu_boost"),
            switched_boost=bool(data.get("switched_boost", False)),
            actions=list(data.get("actions") or []),
        )


class GameModeController:
    """Applies and restores audio, ASUS power profile, and optional CPU boost."""

    def __init__(
        self,
        paths: GameModePaths | None = None,
        run_cmd: Callable[[Sequence[str]], subprocess.CompletedProcess[str]] | None = None,
        which: Callable[[str], str | None] | None = None,
        dry_run: bool = False,
        log: Callable[[str], None] | None = None,
    ) -> None:
        self.paths = paths or default_paths()
        self._run_cmd = run_cmd or self._default_run
        self._which = which or shutil.which
        self.dry_run = dry_run
        self._log = log or (lambda msg: print(f"[game-mode] {msg}", flush=True))
        self._cfg_sig: tuple[int, int] | None = None
        self._cfg_cache: dict[str, Any] | None = None

    @staticmethod
    def _default_run(cmd: Sequence[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=10, check=False)

    def load_config(self) -> dict[str, Any]:
        try:
            st = os.stat(self.paths.config_path)
            sig: tuple[int, int] = (st.st_mtime_ns, st.st_size)
        except OSError:
            sig = (-1, -1)
        if self._cfg_sig == sig and self._cfg_cache is not None:
            return dict(self._cfg_cache)

        cfg = _read_json(self.paths.config_path) if sig[0] != -1 else {}
        mode = cfg.get("mode", DEFAULT_MODE)
        if mode not in VALID_MODES:
            mode = DEFAULT_MODE
        resolved = {
            "mode": mode,
            "game_preset": str(cfg.get("game_preset") or GAME_AUDIO_PRESET),
            "sink_match": str(cfg.get("sink_match") or CMF_SINK_MATCH),
            "poll_sec": float(cfg.get("poll_sec") or DEFAULT_POLL_SEC),
            "cooldown_polls": int(cfg.get("cooldown_polls") or DEFAULT_COOLDOWN_POLLS),
        }
        self._cfg_sig = sig
        self._cfg_cache = resolved
        return dict(resolved)

    def save_mode(self, mode: str) -> dict[str, Any]:
        if mode not in VALID_MODES:
            raise ValueError(f"Invalid mode '{mode}'. Choose from: {', '.join(VALID_MODES)}")
        cfg = self.load_config()
        cfg["mode"] = mode
        if not self.dry_run:
            _atomic_write_json(self.paths.config_path, cfg)
            self._cfg_sig = None
        return cfg

    def load_runtime(self) -> SessionSnapshot:
        return SessionSnapshot.from_dict(_read_json(self.paths.runtime_path))

    def save_runtime(self, snap: SessionSnapshot) -> None:
        if not self.dry_run:
            _atomic_write_json(self.paths.runtime_path, snap.to_dict())

    def is_on_ac(self) -> bool:
        try:
            return self.paths.ac_online_path.read_text(encoding="utf-8").strip() == "1"
        except OSError:
            return False

    def get_default_sink_description(self) -> str:
        if not self._which("wpctl"):
            return ""
        try:
            res = self._run_cmd(["wpctl", "inspect", "@DEFAULT_AUDIO_SINK@"])
        except (OSError, subprocess.SubprocessError):
            return ""
        if res.returncode != 0:
            return ""
        match = _NODE_DESC_RE.search(res.stdout)
        return match.group(1).strip() if match else ""

    def get_asus_profile(self) -> str:
        if not self._which("asusctl"):
            return "unknown"
        try:
            res = self._run_cmd(["asusctl", "profile", "get"])
        except (OSError, subprocess.SubprocessError):
            return "unknown"
        if res.returncode != 0:
            return "unknown"
        match = _ACTIVE_PROFILE_RE.search(res.stdout)
        return match.group(1) if match else "unknown"

    def set_asus_profile(self, profile: str) -> bool:
        if not self._which("asusctl"):
            return False
        if self.dry_run:
            self._log(f"[dry-run] asusctl profile set {profile}")
            return True
        try:
            res = self._run_cmd(["asusctl", "profile", "set", profile])
            return res.returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False

    def get_cpu_boost(self) -> str | None:
        try:
            return self.paths.cpu_boost_path.read_text(encoding="utf-8").strip()
        except OSError:
            return None

    def is_cpu_boost_writable(self) -> bool:
        return self.paths.cpu_boost_path.exists() and os.access(self.paths.cpu_boost_path, os.W_OK)

    def set_cpu_boost(self, value: str) -> bool:
        if self.dry_run:
            self._log(f"[dry-run] write '{value}' -> {self.paths.cpu_boost_path}")
            return True
        try:
            self.paths.cpu_boost_path.write_text(f"{value}\n", encoding="utf-8")
            return True
        except OSError:
            return False

    def get_cached_audio_preset(self) -> str:
        data = _read_json(self.paths.ee_state_path)
        preset = data.get("active_output_preset")
        return str(preset) if isinstance(preset, str) and preset else DEFAULT_RESTORE_PRESET

    def _sync_ee_panel_cache(self, preset: str) -> None:
        if self.dry_run:
            return
        data = _read_json(self.paths.ee_state_path)
        data["active_output_preset"] = preset
        try:
            _atomic_write_json(self.paths.ee_state_path, data)
        except OSError:
            pass

    def load_easyeffects_preset(self, preset: str) -> bool:
        if not self._which("easyeffects"):
            return False
        if self.dry_run:
            self._log(f"[dry-run] easyeffects -l {preset}")
            return True
        try:
            res = self._run_cmd(["easyeffects", "-l", preset])
            if res.returncode == 0:
                self._sync_ee_panel_cache(preset)
                return True
            return False
        except (OSError, subprocess.SubprocessError):
            return False

    def enter_game(self, game_label: str = "manual", mode_override: str | None = None) -> SessionSnapshot:
        cfg = self.load_config()
        mode = mode_override or cfg["mode"]
        if mode == "off":
            snap = SessionSnapshot(active=False, applied_mode="off", game_label=game_label)
            self.save_runtime(snap)
            return snap

        snap = SessionSnapshot(active=True, applied_mode=mode, game_label=game_label)

        # 1. Audio preset (only when matching headset sink is active)
        sink_desc = self.get_default_sink_description()
        sink_match = cfg["sink_match"].lower()
        game_preset = cfg["game_preset"]
        if sink_match and sink_match in sink_desc.lower():
            current_preset = self.get_cached_audio_preset()
            if current_preset != game_preset:
                if self.load_easyeffects_preset(game_preset):
                    snap.prev_audio_preset = current_preset
                    snap.switched_audio = True
                    snap.actions.append(f"audio: {current_preset} -> {game_preset}")

        # 2. Power & thermal profile
        on_ac = self.is_on_ac()
        if mode == "perf":
            if on_ac and self.set_asus_profile("Performance"):
                snap.switched_power = True
                snap.actions.append("power: Performance")
        elif mode == "cool":
            if on_ac and self.set_asus_profile("Balanced"):
                snap.switched_power = True
                snap.actions.append("power: Balanced (cool)")
            cur_boost = self.get_cpu_boost()
            if cur_boost == "1" and (self.dry_run or self.is_cpu_boost_writable()):
                if self.set_cpu_boost("0"):
                    snap.prev_cpu_boost = cur_boost
                    snap.switched_boost = True
                    snap.actions.append("cpu_boost: 1 -> 0")

        self.save_runtime(snap)
        summary = ", ".join(snap.actions) if snap.actions else "no changes needed"
        self._log(f"ENTER [{mode}] ({game_label}): {summary}")
        return snap

    def exit_game(self, snap: SessionSnapshot | None = None) -> SessionSnapshot:
        current = snap if snap is not None else self.load_runtime()
        if not current.active:
            return current

        cfg = self.load_config()
        restored: list[str] = []

        # 1. Restore EasyEffects preset only if matching headset is still active
        if current.switched_audio and current.prev_audio_preset:
            sink_desc = self.get_default_sink_description()
            if cfg["sink_match"].lower() in sink_desc.lower():
                if self.load_easyeffects_preset(current.prev_audio_preset):
                    restored.append(f"audio: -> {current.prev_audio_preset}")
            else:
                restored.append("audio: skipped (sink changed)")

        # 2. Restore CPU boost if we disabled it
        if current.switched_boost and current.prev_cpu_boost is not None:
            if self.set_cpu_boost(current.prev_cpu_boost):
                restored.append(f"cpu_boost: -> {current.prev_cpu_boost}")

        # 3. Restore ASUS power profile
        if current.switched_power:
            target_profile = "Balanced" if self.is_on_ac() else "Quiet"
            if self.set_asus_profile(target_profile):
                restored.append(f"power: -> {target_profile}")

        cleared = SessionSnapshot(active=False, actions=restored)
        self.save_runtime(cleared)
        summary = ", ".join(restored) if restored else "nothing to restore"
        self._log(f"EXIT ({current.game_label or 'game'}): {summary}")
        return cleared

    def step_watch(
        self,
        snap: SessionSnapshot,
        miss_count: int,
        detected_game: str | None,
        activity_kind: str = "game",
    ) -> tuple[SessionSnapshot, int]:
        """Single deterministic polling tick (easy to unit-test)."""
        cfg = self.load_config()
        mode = cfg["mode"]
        cooldown = max(1, int(cfg["cooldown_polls"]))

        if mode == "off":
            if snap.active:
                snap = self.exit_game(snap)
            return snap, 0

        if detected_game:
            miss_count = 0
            # Media players (mpv) only switch audio preset; never touch power/boost
            effective_mode = "audio" if activity_kind == "media" else mode
            if not snap.active:
                snap = self.enter_game(detected_game, mode_override=effective_mode)
            elif snap.applied_mode != effective_mode:
                # Mode changed mid-session (e.g. perf -> cool, or mpv -> game); re-apply cleanly
                snap = self.exit_game(snap)
                snap = self.enter_game(detected_game, mode_override=effective_mode)
            return snap, miss_count

        if snap.active:
            miss_count += 1
            if miss_count >= cooldown:
                snap = self.exit_game(snap)
                miss_count = 0
        return snap, miss_count

    def watch_loop(self) -> int:
        snap = self.load_runtime()
        # Recover cleanly if a previous daemon exited mid-session and nothing is running now
        init_kind, init_label = detect_activity(self.paths.proc_root)
        if snap.active and not init_label:
            snap = self.exit_game(snap)

        miss_count = 0
        stop_event = threading.Event()

        def _handle_stop(signum: int, _frame: Any) -> None:
            stop_event.set()

        signal.signal(signal.SIGTERM, _handle_stop)
        signal.signal(signal.SIGINT, _handle_stop)

        cfg = self.load_config()
        self._log(f"Watcher started (mode={cfg['mode']}, poll={cfg['poll_sec']}s)")

        while not stop_event.is_set():
            kind, label = detect_activity(self.paths.proc_root)
            snap, miss_count = self.step_watch(snap, miss_count, label, activity_kind=kind or "game")
            poll_sec = max(1.0, self.load_config()["poll_sec"])
            stop_event.wait(timeout=poll_sec)

        if snap.active:
            self.exit_game(snap)
        self._log("Watcher stopped cleanly")
        return 0

    def toggle_perf_cool(self) -> str:
        """Toggle between perf and cool modes and emit a KDE desktop notification."""
        cur = self.load_config()["mode"]
        new_mode = "cool" if cur == "perf" else "perf"
        self.save_mode(new_mode)
        if not self.dry_run and self._which("notify-send"):
            if new_mode == "cool":
                body = "Balanced profil + sessiz/serin mod (Cinema-Game ses)"
                icon = "weather-clear-night"
            else:
                body = "Performance profil (AC) + Cinema-Game ses"
                icon = "preferences-system-performance"
            try:
                self._run_cmd(
                    [
                        "notify-send",
                        "-a",
                        "Game Mode",
                        "-i",
                        icon,
                        "-t",
                        "2500",
                        "-h",
                        "string:x-canonical-private-synchronous:game-mode",
                        f"Game Mode: {new_mode.upper()}",
                        body,
                    ]
                )
            except (OSError, subprocess.SubprocessError):
                pass
        return new_mode

    def status_report(self) -> dict[str, Any]:
        cfg = self.load_config()
        snap = self.load_runtime()
        kind, detected = detect_activity(self.paths.proc_root)
        return {
            "mode": cfg["mode"],
            "in_game": snap.active,
            "activity_kind": kind,
            "detected_game": detected,
            "ac_online": self.is_on_ac(),
            "asus_profile": self.get_asus_profile(),
            "cpu_boost": self.get_cpu_boost(),
            "cpu_boost_writable": self.is_cpu_boost_writable(),
            "audio_sink": self.get_default_sink_description() or "unknown",
            "audio_preset": self.get_cached_audio_preset(),
            "game_audio_preset": cfg["game_preset"],
            "runtime": snap.to_dict(),
        }


def _print_status(report: dict[str, Any]) -> None:
    boost = report["cpu_boost"]
    boost_note = "writable" if report["cpu_boost_writable"] else "read-only (optional udev rule for cool mode)"
    print(f"Mode          : {report['mode']} (perf | cool | audio | off)")
    print(f"Session       : {'IN GAME' if report['in_game'] else 'idle'}"
          + (f" [{report['detected_game']}]" if report["detected_game"] else ""))
    print(f"Power         : {'AC' if report['ac_online'] else 'Battery'} · ASUS={report['asus_profile']}")
    print(f"CPU Boost     : {boost if boost is not None else 'n/a'} ({boost_note})")
    print(f"Audio         : {report['audio_sink']} · Preset={report['audio_preset']}")


def install_kde_shortcut() -> None:
    desktop_path = Path.home() / ".local" / "share" / "applications" / SHORTCUT_DESKTOP_NAME
    exec_bin = Path.home() / ".local" / "bin" / "game-mode"
    desktop_path.parent.mkdir(parents=True, exist_ok=True)
    desktop_path.write_text(
        "\n".join(
            [
                "[Desktop Entry]",
                "Type=Application",
                "Name=Toggle Game Mode (Perf / Cool)",
                f"Exec={exec_bin} toggle",
                "Icon=input-gaming",
                "NoDisplay=true",
                "StartupNotify=false",
                "X-KDE-GlobalAccel-CommandShortcut=true",
                "",
            ]
        ),
        encoding="utf-8",
    )
    subprocess.run(["kbuildsycoca6", "--noincremental"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(
        [
            "busctl",
            "--user",
            "call",
            "org.kde.kglobalaccel",
            "/component/game_mode_toggle_desktop",
            "org.kde.kglobalaccel.Component",
            "cleanUp",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    subprocess.run(
        [
            "busctl",
            "--user",
            "call",
            "org.kde.kglobalaccel",
            "/kglobalaccel",
            "org.kde.KGlobalAccel",
            "doRegister",
            "as",
            "4",
            SHORTCUT_DESKTOP_NAME,
            "_launch",
            "Toggle Game Mode (Perf / Cool)",
            "Toggle Game Mode (Perf / Cool)",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    subprocess.run(
        [
            "busctl",
            "--user",
            "call",
            "org.kde.kglobalaccel",
            "/kglobalaccel",
            "org.kde.KGlobalAccel",
            "setShortcut",
            "asaiu",
            "4",
            SHORTCUT_DESKTOP_NAME,
            "_launch",
            "Toggle Game Mode (Perf / Cool)",
            "Toggle Game Mode (Perf / Cool)",
            "1",
            str(SHORTCUT_QT_KEY),
            "6",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    subprocess.run(
        [
            "kwriteconfig6",
            "--file",
            "kglobalshortcutsrc",
            "--group",
            "services",
            "--group",
            SHORTCUT_DESKTOP_NAME,
            "--key",
            "_launch",
            SHORTCUT_KEY_STR,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    print(f"Installed {SHORTCUT_KEY_STR} shortcut -> {exec_bin} toggle")


def remove_kde_shortcut() -> None:
    desktop_path = Path.home() / ".local" / "share" / "applications" / SHORTCUT_DESKTOP_NAME
    subprocess.run(
        [
            "busctl",
            "--user",
            "call",
            "org.kde.kglobalaccel",
            "/kglobalaccel",
            "org.kde.KGlobalAccel",
            "unregister",
            "ss",
            SHORTCUT_DESKTOP_NAME,
            "_launch",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    desktop_path.unlink(missing_ok=True)
    subprocess.run(
        [
            "kwriteconfig6",
            "--file",
            "kglobalshortcutsrc",
            "--group",
            "services",
            "--group",
            SHORTCUT_DESKTOP_NAME,
            "--key",
            "_launch",
            "--delete",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    subprocess.run(["kbuildsycoca6", "--noincremental"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"Removed {SHORTCUT_KEY_STR} shortcut.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="game-mode",
        description="Automatic Game Mode (EasyEffects + ASUS power + optional cool/boost mode + mpv audio).",
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="status",
        choices=[
            "status",
            "watch",
            "enter",
            "exit",
            "set",
            "toggle",
            "install-shortcut",
            "remove-shortcut",
            *VALID_MODES,
        ],
        help="Action or mode shortcut (perf | cool | audio | off | toggle).",
    )
    parser.add_argument("value", nargs="?", help="Mode name when using 'set <mode>'.")
    parser.add_argument("--dry-run", action="store_true", help="Log actions without changing system state.")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Print status as JSON.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    ctrl = GameModeController(dry_run=args.dry_run)

    cmd = args.command
    if cmd in VALID_MODES:
        cfg = ctrl.save_mode(cmd)
        print(f"Game mode set to: {cfg['mode']}")
        return 0
    if cmd == "toggle":
        new_mode = ctrl.toggle_perf_cool()
        print(f"Game mode toggled to: {new_mode}")
        return 0
    if cmd == "install-shortcut":
        install_kde_shortcut()
        return 0
    if cmd == "remove-shortcut":
        remove_kde_shortcut()
        return 0
    if cmd == "set":
        if not args.value or args.value not in VALID_MODES:
            print(f"Usage: game-mode set <{'|'.join(VALID_MODES)}>", file=sys.stderr)
            return 2
        cfg = ctrl.save_mode(args.value)
        print(f"Game mode set to: {cfg['mode']}")
        return 0
    if cmd == "status":
        report = ctrl.status_report()
        if args.as_json:
            print(json.dumps(report, indent=2, ensure_ascii=False))
        else:
            _print_status(report)
        return 0
    if cmd == "enter":
        ctrl.enter_game("manual")
        return 0
    if cmd == "exit":
        ctrl.exit_game()
        return 0
    if cmd == "watch":
        return ctrl.watch_loop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
