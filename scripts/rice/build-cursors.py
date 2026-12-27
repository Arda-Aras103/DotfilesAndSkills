#!/usr/bin/env python3
"""Build clean Bibata + illustrated Cyber-Katana / Spear of Longinus XCursor themes."""

import argparse
import array
import colorsys
import json
import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

IMAGE_CHUNK_TYPE = 0xFFFD0002
XCUR_VERSION = 0x10000
CURSOR_SIZES = [16, 20, 22, 24, 28, 32, 36, 40, 44, 48, 56, 64, 72, 96]

DEFAULT_CUSTOM_DIR = Path(__file__).resolve().parents[2] / "configs/kde/cursors"

THEMES = {
    "Bibata-Tokyo-Night": {
        "slug": "tokyo-night",
        "comment": "Bibata Modern cursor themed for Tokyo Night",
        "custom_variant": "Bibata-Tokyo-Katana",
        "custom_comment": "Bibata Modern + Neon Cyber-Katana cursor themed for Tokyo Night",
        "body": (26, 27, 38),       # #1a1b26
        "outline": (122, 162, 247), # #7aa2f7
        "accents": {
            "red": (247, 118, 142),   # #f7768e
            "amber": (224, 175, 104), # #e0af68
            "green": (158, 206, 106), # #9ece6a
            "blue": (125, 207, 255),  # #7dcfff
        },
    },
}


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.strip().lstrip("#")
    if len(h) != 6:
        raise ValueError(f"Expected 6-digit hex color, got {hex_color!r}")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def make_accent_spec(accent_hex: str) -> dict:
    rgb = hex_to_rgb(accent_hex)
    norm = f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"
    return {
        "slug": "tokyo-night",
        "comment": f"Bibata Modern cursor themed for Tokyo Night ({norm})",
        "body": (26, 27, 38),
        "outline": rgb,
        "accents": {
            "red": (247, 118, 142),
            "amber": (224, 175, 104),
            "green": (158, 206, 106),
            "blue": rgb,
        },
    }


def lerp_rgb(c0: tuple[int, int, int], c1: tuple[int, int, int], t: float) -> tuple[float, float, float]:
    return (
        c0[0] + (c1[0] - c0[0]) * t,
        c0[1] + (c1[1] - c0[1]) * t,
        c0[2] + (c1[2] - c0[2]) * t,
    )


def make_remapper(spec: dict):
    body = spec["body"]
    outline = spec["outline"]
    accents = spec["accents"]
    cache: dict[int, int] = {0: 0}

    def remap(px: int) -> int:
        cached = cache.get(px)
        if cached is not None:
            return cached

        a = (px >> 24) & 0xFF
        if a == 0:
            cache[px] = 0
            return 0

        ur = min(255, round(((px >> 16) & 0xFF) * 255 / a))
        ug = min(255, round(((px >> 8) & 0xFF) * 255 / a))
        ub = min(255, round((px & 0xFF) * 255 / a))

        mx = max(ur, ug, ub)
        mn = min(ur, ug, ub)
        sat = mx - mn

        if sat <= 18:
            lum = (ur + ug + ub) / 765.0
            nr, ng, nb = lerp_rgb(outline, body, lum)
        else:
            h, _s, v = colorsys.rgb_to_hsv(ur / 255.0, ug / 255.0, ub / 255.0)
            if h < 0.08 or h >= 0.88:
                key = "red"
            elif h < 0.19:
                key = "amber"
            elif h < 0.45:
                key = "green"
            else:
                key = "blue"
            target = accents[key]
            base = lerp_rgb(outline, body, v)
            accent = (target[0] * v, target[1] * v, target[2] * v)
            nr, ng, nb = lerp_rgb(base, accent, min(1.0, sat / 80.0))

        af = a / 255.0
        pr = min(a, max(0, round(nr * af)))
        pg = min(a, max(0, round(ng * af)))
        pb = min(a, max(0, round(nb * af)))
        out = (a << 24) | (pr << 16) | (pg << 8) | pb
        cache[px] = out
        return out

    return remap


