#!/usr/bin/env python3
"""Inspect, import, and audit Google Docs Markdown exports for an Obsidian vault."""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

IMG_DEF_RE = re.compile(
    r"^\[image(\d+)\]:\s*<data:image/([a-zA-Z0-9.+-]+);base64,([A-Za-z0-9+/=]+)>$"
)
IMG_REF_RE = re.compile(r"!\[\]\[image(\d+)\]")

MAGIC_SIGNATURES: dict[str, tuple[bytes, str]] = {
    "png": (b"\x89PNG\r\n\x1a\n", "png"),
    "jpeg": (b"\xff\xd8\xff", "jpg"),
    "jpg": (b"\xff\xd8\xff", "jpg"),
    "webp": (b"RIFF", "webp"),
}


def gfm_slug(title: str) -> str:
    """Compute GitHub-Flavored Markdown / Obsidian heading anchor slug."""
    s = title.strip().lower()
    s = re.sub(r"[`*_]", "", s)
    out = [ch for ch in s if ch.isalnum() or ch in (" ", "-", "_")]
    return "".join(out).replace(" ", "-")


def split_body_and_defs(lines: list[str]) -> tuple[list[str], int | None]:
    """Split document into body lines and index of first [imageN]: data URI line."""
    for idx, line in enumerate(lines):
        if IMG_DEF_RE.match(line.strip()):
            return lines[:idx], idx
    return lines, None


def parse_image_defs(lines: list[str], def_idx: int | None) -> dict[int, tuple[str, bytes]]:
    """Decode all base64 image definitions and validate magic bytes."""
    if def_idx is None:
        return {}
    images: dict[int, tuple[str, bytes]] = {}
    for line in lines[def_idx:]:
        s = line.strip()
        if not s:
            continue
        m = IMG_DEF_RE.match(s)
        if not m:
            continue
        num = int(m.group(1))
        mime_sub = m.group(2).lower()
        raw = base64.b64decode(m.group(3))
        ext = validate_image_bytes(raw, mime_sub, f"image{num}")
        images[num] = (ext, raw)
    return images


def validate_image_bytes(raw: bytes, hint_ext: str, label: str) -> str:
    """Verify PNG, JPEG, or WebP magic header and return canonical extension."""
    if not raw:
        raise ValueError(f"{label}: empty image payload")
    norm = hint_ext.lower().lstrip(".")
    if norm in MAGIC_SIGNATURES:
        magic, ext = MAGIC_SIGNATURES[norm]
        if not raw.startswith(magic):
            raise ValueError(f"{label}: invalid {norm} magic header")
        if ext == "webp" and raw[8:12] != b"WEBP":
            raise ValueError(f"{label}: invalid WebP header")
        return ext
    for _, (magic, ext) in MAGIC_SIGNATURES.items():
        if raw.startswith(magic):
            if ext == "webp" and raw[8:12] != b"WEBP":
                continue
            return ext
    raise ValueError(f"{label}: unsupported or corrupt image bytes")


def unescape_outside_math(text: str, is_table_row: bool = False) -> str:
    """Unescape Google Docs backslash artifacts outside $...$ inline math spans."""
    parts = re.split(r"((?<!\\)\$[^$\n]+?(?<!\\)\$)", text)
    out: list[str] = []
    replacements = [
        (r"\#", "#"),
        (r"\.", "."),
        (r"\=", "="),
        (r"\+", "+"),
        (r"\-", "-"),
        (r"\<", "<"),
        (r"\>", ">"),
        (r"\[", "["),
        (r"\]", "]"),
        (r"\_", "_"),
        (r"\$", "$"),
        (r"\(", "("),
        (r"\)", ")"),
        (r"\&", "&"),
        (r"\/", "/"),
        (r"\~", "~"),
        (r"\{", "{"),
        (r"\}", "}"),
    ]
    for part in parts:
        if part.startswith("$") and part.endswith("$") and len(part) >= 2:
            if part == r"$\rightarrow$":
                out.append("→")
            elif part == r"$\leftrightarrow$":
                out.append("↔")
            else:
                out.append(part)
        else:
            p = part
            for old, new in replacements:
                p = p.replace(old, new)
            if not is_table_row:
                p = p.replace(r"\|", "|")
            p = p.replace("⟶", "→")
            out.append(p)
    return "".join(out)


