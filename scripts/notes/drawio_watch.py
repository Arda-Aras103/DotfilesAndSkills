#!/usr/bin/env python3
"""
drawio_watch.py — Watches a .drawio file for external edits and reloads
the installed desktop draw.io app (/opt/drawio/drawio) automatically.

- Ignores user's own Ctrl+S saves inside draw.io (detected when .$<name>.dtmp
  was present and disappears right as the main file updates).
- On external edits (e.g. from an agent/script), removes any stale .dtmp,
  closes draw.io, and reopens the updated .drawio file cleanly.

Usage:
    python3 scripts/drawio_watch.py /home/ardaaras/Downloads/Limoncloud.drawio
"""

from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
import time
from pathlib import Path


DRAWIO_BIN = "/opt/drawio/drawio"


def sha256_file(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return ""


def dtmp_path_for(target: Path) -> Path:
    return target.parent / f".${target.name}.dtmp"


def _drawio_running() -> bool:
    r = subprocess.run(["pgrep", "-x", "drawio"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return r.returncode == 0


def reload_drawio(target: Path, dry_run: bool = False) -> None:
    dtmp = dtmp_path_for(target)
    if dry_run:
        print(f"[dry-run] RELOAD {target} (rm {dtmp.name})", flush=True)
        return
    subprocess.run(["pkill", "-x", "drawio"], check=False)
    # Wait until Electron fully exits and releases SingletonLock before relaunching
    deadline = time.monotonic() + 4.0
    while _drawio_running() and time.monotonic() < deadline:
        time.sleep(0.15)
    if _drawio_running():
        subprocess.run(["pkill", "-9", "-x", "drawio"], check=False)
        time.sleep(0.3)
    try:
        dtmp.unlink(missing_ok=True)
    except OSError:
        pass
    subprocess.Popen(
        [DRAWIO_BIN, str(target)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    print(f"[reloaded] {target}", flush=True)


def watch(target: Path, interval: float = 0.4, dry_run: bool = False) -> int:
    dtmp = dtmp_path_for(target)
    last_hash = sha256_file(target)
    had_dtmp = dtmp.exists()
    dtmp_gone_at = 0.0

    print(f"Watching {target} for external edits (Ctrl+C to stop)...", flush=True)
    try:
        while True:
            time.sleep(interval)
            now = time.monotonic()
            has_dtmp = dtmp.exists()
            if had_dtmp and not has_dtmp:
                dtmp_gone_at = now
            had_dtmp = has_dtmp

            cur_hash = sha256_file(target)
            if not cur_hash or cur_hash == last_hash:
                continue

            # Small settle window in case draw.io deletes .dtmp right after writing main file
            time.sleep(0.25)
            has_dtmp_after = dtmp.exists()
            if had_dtmp and not has_dtmp_after:
                dtmp_gone_at = time.monotonic()
            had_dtmp = has_dtmp_after

            last_hash = sha256_file(target) or cur_hash

            # If draw.io itself just saved (it removes .dtmp right when saving), skip reload
            if dtmp_gone_at and (time.monotonic() - dtmp_gone_at) < 1.5:
                dtmp_gone_at = 0.0
                print("[skip] Detected draw.io Ctrl+S save", flush=True)
                continue

            reload_drawio(target, dry_run=dry_run)
    except KeyboardInterrupt:
        return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Auto-reload desktop draw.io on external edits")
    parser.add_argument("file", help="Path to .drawio file")
    parser.add_argument("--interval", type=float, default=0.4, help="Poll interval in seconds")
    parser.add_argument("--dry-run", action="store_true", help="Log reloads without restarting draw.io")
    args = parser.parse_args()

    target = Path(args.file).expanduser().resolve()
    if not target.exists():
        print(f"Error: file not found: {target}", file=sys.stderr)
        return 1

    return watch(target, interval=args.interval, dry_run=args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
