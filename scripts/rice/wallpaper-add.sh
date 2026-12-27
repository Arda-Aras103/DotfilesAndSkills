#!/usr/bin/env bash
set -euo pipefail

SCRIPT_PATH="$(readlink -f "${BASH_SOURCE[0]}")"
REPO_ROOT="$(cd "$(dirname "$SCRIPT_PATH")/../.." && pwd)"
WALL_ROOT="${WALLPAPER_ROOT:-$HOME/Pictures/Wallpapers}"
CYCLE_BIN="${WALLPAPER_CYCLE_BIN:-$REPO_ROOT/scripts/rice/wallpaper-cycle.sh}"

exec python3 - "$WALL_ROOT" "$CYCLE_BIN" "$@" <<'PY'
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import subprocess
import sys
import unicodedata

STATIC_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".avif", ".bmp", ".tif", ".tiff"}
LIVE_EXTS = {".mp4", ".webm", ".mkv", ".mov", ".m4v"}
PNG_WEBP_THRESHOLD_BYTES = 800 * 1024

TR_MAP = str.maketrans({
    "ğ": "g", "Ğ": "g",
    "ü": "u", "Ü": "u",
    "ş": "s", "Ş": "s",
    "ı": "i", "İ": "i",
    "ö": "o", "Ö": "o",
    "ç": "c", "Ç": "c",
})


def warn(msg: str) -> None:
    print(f"[wallpaper-add] WARN: {msg}", file=sys.stderr)


def die(msg: str) -> None:
    print(f"[wallpaper-add] ERROR: {msg}", file=sys.stderr)
    sys.exit(1)


def slugify(name: str) -> str:
    s = re.sub(r"\[[^\]]*\]", "", name)
    s = s.translate(TR_MAP)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    s = s.lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "wallpaper"