def unescape_code_line(line: str) -> str:
    """Unescape Google Docs artifacts inside recovered code blocks."""
    s = line.rstrip()
    if s.startswith("**") and s.endswith("**") and len(s) >= 4:
        s = s[2:-2]
    for old, new in [
        (r"\#", "#"),
        (r"\[", "["),
        (r"\]", "]"),
        (r"\=", "="),
        (r"\*", "*"),
        (r"\_", "_"),
        (r"\<", "<"),
        (r"\>", ">"),
        (r"\-", "-"),
        (r"\+", "+"),
        (r"\&", "&"),
        (r"\/", "/"),
        (r"\(", "("),
        (r"\)", ")"),
        (r"\\", "\\"),
        (r"\!", "!"),
        (r"\~", "~"),
        (r"\{", "{"),
        (r"\}", "}"),
    ]:
        s = s.replace(old, new)
    return s


def strip_heading_bold(text: str) -> str:
    h = text.strip()
    if h.startswith("**") and h.endswith("**") and h.count("**") == 2:
        return h[2:-2].strip()
    return h


def cmd_inspect(args: argparse.Namespace) -> int:
    src = Path(args.input).resolve()
    lines = src.read_text(encoding="utf-8").splitlines()
    body, def_idx = split_body_and_defs(lines)

    mimes: Counter[str] = Counter()
    if def_idx is not None:
        for l in lines[def_idx:]:
            m = IMG_DEF_RE.match(l.strip())
            if m:
                mimes[m.group(2).lower()] += 1

    esc_headings = 0
    esc_fences = 0
    empty_headings = 0
    setext_traps: list[int] = []
    broken_table_rows: list[int] = []
    major_headings: list[tuple[int, str]] = []

    in_table = False
    expected_cols: int | None = None
    for idx, raw in enumerate(body, 1):
        s = raw.rstrip()
        if re.match(r"^\s*\*{0,2}\\#{1,6}", s):
            esc_headings += 1
        if re.search(r"\\`\\`\\`", s):
            esc_fences += 1
        if re.match(r"^\s*\\?#{1,6}\s*$", s):
            empty_headings += 1
        if s.strip() in ("---", "—-", "—") and idx > 1 and body[idx - 2].strip() != "":
            setext_traps.append(idx)
        if re.match(r"^\s*\*{0,2}\\?#{1,2}(?:\s+|$)", s) and not re.match(r"^\s*\*{0,2}\\?#{3,}", s):
            major_headings.append((idx, s.strip()))

        if s.lstrip().startswith("|"):
            row = re.sub(r"\\\|", "", s.strip()).strip("|")
            cols = len(row.split("|"))
            if not in_table:
                in_table = True
                expected_cols = cols
            elif cols != expected_cols:
                broken_table_rows.append(idx)
        else:
            in_table = False
            expected_cols = None

    print(f"File: {src}")
    print(f"Total lines: {len(lines)} | Body lines: {len(body)} | Image defs: {sum(mimes.values())} ({dict(mimes)})")
    print(
        f"Artifacts: escaped_headings={esc_headings}, escaped_fences={esc_fences}, "
        f"empty_headings={empty_headings}, setext_traps={len(setext_traps)}, "
        f"broken_table_rows={broken_table_rows[:10]}"
    )
    print(f"Major H1/H2 headings ({len(major_headings)}):")
    for ln, txt in major_headings[:80]:
        print(f"  L{ln:4d}: {txt[:100]}")
    if len(major_headings) > 80:
        print(f"  ... ({len(major_headings) - 80} more)")
    return 0


def postprocess_blocks(lines: list[str]) -> list[str]:
    result: list[str] = []
    in_code = False
    n = len(lines)

    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("```"):
            if not in_code:
                if result and result[-1].strip() != "":
                    result.append("")
                result.append(line)
                in_code = True
            else:
                result.append(line)
                in_code = False
                if i + 1 < n and lines[i + 1].strip() != "":
                    result.append("")
            continue

        if in_code:
            result.append(line)
            continue

        is_table = stripped.startswith("|")
        prev_is_table = bool(result and result[-1].strip().startswith("|"))
        if is_table and not prev_is_table and result and result[-1].strip() != "":
            result.append("")
        if not is_table and prev_is_table and stripped != "":
            result.append("")

        if stripped == "---":
            if result and result[-1].strip() != "":
                result.append("")
            result.append("---")
            if i + 1 < n and lines[i + 1].strip() != "":
                result.append("")
            continue

        result.append(line)

    collapsed: list[str] = []
    for line in result:
        if line.strip() == "":
            if not collapsed or collapsed[-1] != "":
                collapsed.append("")
        else:
            collapsed.append(line.rstrip())

    while collapsed and collapsed[0] == "":
        collapsed.pop(0)
    while collapsed and collapsed[-1] == "":
        collapsed.pop()
    return collapsed


