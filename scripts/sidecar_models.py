#!/usr/bin/env python3
"""Inspect, apply, or revert Antigravity sidecar --model presets atomically."""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

DEFAULT_SIDECARS_DIR = Path.home() / ".gemini" / "config" / "sidecars"

PRESETS: dict[str, dict[str, str]] = {
    "pareto": {
        "missed-runs-catchup": "gemini-helium-low",
        "weekly-git-backup-check": "gemini-helium-low",
        "local-drive-reports-sync": "gemini-helium-medium",
        "applications-gmail-radar": "gemini-helium-medium",
        "sunday-weekly-digest": "gemini-helium-medium",
        "monthly-workspace-hygiene": "gemini-helium-medium",
        "weekly-reports-sync": "gemini-pro-orchestrator-neon",
        "monthly-term-window-sweep": "gemini-4-neon-high",
    },
    "pareto-fixed": {
        "missed-runs-catchup": "gemini-helium-low",
        "weekly-git-backup-check": "gemini-helium-low",
        "local-drive-reports-sync": "gemini-helium-medium",
        "applications-gmail-radar": "gemini-helium-medium",
        "sunday-weekly-digest": "gemini-helium-medium",
        "monthly-workspace-hygiene": "gemini-helium-medium",
        "weekly-reports-sync": "gemini-4-neon-medium",
        "monthly-term-window-sweep": "gemini-4-neon-high",
    },
    "legacy": {
        "missed-runs-catchup": "gemini-4-hydrogen-medium",
        "weekly-git-backup-check": "gemini-4-hydrogen-medium",
        "local-drive-reports-sync": "gemini-4-hydrogen-medium",
        "applications-gmail-radar": "gemini-4-hydrogen-medium",
        "sunday-weekly-digest": "gemini-4-hydrogen-medium",
        "monthly-workspace-hygiene": "gemini-4-hydrogen-medium",
        "weekly-reports-sync": "gemini-pro-orchestrator-neon",
        "monthly-term-window-sweep": "gemini-pro-orchestrator-neon",
    },
}


def _atomic_write_text(target: Path, text: str) -> None:
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _read_model(args: list[str]) -> str | None:
    for item in args:
        if item.startswith("--model="):
            return item.split("=", 1)[1]
    return None


def cmd_status(sidecars_dir: Path) -> int:
    for p in sorted(sidecars_dir.glob("*/sidecar.json")):
        data = json.loads(p.read_text(encoding="utf-8"))
        model = _read_model(data.get("args") or []) or "(none)"
        print(f"{p.parent.name:30s} | {model}")
    return 0


def cmd_apply(sidecars_dir: Path, preset: str, dry_run: bool) -> int:
    mapping = PRESETS[preset]
    changed = 0
    for name, target_model in sorted(mapping.items()):
        p = sidecars_dir / name / "sidecar.json"
        if not p.is_file():
            print(f"SKIP | {name:30s} | missing {p}", file=sys.stderr)
            continue
        data = json.loads(p.read_text(encoding="utf-8"))
        args = list(data.get("args") or [])
        old_model = _read_model(args)
        if old_model == target_model:
            print(f"SAME | {name:30s} | {target_model}")
            continue
        replaced = False
        for idx, item in enumerate(args):
            if item.startswith("--model="):
                args[idx] = f"--model={target_model}"
                replaced = True
                break
        if not replaced:
            if "--" in args:
                args.insert(args.index("--"), f"--model={target_model}")
            else:
                raise RuntimeError(f"Cannot locate '--' in {p}")
        data["args"] = args
        tag = "DRY " if dry_run else "SET "
        print(f"{tag} | {name:30s} | {old_model or '(none)':28s} -> {target_model}")
        if not dry_run:
            _atomic_write_text(p, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        changed += 1
    print(f"Summary: preset={preset}, changed={changed}, dry_run={dry_run}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--sidecars-dir",
        type=Path,
        default=DEFAULT_SIDECARS_DIR,
        help="Path to Antigravity sidecars directory",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="Show current --model flag for each sidecar")
    ap = sub.add_parser("apply", help="Apply a model preset")
    ap.add_argument("preset", choices=sorted(PRESETS.keys()))
    ap.add_argument("--dry-run", action="store_true", help="Preview without writing")

    ns = parser.parse_args(argv)
    if ns.command == "status":
        return cmd_status(ns.sidecars_dir)
    return cmd_apply(ns.sidecars_dir, ns.preset, ns.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