def recolor_xcursor_bytes(raw: bytes, remap, max_size: int | None = None) -> bytes:
    magic, hdr, _ver, ntoc = struct.unpack_from("<4sIII", raw, 0)
    if magic != b"Xcur":
        return raw

    need_swap = sys.byteorder != "little"
    if max_size is None:
        buf = bytearray(raw)
        pos = hdr
        for _ in range(ntoc):
            ctype, _subtype, offset = struct.unpack_from("<III", raw, pos)
            pos += 12
            if ctype != IMAGE_CHUNK_TYPE:
                continue
            hdr_fields = struct.unpack_from("<9I", raw, offset)
            w, h = hdr_fields[4], hdr_fields[5]
            px_start = offset + 36
            px_end = px_start + (w * h * 4)
            arr = array.array("I")
            arr.frombytes(buf[px_start:px_end])
            if need_swap:
                arr.byteswap()
            arr = array.array("I", map(remap, arr))
            if need_swap:
                arr.byteswap()
            buf[px_start:px_end] = arr.tobytes()
        return bytes(buf)

    kept_entries: list[tuple[int, int, bytes]] = []
    pos = hdr
    for _ in range(ntoc):
        ctype, subtype, offset = struct.unpack_from("<III", raw, pos)
        pos += 12
        if ctype == IMAGE_CHUNK_TYPE:
            hdr_fields = struct.unpack_from("<9I", raw, offset)
            w, h = hdr_fields[4], hdr_fields[5]
            if w > max_size or h > max_size:
                continue
            px_start = offset + 36
            px_end = px_start + (w * h * 4)
            arr = array.array("I")
            arr.frombytes(raw[px_start:px_end])
            if need_swap:
                arr.byteswap()
            arr = array.array("I", map(remap, arr))
            if need_swap:
                arr.byteswap()
            kept_entries.append((ctype, subtype, raw[offset:px_start] + arr.tobytes()))
        else:
            ch_hdr, _ct, _st, _cv = struct.unpack_from("<4I", raw, offset)
            # Comment chunk: header(16) + length(4) + string(length)
            if ctype == 0xFFFE0001 and ch_hdr >= 20:
                slen = struct.unpack_from("<I", raw, offset + 16)[0]
                kept_entries.append((ctype, subtype, raw[offset:offset + ch_hdr + slen]))

    if not kept_entries:
        return recolor_xcursor_bytes(raw, remap, max_size=None)

    new_ntoc = len(kept_entries)
    new_header = struct.pack("<4sIII", b"Xcur", 16, XCUR_VERSION, new_ntoc)
    toc = bytearray()
    payload = bytearray()
    cur_off = 16 + new_ntoc * 12
    for ctype, subtype, chunk in kept_entries:
        toc.extend(struct.pack("<III", ctype, subtype, cur_off))
        payload.extend(chunk)
        cur_off += len(chunk)
    return new_header + bytes(toc) + bytes(payload)


def build_xcursor_from_image(img_path: Path, hotspot_128: tuple[int, int], sizes: list[int]) -> bytes:
    chunks: list[tuple[int, bytes]] = []
    is_svg = img_path.suffix.lower() == ".svg"

    for size in sizes:
        cmd = ["magick", "-background", "none"]
        if is_svg:
            cmd.extend(["-density", "384"])
        cmd.extend([str(img_path), "-resize", f"{size}x{size}!", "-depth", "8", "rgba:-"])
        rgba = subprocess.run(cmd, check=True, capture_output=True).stdout
        expected = size * size * 4
        if len(rgba) != expected:
            raise ValueError(f"Unexpected RGBA length {len(rgba)} != {expected} for {img_path} at {size}px")

        pixels = array.array("I")
        for off in range(0, expected, 4):
            r = rgba[off]
            g = rgba[off + 1]
            b = rgba[off + 2]
            a = rgba[off + 3]
            if a == 0:
                pixels.append(0)
            elif a == 255:
                pixels.append((255 << 24) | (r << 16) | (g << 8) | b)
            else:
                af = a / 255.0
                pr = min(a, round(r * af))
                pg = min(a, round(g * af))
                pb = min(a, round(b * af))
                pixels.append((a << 24) | (pr << 16) | (pg << 8) | pb)

        if sys.byteorder != "little":
            pixels.byteswap()

        hx = min(size - 1, max(0, round(hotspot_128[0] * size / 128.0)))
        hy = min(size - 1, max(0, round(hotspot_128[1] * size / 128.0)))
        chunk_hdr = struct.pack("<9I", 36, IMAGE_CHUNK_TYPE, size, 1, size, size, hx, hy, 50)
        chunks.append((size, chunk_hdr + pixels.tobytes()))

    ntoc = len(chunks)
    header = struct.pack("<4sIII", b"Xcur", 16, XCUR_VERSION, ntoc)
    toc_entries = bytearray()
    payload = bytearray()
    offset = 16 + ntoc * 12

    for size, chunk in chunks:
        toc_entries.extend(struct.pack("<III", IMAGE_CHUNK_TYPE, size, offset))
        payload.extend(chunk)
        offset += len(chunk)

    return header + bytes(toc_entries) + bytes(payload)