def build_toc(body_lines: list[str], max_level: int = 2) -> list[str]:
    toc = ["## İçindekiler", ""]
    in_code = False
    entries = 0
    for l in body_lines:
        if l.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        m = re.match(r"^(#{2,6})\s+(.*)$", l)
        if not m:
            continue
        lvl = len(m.group(1))
        if lvl > max_level:
            continue
        title = m.group(2).strip()
        indent = "  " * (lvl - 2)
        toc.append(f"{indent}- [{title}](#{gfm_slug(title)})")
        entries += 1
    if entries == 0:
        return []
    toc.extend(["", "---", ""])
    return toc


def cmd_import(args: argparse.Namespace) -> int:
    src = Path(args.input).resolve()
    out_path = Path(args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    all_lines = src.read_text(encoding="utf-8").splitlines()
    body_all, def_idx = split_body_and_defs(all_lines)
    image_defs = parse_image_defs(all_lines, def_idx)

    start = max(1, args.start_line or 1)
    end = min(len(body_all), args.end_line or len(body_all))
    raw_lines = body_all[start - 1 : end]

    # Collect referenced image numbers in order of first appearance
    ref_nums: list[int] = []
    seen: set[int] = set()
    for l in raw_lines:
        for m in IMG_REF_RE.finditer(l):
            n = int(m.group(1))
            if n not in seen:
                seen.add(n)
                ref_nums.append(n)

    img_map: dict[int, str] = {}
    if ref_nums:
        if args.assets_dir:
            assets_dir = Path(args.assets_dir).resolve()
        else:
            slug = re.sub(r"[^a-z0-9]+", "-", args.course.lower()).strip("-") or "course"
            assets_dir = out_path.parent.parent / "assets" / slug
        assets_dir.mkdir(parents=True, exist_ok=True)
        for idx, global_num in enumerate(ref_nums, 1):
            if global_num not in image_defs:
                raise KeyError(f"Referenced image{global_num} has no base64 definition")
            ext, raw_bytes = image_defs[global_num]
            fname = f"img-{idx:02d}.{ext}"
            target = assets_dir / fname
            target.write_bytes(raw_bytes)
            rel = os.path.relpath(target, out_path.parent).replace(os.sep, "/")
            img_map[global_num] = f"![]({rel})"

    def replace_imgs(txt: str) -> str:
        return IMG_REF_RE.sub(lambda m: img_map[int(m.group(1))], txt)

    cleaned: list[str] = []
    in_code = False
    default_lang = args.default_lang or ""

    for raw in raw_lines:
        s = raw.rstrip()

        m_esc_fence = re.match(r"^\s*\*{0,2}\\`\\`\\`(?:\s*(.*?))?\*{0,2}\s*$", s)
        if m_esc_fence:
            label = (m_esc_fence.group(1) or "").strip()
            if label.endswith("**"):
                label = label[:-2].strip()
            if not in_code:
                if label:
                    cleaned.extend(["", f"**{label}:**", ""])
                cleaned.append(f"```{default_lang}")
                in_code = True
            else:
                cleaned.append("```")
                in_code = False
            continue

        if s.lstrip().startswith("```"):
            if not in_code:
                fence = s.strip()
                if fence in ("```", "```c#") and default_lang:
                    fence = f"```{default_lang}"
                elif fence == "```c#":
                    fence = "```csharp"
                cleaned.append(fence)
                in_code = True
            else:
                cleaned.append("```")
                in_code = False
            continue

        if in_code:
            cleaned.append(unescape_code_line(s))
            continue

        if s.strip() in ("*", ">", "—", "—-"):
            continue
        if re.match(r"^\s*\\?#{1,6}\s*$", s):
            continue

        if re.match(r"^\s*>\s+", s) and not s.lstrip().startswith("> [!"):
            s = re.sub(r"^\s*>\s+", "", s)

        m_img_wrap = re.match(r"^\*{0,2}(!\[\]\[image\d+\])\*{0,2},?\s*$", s.strip())
        if m_img_wrap:
            cleaned.extend(["", replace_imgs(m_img_wrap.group(1)), ""])
            continue

        if re.fullmatch(r"(?:!\[\]\[image\d+\])+", s.strip()):
            cleaned.append("")
            for im in IMG_REF_RE.finditer(s.strip()):
                cleaned.extend([img_map[int(im.group(1))], ""])
            continue

        is_table = s.lstrip().startswith("|")
        s = unescape_outside_math(s, is_table_row=is_table)
        if not s:
            cleaned.append("")
            continue

        if s.startswith(r"*\*") and s.endswith(r"\**"):
            s = "*" + s[3:-3] + "*"

        m_bhead = re.match(r"^\*\*\s*(#{1,6})\s+(.*?)\*\*\s*$", s)
        if m_bhead:
            s = f"{m_bhead.group(1)} {m_bhead.group(2).strip()}"
        else:
            m_bhead2 = re.match(r"^\*\*(#{1,6})\*\*\s+(.*)$", s)
            if m_bhead2:
                s = f"{m_bhead2.group(1)} {m_bhead2.group(2).strip()}"

        m_head = re.match(r"^\s*\\?(#{1,6})\s+(.*)$", s)
        if m_head:
            level = min(6, len(m_head.group(1)) + args.shift_heading)
            title = strip_heading_bold(m_head.group(2))
            if IMG_REF_RE.search(title):
                imgs = [img_map[int(m.group(1))] for m in IMG_REF_RE.finditer(title)]
                title = IMG_REF_RE.sub("", title).strip()
                if title:
                    cleaned.extend(["", f"{'#' * level} {title}", ""])
                for im in imgs:
                    cleaned.extend([im, ""])
            else:
                cleaned.extend(["", f"{'#' * level} {title}", ""])
            continue

        if is_table:
            cleaned.append(replace_imgs(s))
            continue

        if IMG_REF_RE.search(s):
            imgs = [img_map[int(m.group(1))] for m in IMG_REF_RE.finditer(s)]
            parts = re.split(r"(!\[\]\[image\d+\])", s)
            text_pieces = [p.strip() for p in parts if p.strip() and not IMG_REF_RE.fullmatch(p.strip())]
            if s.lstrip().startswith("![][image"):
                cleaned.append("")
                for im in imgs:
                    cleaned.extend([im, ""])
                if text_pieces:
                    cleaned.append(" ".join(text_pieces))
            else:
                if text_pieces:
                    cleaned.append(" ".join(text_pieces))
                cleaned.append("")
                for im in imgs:
                    cleaned.extend([im, ""])
            continue

        m_dbl = re.match(r"^(\s*)\d+\.\s+(\d+)\.\s+(.*)$", s)
        if m_dbl:
            s = f"{m_dbl.group(1)}{m_dbl.group(2)}. {m_dbl.group(3)}"
        else:
            m_dbl_bold = re.match(r"^(\s*)\d+\.\s+\*\*(\d+)\.\s+(.*)$", s)
            if m_dbl_bold:
                s = f"{m_dbl_bold.group(1)}{m_dbl_bold.group(2)}. **{m_dbl_bold.group(3)}"

        m_nest_num = re.match(r"^(\s*)\*\s+(\d+)\.\s+(.*)$", s)
        if m_nest_num:
            s = f"   {m_nest_num.group(2)}. {m_nest_num.group(3)}"
        elif re.match(r"^\s*[•▪]\s+", s):
            indent = "  " if len(s) - len(s.lstrip()) >= 2 else ""
            s = indent + "- " + re.sub(r"^\s*[•▪]\s+", "", s)
        else:
            s = re.sub(r"^(\s*)\*\s+", lambda m: ("  " if len(m.group(1)) >= 2 else "") + "- ", s)

        if "\t" in s:
            s = s.replace("\t", "  ")

        cleaned.append(s)

    if in_code:
        cleaned.append("```")

    body_clean = postprocess_blocks(cleaned)
    title = args.title or f"{args.course} — Ders Notları"
    today = dt.date.today().isoformat()
    fm = [
        "---",
        "type: lecture",
        f"course: {args.course}",
        f"week: {args.week}",
        f"status: {args.status}",
        f"updated: {today}",
        "---",
        "",
        f"# {title}",
        "",
    ]
    toc = build_toc(body_clean, max_level=args.toc_depth)
    final_lines = fm + toc + body_clean
    out_path.write_text("\n".join(final_lines) + "\n", encoding="utf-8")
    print(f"Imported {out_path} ({len(final_lines)} lines, {len(img_map)} images)")
    return 0


def audit_file(md_path: Path) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) for a single Markdown note."""
    errors: list[str] = []
    warnings: list[str] = []
    lines = md_path.read_text(encoding="utf-8").splitlines()

    if not lines or lines[0] != "---":
        errors.append("Missing YAML frontmatter")
        body_start = 0
    else:
        try:
            fm_end = lines.index("---", 1)
            body_start = fm_end + 1
        except ValueError:
            errors.append("Unclosed YAML frontmatter")
            body_start = 0

    body = lines[body_start:]
    in_code = False
    fences = 0
    headings: list[tuple[int, str]] = []
    h_map: dict[str, list[int]] = defaultdict(list)
    l_map: dict[str, list[int]] = defaultdict(list)
    blocks: list[tuple[int, set[str], str]] = []
    cur_block: list[str] = []
    cur_start = 1

    for idx, l in enumerate(body, body_start + 1):
        if l.strip().startswith("```"):
            in_code = not in_code
            fences += 1
            if cur_block:
                cur_block = []
            continue
        if in_code:
            continue

        if re.match(r"^\s*\\#", l):
            errors.append(f"L{idx}: escaped heading: {l[:60]}")
        if re.match(r"^\s+#{1,6}\s", l):
            errors.append(f"L{idx}: leading-space heading: {l[:60]}")
        if re.search(r"\\`\\`\\`", l):
            errors.append(f"L{idx}: escaped code fence")
        if re.match(r"^#{1,6}\s*$", l):
            errors.append(f"L{idx}: empty heading")
        if r"\~" in l:
            errors.append(f"L{idx}: escaped tilde (\\~)")
        if IMG_REF_RE.search(l) or "data:image/" in l:
            errors.append(f"L{idx}: unextracted base64/reference image")
        if l.strip() == "---":
            b_idx = idx - (body_start + 1)
            if b_idx > 0 and body[b_idx - 1].strip() != "":
                errors.append(f"L{idx}: Setext heading trap before ---")

        for m_img in re.finditer(r"!\[[^\]]*\]\(([^)]+)\)", l):
            rel = m_img.group(1)
            if rel.startswith("http://") or rel.startswith("https://"):
                continue
            target = (md_path.parent / rel).resolve()
            if not target.exists():
                errors.append(f"L{idx}: broken image link {rel}")
            else:
                try:
                    validate_image_bytes(target.read_bytes(), target.suffix, rel)
                except ValueError as exc:
                    errors.append(f"L{idx}: {exc}")

        m_h = re.match(r"^(#{1,6})\s+(.*)$", l)
        if m_h:
            lvl = len(m_h.group(1))
            title = m_h.group(2).strip()
            headings.append((lvl, title))
            if lvl >= 2:
                h_map[title.lower()].append(idx)

        # Duplicate & block overlap tracking (skip TOC)
        if idx > body_start + 35:
            norm = re.sub(r"\s+", " ", l.strip())
            if len(norm) >= 55 and not norm.startswith("![") and not norm.startswith("| :"):
                l_map[norm.lower()].append(idx)
            if l.strip() == "":
                if cur_block:
                    txt = " ".join(cur_block)
                    words = set(re.findall(r"[a-zA-ZçğıöşüÇĞİÖŞÜ0-9]{4,}", txt.lower()))
                    if len(words) >= 12:
                        blocks.append((cur_start, words, txt[:80]))
                    cur_block = []
            else:
                if not cur_block:
                    cur_start = idx
                cur_block.append(l.strip())

    if fences % 2 != 0:
        errors.append(f"Unbalanced code fences ({fences})")

    # Table column consistency
    i = 0
    in_code = False
    while i < len(body):
        if body[i].strip().startswith("```"):
            in_code = not in_code
            i += 1
            continue
        if in_code:
            i += 1
            continue
        if body[i].lstrip().startswith("|"):
            cols = None
            while i < len(body) and body[i].lstrip().startswith("|"):
                row = re.sub(r"\\\|", "", body[i].strip()).strip("|")
                c = len(row.split("|"))
                if cols is None:
                    cols = c
                elif c != cols:
                    errors.append(f"L{body_start + i + 1}: table col mismatch ({c} vs {cols})")
                i += 1
        else:
            i += 1

    # TOC anchor checks
    slugs = {gfm_slug(t) for _, t in headings}
    in_toc = False
    for idx, l in enumerate(body, body_start + 1):
        if re.match(r"^##\s+(?:İçindekiler|Table of Contents)\b", l):
            in_toc = True
            continue
        if in_toc:
            if l.strip() == "---" or re.match(r"^#{1,6}\s+", l):
                break
            m_a = re.search(r"\]\(#([^)]+)\)", l)
            if m_a and m_a.group(1) not in slugs:
                errors.append(f"L{idx}: broken TOC anchor #{m_a.group(1)}")

    for k, lns in h_map.items():
        if len(lns) > 1:
            warnings.append(f"Duplicate heading {k!r} at lines {lns}")
    for _, lns in l_map.items():
        if len(lns) > 1:
            warnings.append(f"Duplicate line at {lns}")
    for a in range(len(blocks)):
        for b in range(a + 1, len(blocks)):
            w1, w2 = blocks[a][1], blocks[b][1]
            union = len(w1 | w2)
            if union and len(w1 & w2) / union >= 0.70:
                warnings.append(
                    f"High-overlap blocks L{blocks[a][0]} vs L{blocks[b][0]}: {blocks[a][2]!r}"
                )

    return errors, warnings


def cmd_audit(args: argparse.Namespace) -> int:
    target = Path(args.target).resolve()
    files = sorted(target.glob("*.md")) if target.is_dir() else [target]
    total_err = 0
    total_warn = 0

    for f in files:
        errs, warns = audit_file(f)
        total_err += len(errs)
        total_warn += len(warns)
        status = "FAIL" if errs else ("WARN" if warns else "PASS")
        print(f"[{status}] {f.name}: {len(errs)} errors, {len(warns)} warnings")
        for e in errs:
            print(f"  ERROR: {e}")
        for w in warns[:10]:
            print(f"  WARN:  {w}")
        if len(warns) > 10:
            print(f"  ... ({len(warns) - 10} more warnings)")

    if total_err > 0 or (args.strict and total_warn > 0):
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Inspect, import, and audit Google Docs Markdown exports for Obsidian."
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ins = sub.add_parser("inspect", help="Survey headings, images, and export artifacts")
    p_ins.add_argument("input", help="Source Markdown file")
    p_ins.set_defaults(func=cmd_inspect)

    p_imp = sub.add_parser("import", help="Clean and extract images into an Obsidian note")
    p_imp.add_argument("input", help="Source Markdown file")
    p_imp.add_argument("--out", required=True, help="Target Obsidian note path")
    p_imp.add_argument("--course", required=True, help="YAML course name")
    p_imp.add_argument("--title", help="Top H1 title (default: '<course> — Ders Notları')")
    p_imp.add_argument("--assets-dir", help="Target directory for extracted images")
    p_imp.add_argument("--start-line", type=int, help="1-based start line in body")
    p_imp.add_argument("--end-line", type=int, help="1-based end line in body")
    p_imp.add_argument("--week", default="1-14", help="YAML week field")
    p_imp.add_argument("--status", default="in-progress", help="YAML status field")
    p_imp.add_argument("--default-lang", default="", help="Default code fence language")
    p_imp.add_argument("--shift-heading", type=int, default=1, help="Shift heading levels down")
    p_imp.add_argument("--toc-depth", type=int, default=2, help="Max heading level in TOC")
    p_imp.set_defaults(func=cmd_import)

    p_aud = sub.add_parser("audit", help="Verify Markdown hygiene, images, tables, and duplicates")
    p_aud.add_argument("target", help="Markdown file or directory to audit")
    p_aud.add_argument("--strict", action="store_true", help="Exit 1 on warnings too")
    p_aud.set_defaults(func=cmd_audit)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return args.func(args)
    except Exception as exc:  # noqa: BLE001
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
