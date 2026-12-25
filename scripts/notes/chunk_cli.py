#!/usr/bin/env python3
"""Active English Chunk CLI (`chunk`) backed directly by notes/40-english/english-tracker.md."""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
import re
import subprocess
import sys
from typing import Any, Sequence

WORKSPACE = Path("/home/ardaaras/antigravity")
DEFAULT_TRACKER = WORKSPACE / "notes" / "40-english" / "english-tracker.md"
BUILD_VOCAB_SCRIPT = WORKSPACE / "scripts" / "notes" / "build_vocab.py"

_ROW_RE = re.compile(
    r"^\|\s*(\d{4}-\d{2}-\d{2})\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|$"
)
_PROGRESS_RE = re.compile(r"(\d)/3")

COMMON_TRAPS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bfor\s+\w+ing\b", re.I), "Amaç için 'for + -ing' yerine 'to + V1' kullan (örn. to get a job)."),
    (re.compile(r"\bwant\s+(?!to\b|a\b|an\b|the\b|some\b|this\b|that\b|it\b|you\b|me\b|my\b)[a-z]+", re.I), "'want' + fiil arasına 'to' koy (want to go)."),
    (re.compile(r"\bdespite\s+of\b", re.I), "'despite of' yanlış → 'even though + cümle' veya 'despite + isim'."),
    (re.compile(r"\bin\s+these\s+days\b", re.I), "'in these days' değil → sadece 'these days'."),
    (re.compile(r"\bthe\s+abroad\b", re.I), "'the abroad' değil → sadece 'abroad' (go abroad)."),
    (re.compile(r"\bwith\s+hands?\b", re.I), "Elle = 'by hand' ('with hands' değil)."),
    (re.compile(r"\bmakes?\s+tired\s+me\b", re.I), "Sıra: 'makes me tired' ('me' fiilden hemen sonra)."),
    (re.compile(r"\btired\s+by\b", re.I), "'tired by' değil → 'tired of'."),
)


def parse_chunks(text: str) -> list[dict[str, Any]]:
    chunks: list[dict[str, Any]] = []
    for idx, line in enumerate(text.splitlines()):
        m = _ROW_RE.match(line.strip())
        if not m:
            continue
        raw_chunk = m.group(2).strip()
        clean_chunk = raw_chunk.replace("`", "").strip()
        status = m.group(5).strip()
        pm = _PROGRESS_RE.search(status)
        score = int(pm.group(1)) if pm else (3 if "oturdu" in status.lower() else 0)
        chunks.append(
            {
                "line_idx": idx,
                "date": m.group(1).strip(),
                "chunk": clean_chunk,
                "raw_chunk": raw_chunk,
                "meaning": m.group(3).strip(),
                "example": m.group(4).strip(),
                "status": status,
                "score": score,
                "mastered": score >= 3 or "oturdu" in status.lower(),
            }
        )
    return chunks


def check_sentence_traps(sentence: str) -> list[str]:
    hints: list[str] = []
    for pattern, msg in COMMON_TRAPS:
        if pattern.search(sentence):
            hints.append(msg)
    return hints


def _update_frontmatter_date(text: str, iso_date: str) -> str:
    return re.sub(r"^updated:\s*\d{4}-\d{2}-\d{2}", f"updated: {iso_date}", text, count=1, flags=re.MULTILINE)