def ensure_symlink(target: Path, link_path: Path) -> None:
    if link_path.is_symlink():
        if Path(os.readlink(link_path)) == target:
            return
        link_path.unlink()
    elif link_path.exists():
        shutil.rmtree(link_path)
    link_path.symlink_to(target)


def load_hotspots(custom_dir: Path) -> dict:
    hp_file = custom_dir / "hotspots.json"
    if hp_file.is_file():
        return json.loads(hp_file.read_text(encoding="utf-8"))
    return {}


def write_theme_metadata(theme_dir: Path, theme_name: str, comment: str) -> None:
    (theme_dir / "index.theme").write_text(
        f"[Icon Theme]\nName={theme_name}\nComment={comment}\nInherits=hicolor\n",
        encoding="utf-8",
    )
    (theme_dir / "cursor.theme").write_text(
        f"[Icon Theme]\nName={theme_name}\nInherits={theme_name}\n",
        encoding="utf-8",
    )


def replace_dir_atomically(tmp_dir: Path, final_dir: Path) -> None:
    if final_dir.is_symlink():
        final_dir.unlink()
    elif final_dir.exists():
        shutil.rmtree(final_dir)
    tmp_dir.rename(final_dir)


def build_clean_theme(
    base_dir: Path,
    out_dir: Path,
    theme_name: str,
    spec: dict,
    max_size: int | None = None,
) -> Path:
    base_cursors = base_dir / "cursors"
    theme_dir = out_dir / theme_name
    tmp_dir = out_dir / f".{theme_name}.{os.getpid()}.tmp"
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir)
    tmp_cursors = tmp_dir / "cursors"
    tmp_cursors.mkdir(parents=True, exist_ok=True)

    remap = make_remapper(spec)
    for entry in base_cursors.iterdir():
        dst = tmp_cursors / entry.name
        if entry.is_symlink():
            os.symlink(os.readlink(entry), dst)
        elif entry.is_file():
            dst.write_bytes(recolor_xcursor_bytes(entry.read_bytes(), remap, max_size=max_size))

    write_theme_metadata(tmp_dir, theme_name, spec["comment"])
    replace_dir_atomically(tmp_dir, theme_dir)
    return theme_dir


def build_custom_variant(
    clean_dir: Path,
    out_dir: Path,
    custom_dir: Path,
    hotspots: dict,
    spec: dict,
) -> str | None:
    variant_name = spec.get("custom_variant")
    slug = spec["slug"]
    theme_custom = custom_dir / slug
    if not variant_name or not theme_custom.is_dir():
        return None

    overrides: dict[str, Path] = {}
    for cursor_name in ("left_ptr", "hand2"):
        for ext in (".png", ".svg"):
            cand = theme_custom / f"{cursor_name}{ext}"
            if cand.is_file():
                overrides[cursor_name] = cand
                break
    if not overrides:
        return None

    tmp_dir = out_dir / f".{variant_name}.tmp"
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir)
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp_cursors = tmp_dir / "cursors"
    shutil.copytree(clean_dir / "cursors", tmp_cursors, symlinks=True)

    slug_hotspots = hotspots.get(slug, {})
    for cursor_name, img_path in overrides.items():
        default_hp = [5, 5] if cursor_name == "left_ptr" else [34, 10]
        hp = tuple(slug_hotspots.get(cursor_name, default_hp))
        xcur_bytes = build_xcursor_from_image(img_path, hp, CURSOR_SIZES)
        dst = tmp_cursors / cursor_name
        if dst.is_symlink():
            dst.unlink()
        dst.write_bytes(xcur_bytes)

    write_theme_metadata(tmp_dir, variant_name, spec["custom_comment"])
    replace_dir_atomically(tmp_dir, out_dir / variant_name)
    return variant_name