def human_size(num: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if num < 1024 or unit == "GB":
            return f"{num:.0f}{unit}" if unit == "B" else f"{num:.1f}{unit}"
        num /= 1024
    return f"{num:.1f}GB"


def probe_image(path: pathlib.Path) -> tuple[int, int]:
    res = subprocess.run(
        ["magick", "identify", "-format", "%w %h", f"{path}[0]"],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0 or not res.stdout.strip():
        die(f"Failed to probe image {path}: {res.stderr.strip()}")
    parts = res.stdout.strip().split()
    return int(parts[0]), int(parts[1])


def probe_video(path: pathlib.Path) -> dict:
    res = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "stream=codec_type,codec_name,pix_fmt,width,height",
            "-of", "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        die(f"Failed to probe video {path}: {res.stderr.strip()}")
    data = json.loads(res.stdout or "{}")
    streams = data.get("streams", [])
    vstream = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not vstream:
        die(f"No video stream found in {path}")
    return {
        "codec": (vstream.get("codec_name") or "").lower(),
        "pix_fmt": (vstream.get("pix_fmt") or "").lower(),
        "width": int(vstream.get("width") or 0),
        "height": int(vstream.get("height") or 0),
    }


_cached_h264_encoder: str | None = None


def detect_h264_encoder() -> str:
    global _cached_h264_encoder
    if _cached_h264_encoder is not None:
        return _cached_h264_encoder
    res = subprocess.run(
        ["ffmpeg", "-hide_banner", "-encoders"],
        capture_output=True,
        text=True,
        check=False,
    )
    out = res.stdout or ""
    if re.search(r"\blibx264\b", out):
        _cached_h264_encoder = "libx264"
    elif re.search(r"\blibopenh264\b", out):
        _cached_h264_encoder = "libopenh264"
    else:
        die("No H.264 encoder available in ffmpeg (checked libx264, libopenh264)")
    return _cached_h264_encoder


def ingest_image(
    src: pathlib.Path,
    wall_root: pathlib.Path,
    slug: str,
    portrait: bool,
    keep_res: bool,
    force: bool,
) -> pathlib.Path:
    w, h = probe_image(src)
    src_size = src.stat().st_size

    if max(w, h) < 1280:
        warn(f"Low resolution ({w}x{h}) for {src.name} — consider AI upscaling.")
    if h > w and not portrait:
        warn(f"Portrait dimensions ({w}x{h}) placed in Static/ — use --portrait for Portrait/.")

    needs_resize = (not keep_res) and (not portrait) and (w > 1920 or h > 1080)
    ext = src.suffix.lower()
    if ext in (".jpg", ".jpeg"):
        out_ext = ".jpg"
    elif ext == ".webp":
        out_ext = ".webp"
    elif ext == ".png":
        out_ext = ".webp" if (src_size > PNG_WEBP_THRESHOLD_BYTES or needs_resize) else ".png"
    else:
        out_ext = ".webp"

    target_dir = wall_root / ("Portrait" if portrait else "Static")
    target_dir.mkdir(parents=True, exist_ok=True)
    dest = target_dir / f"{slug}{out_ext}"
    if dest.exists() and not force:
        die(f"Destination already exists: {dest} (use --force or --name)")

    tmp = target_dir / f".{slug}.tmp{out_ext}"
    cmd = ["magick", f"{src}[0]", "-auto-orient", "-strip"]
    if needs_resize:
        cmd += ["-filter", "Lanczos", "-resize", "1920x1080>"]
    if out_ext == ".webp":
        cmd += ["-quality", "95"]
    elif out_ext == ".jpg":
        cmd += ["-quality", "94"]
    cmd.append(str(tmp))

    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        tmp.unlink(missing_ok=True)
        die(f"ImageMagick failed for {src.name}: {res.stderr.strip()}")

    os.chmod(tmp, 0o644)
    tmp.replace(dest)
    nw, nh = probe_image(dest)
    print(f"Added [Static{'/Portrait' if portrait else ''}] {dest} ({nw}x{nh}, {human_size(dest.stat().st_size)})")
    return dest


def ingest_video(
    src: pathlib.Path,
    wall_root: pathlib.Path,
    slug: str,
    keep_res: bool,
    force: bool,
) -> pathlib.Path:
    info = probe_video(src)
    w, h = info["width"], info["height"]
    if max(w, h) < 1280:
        warn(f"Low resolution video ({w}x{h}) for {src.name} — consider upscaling.")

    target_dir = wall_root / "Live"
    target_dir.mkdir(parents=True, exist_ok=True)
    dest = target_dir / f"{slug}.mp4"
    if dest.exists() and not force:
        die(f"Destination already exists: {dest} (use --force or --name)")

    tmp = target_dir / f".{slug}.tmp.mp4"
    needs_resize = (not keep_res) and (w > 1920 or h > 1080)
    can_copy = (info["codec"] == "h264") and (info["pix_fmt"] == "yuv420p") and (not needs_resize)

    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(src), "-map", "0:v:0", "-an", "-sn", "-dn"]
    if can_copy:
        cmd += ["-c:v", "copy"]
        mode = "stream-copy"
    else:
        enc = detect_h264_encoder()
        if needs_resize:
            vf = "scale='min(1920,iw)':'min(1080,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2"
        else:
            vf = "scale=trunc(iw/2)*2:trunc(ih/2)*2"
        cmd += ["-vf", vf, "-pix_fmt", "yuv420p", "-c:v", enc]
        if enc == "libx264":
            cmd += ["-crf", "20", "-preset", "medium"]
        else:
            cmd += ["-b:v", "4M"]
        mode = enc
    cmd += ["-movflags", "+faststart", str(tmp)]

    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        tmp.unlink(missing_ok=True)
        die(f"ffmpeg failed for {src.name}: {res.stderr.strip()}")

    os.chmod(tmp, 0o644)
    tmp.replace(dest)
    ninfo = probe_video(dest)
    print(f"Added [Live/{mode}] {dest} ({ninfo['width']}x{ninfo['height']}, {human_size(dest.stat().st_size)})")
    return dest


def collect_sources(raw_sources: list[str]) -> list[pathlib.Path]:
    files: list[pathlib.Path] = []
    for item in raw_sources:
        p = pathlib.Path(item).expanduser().resolve()
        if not p.exists():
            die(f"Source not found: {item}")
        if p.is_dir():
            for child in sorted(p.iterdir(), key=lambda x: x.name):
                if child.is_file() and child.suffix.lower() in (STATIC_EXTS | LIVE_EXTS):
                    files.append(child)
        elif p.is_file():
            files.append(p)
    if not files:
        die("No supported image or video files found.")
    return files


def main() -> None:
    wall_root = pathlib.Path(sys.argv[1])
    cycle_bin = pathlib.Path(sys.argv[2])

    parser = argparse.ArgumentParser(
        prog="wallpaper-add",
        description="Optimize, sanitize (kebab-case, 644), and ingest static/live wallpapers.",
    )
    parser.add_argument("sources", nargs="+", help="Image/video file(s) or directory to ingest")
    parser.add_argument("-n", "--name", help="Custom kebab-case slug (single file only)")
    parser.add_argument("--portrait", action="store_true", help="Store static image in Portrait/ instead of Static/")
    parser.add_argument("--keep-res", action="store_true", help="Keep resolution above 1920x1080 without downscaling")
    parser.add_argument("--accent", help="Set manual #rrggbb accent override in accents.json")
    parser.add_argument("--apply", action="store_true", help="Immediately apply the ingested wallpaper")
    parser.add_argument("--move", action="store_true", help="Remove source file after successful ingest")
    parser.add_argument("--force", action="store_true", help="Overwrite destination if it already exists")
    parser.add_argument("--no-cache", action="store_true", help="Skip refreshing wallpaper-cycle accent cache")
    args = parser.parse_args(sys.argv[3:])

    files = collect_sources(args.sources)
    if args.name and len(files) > 1:
        die("--name can only be used with a single source file.")
    if args.accent and not re.fullmatch(r"#?[0-9a-fA-F]{6}", args.accent.strip()):
        die(f"Invalid --accent hex color: {args.accent!r}")

    ingested: list[pathlib.Path] = []
    for src in files:
        ext = src.suffix.lower()
        slug = slugify(args.name if args.name else src.stem)
        if ext in STATIC_EXTS:
            dest = ingest_image(src, wall_root, slug, args.portrait, args.keep_res, args.force)
        elif ext in LIVE_EXTS:
            if args.portrait:
                warn(f"--portrait ignored for video {src.name}; placing in Live/.")
            dest = ingest_video(src, wall_root, slug, args.keep_res, args.force)
        else:
            warn(f"Skipping unsupported file: {src.name}")
            continue
        if args.move and src.resolve() != dest.resolve():
            src.unlink()
        ingested.append(dest)

    cycleable = [p for p in ingested if p.parent.name in ("Static", "Live")]
    if not cycleable or not cycle_bin.exists():
        return

    if args.accent:
        for dest in cycleable:
            subprocess.run(["bash", str(cycle_bin), "set-accent", args.accent.strip(), dest.name], check=True)

    if args.apply:
        subprocess.run(["bash", str(cycle_bin), "set", str(cycleable[-1])], check=True)
    elif not args.no_cache:
        subprocess.run(
            ["bash", str(cycle_bin), "list"],
            stdout=subprocess.DEVNULL,
            check=False,
        )

    if not args.no_cache:
        subprocess.run(
            ["bash", str(cycle_bin), "prebuild-cursors"],
            stdout=subprocess.DEVNULL,
            check=False,
        )


if __name__ == "__main__":
    main()
PY