def add_chunk(
    tracker_path: Path,
    chunk: str,
    meaning: str,
    example: str,
    *,
    today: date | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    text = tracker_path.read_text(encoding="utf-8")
    existing = parse_chunks(text)
    if any(c["chunk"].lower() == chunk.strip().lower() for c in existing):
        return {"status": "exists", "chunk": chunk.strip()}

    iso = (today or date.today()).isoformat()
    safe_chunk = chunk.strip().replace("|", "/")
    safe_meaning = meaning.strip().replace("|", "/")
    safe_example = example.strip().replace("|", "/")
    new_row = f"| {iso} | `{safe_chunk}` | {safe_meaning} | {safe_example} | 0/3 |"

    lines = text.splitlines()
    if existing:
        insert_at = existing[-1]["line_idx"] + 1
    else:
        insert_at = len(lines)
    lines.insert(insert_at, new_row)
    updated = _update_frontmatter_date("\n".join(lines) + "\n", iso)

    if not dry_run:
        tracker_path.write_text(updated, encoding="utf-8")
    return {"status": "dry-run" if dry_run else "added", "row": new_row}


def bump_chunk(
    tracker_path: Path,
    query: str,
    *,
    today: date | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    text = tracker_path.read_text(encoding="utf-8")
    chunks = parse_chunks(text)
    q = query.strip().lower()
    matches = [c for c in chunks if q in c["chunk"].lower()]
    if not matches:
        raise LookupError(f"Chunk not found matching: {query}")
    target = matches[0]
    new_score = min(3, target["score"] + 1)
    new_status = "✅ oturdu (3/3)" if new_score >= 3 else f"{new_score}/3"

    lines = text.splitlines()
    old_line = lines[target["line_idx"]]
    parts = [p.strip() for p in old_line.strip().strip("|").split("|")]
    parts[4] = new_status
    lines[target["line_idx"]] = "| " + " | ".join(parts) + " |"

    iso = (today or date.today()).isoformat()
    updated = _update_frontmatter_date("\n".join(lines) + "\n", iso)
    if not dry_run:
        tracker_path.write_text(updated, encoding="utf-8")
    return {
        "status": "dry-run" if dry_run else "bumped",
        "chunk": target["chunk"],
        "old_status": target["status"],
        "new_status": new_status,
    }


def _rebuild_vocab_html() -> None:
    if BUILD_VOCAB_SCRIPT.is_file():
        subprocess.run([sys.executable, str(BUILD_VOCAB_SCRIPT)], check=False)


def run_drill(tracker_path: Path, count: int = 3, *, rebuild: bool = True) -> int:
    chunks = [c for c in parse_chunks(tracker_path.read_text(encoding="utf-8")) if not c["mastered"]]
    chunks.sort(key=lambda c: (c["score"], c["date"]))
    picked = chunks[:count]
    if not picked:
        print("Tüm kalıplar mezun (3/3)! Yeni kalıp eklemek için: chunk add \"...\" \"...\" \"...\"")
        return 0

    bumped_any = False
    print(f"=== 2 Dakikalık Aktif Kalıp Pratiği ({len(picked)} kalıp) ===")
    for i, item in enumerate(picked, 1):
        print(f"\n[{i}/{len(picked)}] Anlam: {item['meaning']}  ({item['status']})")
        try:
            ans = input("  İngilizce cümlen (boş = geç): ").strip()
        except EOFError:
            break
        if ans:
            traps = check_sentence_traps(ans)
            for t in traps:
                print(f"  ⚠ İpucu: {t}")
        print(f"  ✓ Hedef kalıp : {item['chunk']}")
        print(f"  ✓ Örnek cümle : {item['example']}")
        if ans:
            try:
                ok = input("  Kendiliğinden doğru kurdun mu? [e/H]: ").strip().lower()
            except EOFError:
                break
            if ok in ("e", "y", "evet", "yes"):
                res = bump_chunk(tracker_path, item["chunk"])
                print(f"  → Güncellendi: {res['old_status']} -> {res['new_status']}")
                bumped_any = True

    if bumped_any and rebuild:
        _rebuild_vocab_html()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="chunk", description="Active English chunk tracker & 2-min drill.")
    parser.add_argument("--tracker", type=Path, default=DEFAULT_TRACKER, help="Path to english-tracker.md")
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="List pending (or all) chunks.")
    p_list.add_argument("--all", action="store_true", help="Include mastered 3/3 chunks.")

    p_add = sub.add_parser("add", help="Add a new chunk from a game/anime/video.")
    p_add.add_argument("chunk", help="English chunk, e.g. 'figure out how to [verb]'.")
    p_add.add_argument("meaning", help="Turkish meaning / short note.")
    p_add.add_argument("example", help="Short example sentence.")
    p_add.add_argument("--dry-run", action="store_true")
    p_add.add_argument("--no-rebuild", action="store_true")

    p_bump = sub.add_parser("bump", help="Advance mastery score (0/3 -> 1/3 -> 2/3 -> 3/3).")
    p_bump.add_argument("query", help="Substring matching the chunk.")
    p_bump.add_argument("--dry-run", action="store_true")
    p_bump.add_argument("--no-rebuild", action="store_true")

    p_drill = sub.add_parser("drill", help="Run a quick 2-minute interactive terminal drill.")
    p_drill.add_argument("-n", "--count", type=int, default=3)
    p_drill.add_argument("--no-rebuild", action="store_true")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    tracker = args.tracker

    if args.command == "list":
        chunks = parse_chunks(tracker.read_text(encoding="utf-8"))
        items = chunks if args.all else [c for c in chunks if not c["mastered"]]
        items.sort(key=lambda c: (c["score"], c["date"]))
        for c in items:
            print(f"[{c['status']:<15}] {c['chunk']} — {c['meaning']}")
        print(f"\nToplam: {len(items)} kalıp")
        return 0

    if args.command == "add":
        res = add_chunk(tracker, args.chunk, args.meaning, args.example, dry_run=args.dry_run)
        if res["status"] == "exists":
            print(f"Zaten mevcut: {res['chunk']}")
            return 0
        print(f"[{res['status']}] {res['row']}")
        if res["status"] == "added" and not args.no_rebuild:
            _rebuild_vocab_html()
        return 0

    if args.command == "bump":
        res = bump_chunk(tracker, args.query, dry_run=args.dry_run)
        print(f"[{res['status']}] {res['chunk']}: {res['old_status']} -> {res['new_status']}")
        if res["status"] == "bumped" and not args.no_rebuild:
            _rebuild_vocab_html()
        return 0

    if args.command == "drill":
        return run_drill(tracker, count=args.count, rebuild=not args.no_rebuild)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