def main() -> int:
    parser = argparse.ArgumentParser(description="Build clean Bibata + illustrated XCursor variants.")
    parser.add_argument(
        "--base",
        type=Path,
        default=Path.home() / ".local/share/icons/Bibata-Modern-Ice",
        help="Path to base Bibata-Modern-Ice cursor theme",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path.home() / ".local/share/icons",
        help="Output icon theme directory",
    )
    parser.add_argument(
        "--custom-dir",
        type=Path,
        default=DEFAULT_CUSTOM_DIR,
        help="Directory containing per-theme left_ptr/hand2 SVG or PNG overrides",
    )
    parser.add_argument(
        "--accent",
        type=str,
        default=None,
        help="Build a single dynamic accent cursor theme for this #rrggbb color",
    )
    parser.add_argument(
        "--theme-name",
        type=str,
        default=None,
        help="Override output theme name when --accent is specified",
    )
    parser.add_argument(
        "--max-size",
        type=int,
        default=None,
        help="Optional max cursor pixel size to keep (e.g. 48 for fast/compact dynamic themes)",
    )
    parser.add_argument(
        "--skip-custom",
        action="store_true",
        help="Skip building illustrated custom variants (e.g. Bibata-Tokyo-Katana)",
    )
    parser.add_argument(
        "--legacy-dir",
        type=Path,
        default=None,
        help="Optional legacy ~/.icons symlink directory (auto-used only for default ~/.local/share/icons)",
    )
    args = parser.parse_args()

    base_dir = args.base.expanduser()
    out_dir = args.out_dir.expanduser()
    custom_dir = args.custom_dir.expanduser()
    if not (base_dir / "cursors").is_dir():
        print(f"Error: base cursor theme not found at {base_dir}", file=sys.stderr)
        return 1

    out_dir.mkdir(parents=True, exist_ok=True)
    built: list[str] = []
    if args.accent:
        rgb = hex_to_rgb(args.accent)
        slug_hex = f"{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"
        theme_name = args.theme_name or f"Bibata-Tokyo-{slug_hex}"
        max_sz = args.max_size if args.max_size is not None else 48
        spec = make_accent_spec(f"#{slug_hex}")
        build_clean_theme(base_dir, out_dir, theme_name, spec, max_size=max_sz)
        built.append(theme_name)
    else:
        hotspots = load_hotspots(custom_dir)
        for theme_name, spec in THEMES.items():
            clean_dir = build_clean_theme(base_dir, out_dir, theme_name, spec, max_size=args.max_size)
            built.append(theme_name)
            if not args.skip_custom:
                variant = build_custom_variant(clean_dir, out_dir, custom_dir, hotspots, spec)
                if variant:
                    built.append(variant)

    default_icons = (Path.home() / ".local/share/icons").resolve()
    legacy_icons: Path | None = None
    if args.legacy_dir is not None:
        legacy_icons = args.legacy_dir.expanduser()
    elif out_dir.resolve() == default_icons:
        legacy_icons = Path.home() / ".icons"

    if legacy_icons is not None:
        legacy_icons.mkdir(parents=True, exist_ok=True)
        for name in [*built, base_dir.name]:
            src = out_dir / name
            if src.is_dir():
                ensure_symlink(src, legacy_icons / name)

    print("Built cursor themes:", ", ".join(built))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
