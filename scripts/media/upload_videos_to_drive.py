#!/usr/bin/env python3
"""Resumable, idempotent uploader for ~/videos -> Google Drive (Videos/).

Verifies remote file presence by (name, exact byte size) before uploading,
retries automatically on Drive 403 rateLimitExceeded / transient errors,
and never deletes local files unless --delete-verified is explicitly passed
and 100% of files verify cleanly.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

FOLDER_MIME = "application/vnd.google-apps.folder"
ID_RE = re.compile(r"\(ID:\s*([A-Za-z0-9_-]+)\)")
DEFAULT_GDRIVE_FALLBACK = Path(
    "/home/ardaaras/.gemini/config/plugins/gdrive/skills/gdrive/scripts/gdrive"
)


def find_gdrive_bin() -> str:
    found = shutil.which("gdrive")
    if found:
        return found
    if DEFAULT_GDRIVE_FALLBACK.is_file():
        return str(DEFAULT_GDRIVE_FALLBACK)
    raise FileNotFoundError("gdrive CLI not found in PATH or plugin directory.")


def run_gdrive(
    gdrive_bin: str,
    args: list[str],
    *,
    expect_json: bool = True,
    max_retries: int = 12,
) -> Any:
    cmd = [gdrive_bin, *args]
    if expect_json and "--json" not in cmd:
        cmd.append("--json")

    delay = 10.0
    for attempt in range(1, max_retries + 1):
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode == 0:
            if not expect_json:
                return proc.stdout.strip()
            out = proc.stdout.strip()
            return json.loads(out) if out else []

        err = (proc.stderr or proc.stdout).strip()
        retryable = any(
            tok in err
            for tok in (
                "rateLimitExceeded",
                "RATE_LIMIT_EXCEEDED",
                "userRateLimitExceeded",
                "429",
                "500",
                "502",
                "503",
                "504",
                "EOF",
                "connection reset",
                "timeout",
            )
        )
        if retryable and attempt < max_retries:
            print(
                f"[RETRY {attempt}/{max_retries}] transient error; sleeping {delay:.0f}s...",
                file=sys.stderr,
                flush=True,
            )
            time.sleep(delay)
            delay = min(delay * 2, 60.0)
            continue
        raise RuntimeError(f"gdrive {' '.join(args)} failed (rc={proc.returncode}): {err[:400]}")


def list_folder(gdrive_bin: str, folder_id: str) -> list[dict[str, Any]]:
    data = run_gdrive(gdrive_bin, ["readonly", "ls", folder_id], expect_json=True)
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        return data.get("files") or data.get("items") or []
    return []


def ensure_folder(
    gdrive_bin: str,
    parent_id: str,
    name: str,
    listing_cache: dict[str, list[dict[str, Any]]],
    *,
    dry_run: bool = False,
) -> str:
    if parent_id not in listing_cache:
        listing_cache[parent_id] = list_folder(gdrive_bin, parent_id)

    for item in listing_cache[parent_id]:
        if item.get("mimeType") == FOLDER_MIME and item.get("name") == name:
            return str(item["id"])

    if dry_run:
        fake_id = f"dryrun:{parent_id}/{name}"
        listing_cache[parent_id].append({"id": fake_id, "mimeType": FOLDER_MIME, "name": name})
        listing_cache[fake_id] = []
        return fake_id

    created = run_gdrive(
        gdrive_bin, ["mutate", "mkdir", name, "--parent", parent_id], expect_json=False
    )
    m = ID_RE.search(str(created))
    folder_id = m.group(1) if m else ""
    if not folder_id:
        listing_cache[parent_id] = list_folder(gdrive_bin, parent_id)
        for item in listing_cache[parent_id]:
            if item.get("mimeType") == FOLDER_MIME and item.get("name") == name:
                folder_id = str(item["id"])
                break
        if not folder_id:
            raise RuntimeError(f"Created folder {name!r} under {parent_id}, but could not read its ID.")

    listing_cache[parent_id].append({"id": folder_id, "mimeType": FOLDER_MIME, "name": name})
    listing_cache[folder_id] = []
    return folder_id


def fmt_bytes(num: int) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if num < 1024:
            return f"{num:.1f} {unit}"
        num /= 1024  # type: ignore[assignment]
    return f"{num:.1f} PB"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Resumable ~/videos -> Google Drive uploader")
    parser.add_argument("--source", default=str(Path.home() / "videos"), help="Local videos directory")
    parser.add_argument("--drive-root-name", default="Videos", help="Target folder name in Drive root")
    parser.add_argument("--dry-run", action="store_true", help="Plan only; do not upload or mkdir")
    parser.add_argument("--verify", action="store_true", help="Verify all local files exist on Drive with matching byte size")
    parser.add_argument(
        "--delete-verified",
        action="store_true",
        help="Delete local files ONLY after 100%% of files verify on Drive",
    )
    parser.add_argument("--smallest-first", action="store_true", help="Upload smaller files first")
    args = parser.parse_args(argv)

    source_dir = Path(args.source).expanduser().resolve()
    if not source_dir.is_dir():
        print(f"[ERROR] Source directory not found: {source_dir}", file=sys.stderr)
        return 1

    files = sorted(
        (p for p in source_dir.rglob("*") if p.is_file()),
        key=(lambda p: (p.stat().st_size, p.as_posix())) if args.smallest_first else (lambda p: p.as_posix()),
    )
    total_bytes = sum(p.stat().st_size for p in files)
    print(f"Source: {source_dir} | files={len(files)} | total={fmt_bytes(total_bytes)}", flush=True)

    gdrive_bin = find_gdrive_bin()
    listing_cache: dict[str, list[dict[str, Any]]] = {}

    if args.verify and not args.dry_run:
        root_items = list_folder(gdrive_bin, "root")
        listing_cache["root"] = root_items
        videos_root = next(
            (str(i["id"]) for i in root_items if i.get("mimeType") == FOLDER_MIME and i.get("name") == args.drive_root_name),
            None,
        )
        if not videos_root:
            print(f"[MISSING] Drive root folder {args.drive_root_name!r} does not exist yet.", flush=True)
            return 1
    else:
        videos_root = ensure_folder(
            gdrive_bin, "root", args.drive_root_name, listing_cache, dry_run=args.dry_run
        )

    uploaded = 0
    skipped = 0
    missing = 0
    verified_files: list[Path] = []

    for idx, local_file in enumerate(files, start=1):
        rel = local_file.relative_to(source_dir)
        size = local_file.stat().st_size

        parent_id = videos_root
        missing_parent = False
        for part in rel.parent.parts:
            if args.verify:
                if parent_id not in listing_cache:
                    listing_cache[parent_id] = list_folder(gdrive_bin, parent_id)
                found_sub = next(
                    (
                        str(i["id"])
                        for i in listing_cache[parent_id]
                        if i.get("mimeType") == FOLDER_MIME and i.get("name") == part
                    ),
                    None,
                )
                if not found_sub:
                    missing_parent = True
                    break
                parent_id = found_sub
            else:
                parent_id = ensure_folder(
                    gdrive_bin, parent_id, part, listing_cache, dry_run=args.dry_run
                )

        if missing_parent:
            missing += 1
            print(f"[MISSING {idx}/{len(files)}] {rel} ({fmt_bytes(size)})", flush=True)
            continue

        if parent_id.startswith("dryrun:"):
            existing = None
        else:
            if parent_id not in listing_cache:
                listing_cache[parent_id] = list_folder(gdrive_bin, parent_id)
            existing = next(
                (
                    i
                    for i in listing_cache[parent_id]
                    if i.get("mimeType") != FOLDER_MIME
                    and i.get("name") == local_file.name
                    and int(i.get("size") or -1) == size
                ),
                None,
            )

        if existing:
            skipped += 1
            verified_files.append(local_file)
            if args.verify or args.dry_run:
                print(f"[OK {idx}/{len(files)}] {rel} ({fmt_bytes(size)})", flush=True)
            continue

        if args.verify:
            missing += 1
            print(f"[MISSING {idx}/{len(files)}] {rel} ({fmt_bytes(size)})", flush=True)
            continue

        if args.dry_run:
            uploaded += 1
            print(f"[WOULD UPLOAD {idx}/{len(files)}] {rel} ({fmt_bytes(size)})", flush=True)
            continue

        print(f"[UPLOAD {idx}/{len(files)}] {rel} ({fmt_bytes(size)}) ...", flush=True)
        t0 = time.monotonic()
        res = run_gdrive(
            gdrive_bin,
            ["mutate", "upload", str(local_file), "--parent", parent_id],
            expect_json=False,
        )
        dt_sec = max(time.monotonic() - t0, 0.1)
        speed = size / dt_sec
        uploaded += 1
        m = ID_RE.search(str(res))
        listing_cache[parent_id].append(
            {
                "id": m.group(1) if m else "uploaded",
                "name": local_file.name,
                "size": str(size),
                "mimeType": "application/octet-stream",
            }
        )
        print(
            f"  -> done in {dt_sec:.1f}s ({fmt_bytes(int(speed))}/s)",
            flush=True,
        )
        time.sleep(0.5)

    print(
        f"Summary: total={len(files)} | already_on_drive={skipped} | uploaded={uploaded} | missing={missing}",
        flush=True,
    )

    if args.verify and missing > 0:
        return 1

    if args.delete_verified:
        if not args.verify:
            print("[ERROR] --delete-verified requires --verify.", file=sys.stderr)
            return 2
        if missing > 0 or len(verified_files) != len(files):
            print("[ABORT] Refusing to delete local files because verification is incomplete.", file=sys.stderr)
            return 1
        for f in verified_files:
            f.unlink()
        for d in sorted((p for p in source_dir.rglob("*") if p.is_dir()), reverse=True):
            try:
                d.rmdir()
            except OSError:
                pass
        print(f"[DELETED] Removed {len(verified_files)} verified local files from {source_dir}.", flush=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
