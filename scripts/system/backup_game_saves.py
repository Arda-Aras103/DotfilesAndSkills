#!/usr/bin/env python3
"""Versioned, deduplicated save-file backup & safe restore for modded/critical games.

Stores compressed .tar.gz snapshots under ~/Documents/99-yedekler/game-saves/<game>/,
skips unchanged saves via SHA-256 manifest, and prunes older snapshots automatically.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys
import tarfile
from typing import Any, Sequence

DEFAULT_BACKUP_ROOT = Path.home() / "Documents" / "99-yedekler" / "game-saves"
DEFAULT_KEEP = 5


@dataclass(frozen=True)
class GameSaveSpec:
    name: str
    source_dir: Path
    exclude_parts: tuple[str, ...] = ()
    exclude_suffixes: tuple[str, ...] = ()


def default_game_specs(home: Path | None = None) -> dict[str, GameSaveSpec]:
    h = home or Path.home()
    compat = h / ".local" / "share" / "Steam" / "steamapps" / "compatdata"
    return {
        "elden-ring": GameSaveSpec(
            name="elden-ring",
            source_dir=compat / "1245620/pfx/drive_c/users/steamuser/AppData/Roaming/EldenRing",
        ),
        "silent-hill-f": GameSaveSpec(
            name="silent-hill-f",
            source_dir=compat / "2947440/pfx/drive_c/users/steamuser/AppData/Local/SHf/Saved/SaveGames",
        ),
        "cyberpunk-2077": GameSaveSpec(
            name="cyberpunk-2077",
            source_dir=compat / "1091500/pfx/drive_c/users/steamuser/Saved Games/CD Projekt Red",
        ),
        "persona-3-reload": GameSaveSpec(
            name="persona-3-reload",
            source_dir=compat / "2161700/pfx/drive_c/users/steamuser/AppData/Roaming/SEGA/P3R",
        ),
        "terraria": GameSaveSpec(
            name="terraria",
            source_dir=h / ".local" / "share" / "Terraria",
            exclude_parts=("Mods", "ModSources", "Logs", "Captures"),
            exclude_suffixes=(".tmod", ".log"),
        ),
    }


def _should_include(rel_path: Path, spec: GameSaveSpec) -> bool:
    if any(part in spec.exclude_parts for part in rel_path.parts):
        return False
    if spec.exclude_suffixes and rel_path.name.lower().endswith(spec.exclude_suffixes):
        return False
    return True


def collect_save_files(spec: GameSaveSpec) -> list[Path]:
    if not spec.source_dir.is_dir():
        return []
    files: list[Path] = []
    for path in sorted(spec.source_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(spec.source_dir)
        if _should_include(rel, spec):
            files.append(path)
    return files


def compute_tree_hash(spec: GameSaveSpec, files: Sequence[Path]) -> str:
    hasher = hashlib.sha256()
    for path in files:
        rel = path.relative_to(spec.source_dir).as_posix()
        hasher.update(rel.encode("utf-8"))
        hasher.update(b"\x00")
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                hasher.update(chunk)
        hasher.update(b"\x00")
    return hasher.hexdigest()


def _read_manifest(game_dir: Path) -> dict[str, Any]:
    path = game_dir / "manifest.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _write_manifest(game_dir: Path, data: dict[str, Any]) -> None:
    game_dir.mkdir(parents=True, exist_ok=True)
    path = game_dir / "manifest.json"
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def _list_archives(game_dir: Path, game_name: str) -> list[Path]:
    if not game_dir.is_dir():
        return []
    # Only normal snapshots (exclude pre-restore safety archives from auto-pruning)
    return sorted(
        p
        for p in game_dir.glob(f"{game_name}-*.tar.gz")
        if "-pre-restore-" not in p.name
    )


def backup_game(
    spec: GameSaveSpec,
    backup_root: Path = DEFAULT_BACKUP_ROOT,
    keep: int = DEFAULT_KEEP,
    force: bool = False,
    dry_run: bool = False,
    now: datetime | None = None,
) -> dict[str, Any]:
    files = collect_save_files(spec)
    if not files:
        return {"game": spec.name, "status": "missing", "files": 0}

    digest = compute_tree_hash(spec, files)
    game_dir = backup_root / spec.name
    manifest = _read_manifest(game_dir)

    if not force and manifest.get("last_hash") == digest:
        return {"game": spec.name, "status": "unchanged", "files": len(files), "hash": digest[:12]}

    stamp = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
    archive_path = game_dir / f"{spec.name}-{stamp}.tar.gz"

    if dry_run:
        return {
            "game": spec.name,
            "status": "dry-run",
            "files": len(files),
            "archive": str(archive_path),
            "hash": digest[:12],
        }

    game_dir.mkdir(parents=True, exist_ok=True)
    tmp_archive = archive_path.with_suffix(".gz.tmp")
    with tarfile.open(tmp_archive, "w:gz", compresslevel=6) as tf:
        for file_path in files:
            rel = file_path.relative_to(spec.source_dir).as_posix()
            tf.add(file_path, arcname=rel)
    tmp_archive.replace(archive_path)

    pruned: list[str] = []
    archives = _list_archives(game_dir, spec.name)
    if keep > 0 and len(archives) > keep:
        for old in archives[:-keep]:
            old.unlink(missing_ok=True)
            pruned.append(old.name)

    _write_manifest(
        game_dir,
        {
            "game": spec.name,
            "source_dir": str(spec.source_dir),
            "last_hash": digest,
            "last_archive": archive_path.name,
            "last_backup": stamp,
            "file_count": len(files),
        },
    )
    size_mb = round(archive_path.stat().st_size / (1024 * 1024), 2)
    return {
        "game": spec.name,
        "status": "backed_up",
        "files": len(files),
        "size_mb": size_mb,
        "archive": str(archive_path),
        "pruned": pruned,
    }


def _safe_extract_tar(archive_path: Path, dest_dir: Path) -> int:
    dest_resolved = dest_dir.resolve()
    count = 0
    with tarfile.open(archive_path, "r:gz") as tf:
        members = tf.getmembers()
        for member in members:
            target = (dest_resolved / member.name).resolve()
            if dest_resolved != target and dest_resolved not in target.parents:
                raise ValueError(f"Unsafe path in archive: {member.name}")
            if member.issym() or member.islnk():
                raise ValueError(f"Refusing link in archive: {member.name}")
        for member in members:
            if member.isfile():
                count += 1
        tf.extractall(dest_resolved, members=members)
    return count


def restore_game(
    spec: GameSaveSpec,
    backup_root: Path = DEFAULT_BACKUP_ROOT,
    archive_name: str | None = None,
    dry_run: bool = False,
    now: datetime | None = None,
) -> dict[str, Any]:
    game_dir = backup_root / spec.name
    if archive_name:
        candidate = Path(archive_name)
        archive_path = candidate if candidate.is_file() else (game_dir / archive_name)
    else:
        archives = _list_archives(game_dir, spec.name)
        if not archives:
            raise FileNotFoundError(f"No snapshots found for {spec.name} in {game_dir}")
        archive_path = archives[-1]

    if not archive_path.is_file():
        raise FileNotFoundError(f"Archive not found: {archive_path}")

    stamp = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
    pre_restore_path = game_dir / f"{spec.name}-pre-restore-{stamp}.tar.gz"

    if dry_run:
        return {
            "game": spec.name,
            "status": "dry-run",
            "archive": str(archive_path),
            "dest": str(spec.source_dir),
            "pre_restore": str(pre_restore_path),
        }

    # Always snapshot current state before overwriting
    current_files = collect_save_files(spec)
    if current_files:
        game_dir.mkdir(parents=True, exist_ok=True)
        with tarfile.open(pre_restore_path, "w:gz", compresslevel=6) as tf:
            for file_path in current_files:
                tf.add(file_path, arcname=file_path.relative_to(spec.source_dir).as_posix())

    spec.source_dir.mkdir(parents=True, exist_ok=True)
    restored_files = _safe_extract_tar(archive_path, spec.source_dir)
    return {
        "game": spec.name,
        "status": "restored",
        "archive": str(archive_path),
        "dest": str(spec.source_dir),
        "files": restored_files,
        "pre_restore": str(pre_restore_path) if current_files else None,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="backup-game-saves",
        description="Deduplicated versioned backup & safe restore for modded/critical game saves.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="Backup changed game saves.")
    p_run.add_argument("--game", help="Only backup a specific game key.")
    p_run.add_argument("--keep", type=int, default=DEFAULT_KEEP, help="Snapshots to keep per game.")
    p_run.add_argument("--force", action="store_true", help="Backup even if unchanged.")
    p_run.add_argument("--dry-run", action="store_true", help="Show what would be backed up.")

    p_list = sub.add_parser("list", help="List available snapshots.")
    p_list.add_argument("--game", help="Filter by game key.")

    p_restore = sub.add_parser("restore", help="Safely restore a game save snapshot.")
    p_restore.add_argument("game", help="Game key (e.g. elden-ring).")
    p_restore.add_argument("archive", nargs="?", help="Snapshot filename (defaults to latest).")
    p_restore.add_argument("--dry-run", action="store_true", help="Preview restore without writing.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    specs = default_game_specs()

    if args.command == "run":
        if args.game:
            if args.game not in specs:
                print(f"Unknown game '{args.game}'. Valid: {', '.join(sorted(specs))}", file=sys.stderr)
                return 2
            targets = [specs[args.game]]
        else:
            targets = list(specs.values())

        for spec in targets:
            res = backup_game(spec, keep=args.keep, force=args.force, dry_run=args.dry_run)
            status = res["status"]
            if status == "backed_up":
                print(f"[OK]   {spec.name}: {res['files']} files -> {res['size_mb']} MB ({Path(res['archive']).name})")
            elif status == "unchanged":
                print(f"[SKIP] {spec.name}: unchanged ({res['files']} files)")
            elif status == "dry-run":
                print(f"[DRY]  {spec.name}: would backup {res['files']} files -> {res['archive']}")
            else:
                print(f"[MISS] {spec.name}: save dir not found ({spec.source_dir})")
        return 0

    if args.command == "list":
        names = [args.game] if args.game else list(specs.keys())
        for name in names:
            if name not in specs:
                print(f"Unknown game '{name}'", file=sys.stderr)
                return 2
            game_dir = DEFAULT_BACKUP_ROOT / name
            archives = _list_archives(game_dir, name)
            print(f"{name} ({len(archives)} snapshots):")
            for arc in archives:
                mb = arc.stat().st_size / (1024 * 1024)
                print(f"  - {arc.name} ({mb:.2f} MB)")
        return 0

    if args.command == "restore":
        if args.game not in specs:
            print(f"Unknown game '{args.game}'. Valid: {', '.join(sorted(specs))}", file=sys.stderr)
            return 2
        res = restore_game(specs[args.game], archive_name=args.archive, dry_run=args.dry_run)
        if res["status"] == "dry-run":
            print(f"[DRY] Would restore {res['archive']} -> {res['dest']}")
        else:
            print(f"[OK] Restored {res['files']} files from {Path(res['archive']).name} -> {res['dest']}")
            if res.get("pre_restore"):
                print(f"     Pre-restore safety copy: {res['pre_restore']}")
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
