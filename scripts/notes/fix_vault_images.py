#!/usr/bin/env python3
"""Convert PNGs in notes/assets/ to WebP and repair broken relative image links."""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote, unquote

SKIP_DIRS = {"assets", "templates"}
MD_LINK_RE = re.compile(r"(!?\[[^\]]*\]\()([^)]+)(\))")
WIKILINK_RE = re.compile(r"(!?\[\[)([^\]|#]+)((?:[|#][^\]]*)?\]\])")
FENCE_SPLIT_RE = re.compile(r"(```.*?```)", re.S)
URL_SAFE = "/:@!$&'()*+,;=-._~"


def is_valid_webp(path: Path) -> bool:
    try:
        if not path.is_file() or path.stat().st_size < 12:
            return False
        with path.open("rb") as fh:
            header = fh.read(12)
        return header[:4] == b"RIFF" and header[8:12] == b"WEBP"
    except OSError:
        return False


def convert_png_to_webp(png_path: Path, quality: int = 84) -> tuple[Path, int, int]:
    """Convert a single PNG to the smaller of lossy/lossless WebP and remove PNG."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError(
            "ffmpeg not found. Install on Fedora: sudo dnf install -y ffmpeg-free "
            "(cleanup: sudo dnf autoremove -y ffmpeg-free)"
        )

    webp_path = png_path.with_suffix(".webp")
    orig_size = png_path.stat().st_size

    with tempfile.TemporaryDirectory(dir=png_path.parent) as tmpdir:
        tmp = Path(tmpdir)
        lossy = tmp / "lossy.webp"
        lossless = tmp / "lossless.webp"

        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-v",
                "error",
                "-i",
                str(png_path),
                "-c:v",
                "libwebp",
                "-quality",
                str(quality),
                "-compression_level",
                "6",
                str(lossy),
            ],
            check=False,
        )
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-v",
                "error",
                "-i",
                str(png_path),
                "-c:v",
                "libwebp",
                "-lossless",
                "1",
                "-compression_level",
                "6",
                str(lossless),
            ],
            check=False,
        )

        candidates = [p for p in (lossy, lossless) if is_valid_webp(p)]
        if not candidates:
            raise RuntimeError(f"Failed to convert {png_path} to valid WebP")

        best = min(candidates, key=lambda p: p.stat().st_size)
        new_size = best.stat().st_size
        os.replace(best, webp_path)

    if not is_valid_webp(webp_path):
        raise RuntimeError(f"Post-move validation failed for {webp_path}")

    png_path.unlink()
    return webp_path, orig_size, new_size


def build_asset_index(assets_dir: Path) -> dict[str, list[Path]]:
    """Map lowercase filename -> list of asset Paths under assets_dir."""
    index: dict[str, list[Path]] = {}
    if not assets_dir.is_dir():
        return index
    for root, _, files in os.walk(assets_dir):
        for fname in files:
            p = Path(root) / fname
            index.setdefault(fname.lower(), []).append(p)
    return index


def iter_markdown_files(vault_root: Path) -> list[Path]:
    md_files: list[Path] = []
    for root, dirs, files in os.walk(vault_root):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS)
        for fname in sorted(files):
            if (
                fname.endswith(".md")
                and not fname.endswith(".excalidraw.md")
                and fname != "AGENTS.md"
            ):
                md_files.append(Path(root) / fname)
    return md_files


def _to_rel_url(target: Path, base_dir: Path, frag: str) -> str:
    rel = os.path.relpath(target, base_dir).replace(os.sep, "/")
    encoded = quote(rel, safe=URL_SAFE)
    return f"{encoded}#{frag}" if frag else encoded


def _infer_note_topic(md_path: Path, vault_root: Path, text: str) -> str:
    """Infer target assets/<topic>/ subfolder for a markdown note."""
    existing = re.search(r"assets/([^/)\s#]+)/", text)
    if existing:
        return existing.group(1)
    rel_parts = md_path.relative_to(vault_root).parts
    if len(rel_parts) >= 3:
        return rel_parts[1]
    stem = md_path.stem
    return stem[:-4] if stem.endswith("-ref") else stem


def organize_loose_assets(
    vault_root: Path,
    dry_run: bool = False,
    planned_webp: set[Path] | None = None,
) -> tuple[int, dict[Path, Path]]:
    """Move loose files at assets/ root into assets/<topic>/ based on referencing notes."""
    assets_dir = vault_root / "assets"
    if not assets_dir.is_dir():
        return 0, {}

    planned = planned_webp or set()
    loose_files: list[Path] = []
    for p in sorted(assets_dir.iterdir()):
        if not p.is_file():
            continue
        if dry_run and p.suffix.lower() == ".png" and p.with_suffix(".webp").resolve() in planned:
            loose_files.append(p.with_suffix(".webp"))
        else:
            loose_files.append(p)
    if not loose_files:
        return 0, {}

    loose_by_lower = {p.name.lower(): p for p in loose_files}
    file_topics: dict[Path, set[str]] = {p: set() for p in loose_files}

    for md_path in iter_markdown_files(vault_root):
        text = md_path.read_text(encoding="utf-8", errors="ignore")
        topic = _infer_note_topic(md_path, vault_root, text)
        parts = FENCE_SPLIT_RE.split(text)
        for idx in range(0, len(parts), 2):
            for match in MD_LINK_RE.finditer(parts[idx]):
                raw = match.group(2).strip()
                if not raw or raw.startswith(("http://", "https://", "mailto:", "#", "file://")):
                    continue
                decoded = unquote(raw.partition("#")[0])
                base = os.path.basename(decoded).lower()
                candidates = [base]
                if base.endswith(".png"):
                    candidates.insert(0, base[:-4] + ".webp")
                for cand in candidates:
                    if cand in loose_by_lower:
                        file_topics[loose_by_lower[cand]].add(topic)
                        break

    moved = 0
    planned_moves: dict[Path, Path] = {}
    for src, topics in file_topics.items():
        if len(topics) != 1:
            continue
        topic = next(iter(topics))
        dest_dir = assets_dir / topic
        dest = dest_dir / src.name
        if dest.exists():
            continue
        if dry_run:
            planned_moves[src.resolve()] = dest.resolve()
        else:
            dest_dir.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dest))
        moved += 1

    return moved, planned_moves


def fix_links_in_text(
    text: str,
    md_path: Path,
    asset_index: dict[str, list[Path]],
    planned_webp: set[Path] | None = None,
    planned_moves: dict[Path, Path] | None = None,
) -> tuple[str, int]:
    """Repair .png -> .webp and bare asset relative links outside fenced code blocks."""
    planned = planned_webp or set()
    moves = planned_moves or {}
    fixed = 0
    md_dir = md_path.parent

    def exists_or_planned(p: Path) -> bool:
        resolved = p.resolve()
        if resolved in moves:
            return False
        return p.exists() or resolved in planned or resolved in moves.values()

    def resolve_asset_by_name(name: str) -> Path | None:
        matches = asset_index.get(name.lower())
        if matches and len(matches) == 1:
            return matches[0]
        return None

    def replace_md_link(match: re.Match[str]) -> str:
        nonlocal fixed
        prefix, raw, suffix = match.group(1), match.group(2), match.group(3)
        target = raw.strip()
        if not target or target.startswith(
            ("http://", "https://", "mailto:", "#", "file://")
        ) or target in ("url", "./assets/..."):
            return match.group(0)

        path_part, _, frag = target.partition("#")
        decoded = unquote(path_part)
        if not decoded:
            return match.group(0)

        current = (md_dir / decoded).resolve()

        # Case 1: .png link whose sibling .webp exists (or is planned in dry-run)
        if decoded.lower().endswith(".png"):
            webp_candidate = current.with_suffix(".webp")
            if webp_candidate.resolve() in moves:
                webp_candidate = moves[webp_candidate.resolve()]
            if exists_or_planned(webp_candidate):
                new_target = _to_rel_url(webp_candidate, md_dir, frag)
                if new_target != target:
                    fixed += 1
                    return f"{prefix}{new_target}{suffix}"

        # Case 2: Broken or moved relative link whose file (or converted .webp) lives in assets/
        if current.resolve() in moves:
            new_target = _to_rel_url(moves[current.resolve()], md_dir, frag)
            if new_target != target:
                fixed += 1
                return f"{prefix}{new_target}{suffix}"

        if not exists_or_planned(current):
            base = os.path.basename(decoded)
            candidates = [base]
            if base.lower().endswith(".png"):
                candidates.insert(0, base[:-4] + ".webp")
            for cand_name in candidates:
                asset_path = resolve_asset_by_name(cand_name)
                if asset_path is not None:
                    new_target = _to_rel_url(asset_path, md_dir, frag)
                    if new_target != target:
                        fixed += 1
                        return f"{prefix}{new_target}{suffix}"

        return match.group(0)

    def replace_wikilink(match: re.Match[str]) -> str:
        nonlocal fixed
        prefix, target, suffix = match.group(1), match.group(2), match.group(3)
        stripped = target.strip()
        if stripped.lower().endswith(".png"):
            webp_name = stripped[:-4] + ".webp"
            base_webp = os.path.basename(webp_name)
            rel_candidate = (md_dir / webp_name).resolve()
            if exists_or_planned(rel_candidate) or resolve_asset_by_name(base_webp) is not None:
                fixed += 1
                return f"{prefix}{webp_name}{suffix}"
        return match.group(0)

    parts = FENCE_SPLIT_RE.split(text)
    for idx in range(0, len(parts), 2):
        seg = MD_LINK_RE.sub(replace_md_link, parts[idx])
        seg = WIKILINK_RE.sub(replace_wikilink, seg)
        parts[idx] = seg

    return "".join(parts), fixed


def find_root_orphans(vault_root: Path) -> list[Path]:
    """Return loose files directly under notes/assets/ not referenced by any note or canvas."""
    assets_dir = vault_root / "assets"
    if not assets_dir.is_dir():
        return []
    loose = sorted(p for p in assets_dir.iterdir() if p.is_file() and not p.name.startswith("."))
    if not loose:
        return []

    referenced_names: set[str] = set()
    for root, dirs, files in os.walk(vault_root):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS]
        for fname in files:
            if not (fname.endswith(".md") or fname.endswith(".canvas")):
                continue
            text = (Path(root) / fname).read_text(encoding="utf-8", errors="ignore")
            for m in MD_LINK_RE.finditer(text):
                raw = unquote(m.group(2).strip().split("#")[0])
                if raw:
                    referenced_names.add(os.path.basename(raw).lower())
            for m in WIKILINK_RE.finditer(text):
                raw = m.group(2).strip()
                if raw:
                    referenced_names.add(os.path.basename(raw).lower())
            if fname.endswith(".canvas"):
                for p in loose:
                    if p.name in text or quote(p.name, safe=URL_SAFE) in text:
                        referenced_names.add(p.name.lower())

    return [p for p in loose if p.name.lower() not in referenced_names]


def run(
    vault_root: Path,
    dry_run: bool = False,
    quality: int = 84,
    organize: bool = True,
    prune_orphans: bool = False,
) -> dict[str, int]:
    assets_dir = vault_root / "assets"
    pngs = sorted(
        Path(root) / fname
        for root, _, files in os.walk(assets_dir)
        for fname in files
        if fname.lower().endswith(".png")
    ) if assets_dir.is_dir() else []

    converted = 0
    bytes_before = 0
    bytes_after = 0
    planned_webp: set[Path] = set()

    for png in pngs:
        if dry_run:
            converted += 1
            bytes_before += png.stat().st_size
            planned_webp.add(png.with_suffix(".webp").resolve())
        else:
            _, before, after = convert_png_to_webp(png, quality=quality)
            converted += 1
            bytes_before += before
            bytes_after += after

    organized = 0
    planned_moves: dict[Path, Path] = {}
    if organize:
        organized, planned_moves = organize_loose_assets(
            vault_root, dry_run=dry_run, planned_webp=planned_webp
        )

    asset_index = build_asset_index(assets_dir)
    if dry_run:
        for webp_p in planned_webp:
            target_p = planned_moves.get(webp_p, webp_p)
            asset_index.setdefault(target_p.name.lower(), []).append(target_p)
        for src_p, dst_p in planned_moves.items():
            entries = [p for p in asset_index.get(src_p.name.lower(), []) if p.resolve() != src_p]
            if dst_p not in entries:
                entries.append(dst_p)
            asset_index[src_p.name.lower()] = entries

    md_updated = 0
    links_fixed = 0

    for md_path in iter_markdown_files(vault_root):
        original = md_path.read_text(encoding="utf-8", errors="ignore")
        updated, count = fix_links_in_text(
            original,
            md_path,
            asset_index,
            planned_webp=planned_webp,
            planned_moves=planned_moves,
        )
        if count > 0 and updated != original:
            md_updated += 1
            links_fixed += count
            if not dry_run:
                md_path.write_text(updated, encoding="utf-8")

    pruned = 0
    pruned_bytes = 0
    if prune_orphans:
        for orphan in find_root_orphans(vault_root):
            pruned += 1
            pruned_bytes += orphan.stat().st_size
            if not dry_run:
                orphan.unlink()

    return {
        "converted": converted,
        "organized": organized,
        "pruned": pruned,
        "bytes_saved": (max(0, bytes_before - bytes_after) + pruned_bytes) if not dry_run else 0,
        "md_updated": md_updated,
        "links_fixed": links_fixed,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Convert PNGs in notes/assets/ to WebP, organize loose assets into topic folders, and fix relative links."
    )
    parser.add_argument("--vault-root", default="notes", help="Path to Obsidian vault root")
    parser.add_argument("--dry-run", action="store_true", help="Report changes without writing")
    parser.add_argument("--quality", type=int, default=84, help="Lossy WebP quality (default: 84)")
    parser.add_argument(
        "--no-organize",
        action="store_true",
        help="Skip moving loose root assets into assets/<topic>/ subfolders",
    )
    parser.add_argument(
        "--prune-orphans",
        action="store_true",
        help="Remove unreferenced loose files remaining directly under notes/assets/",
    )
    args = parser.parse_args(argv)

    vault_root = Path(args.vault_root)
    if not vault_root.is_dir():
        print(f"Vault root not found: {vault_root}", file=sys.stderr)
        return 1

    stats = run(
        vault_root,
        dry_run=args.dry_run,
        quality=args.quality,
        organize=not args.no_organize,
        prune_orphans=args.prune_orphans,
    )
    mode = " (dry-run)" if args.dry_run else ""
    saved_kb = stats["bytes_saved"] / 1024
    prune_part = f" pruned={stats['pruned']}" if args.prune_orphans else ""
    print(
        f"Vault Fix Images{mode}: converted={stats['converted']} "
        f"organized={stats['organized']}{prune_part} saved={saved_kb:.1f}KB | "
        f"md_updated={stats['md_updated']} links_fixed={stats['links_fixed']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
