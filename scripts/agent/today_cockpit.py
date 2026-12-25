#!/usr/bin/env python3
"""Zero-token daily cockpit CLI (`today`) backed directly by Markdown SSOT files."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import date
import json
from pathlib import Path
import re
import sys
from typing import Any, Sequence

WORKSPACE = Path("/home/ardaaras/antigravity")

_TGT_DEADLINE_RE = re.compile(r"`(TGT-\d+)`\s+([^(\n,`]+?)\s*\(`?(\d{4}-\d{2}-\d{2})`?[^)]*\)")
_BOLD_DEADLINE_RE = re.compile(r"\*\*([^*\n]+?)\s*\((?:Son gün:\s*)?`?(\d{4}-\d{2}-\d{2})`?[^)]*\):?\*\*")
_CHECKBOX_OPEN_RE = re.compile(r"^\s*-\s+\[\s\]\s+(.+)$", re.MULTILINE)
_CHUNK_ROW_RE = re.compile(
    r"^\|\s*(\d{4}-\d{2}-\d{2})\s*\|\s*`?([^|`]+?)`?\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|$"
)
_ISKUR_COUNT_RE = re.compile(r"(\|\s*\*\*Çalışılan\*\*\s*\|\s*)(\d+)(\s+gün\s*\|)")
_ISKUR_ENTRY_RE = re.compile(r"^-\s+\*\*(\d{4}-\d{2}-\d{2})\*\*\s+—\s+\*\*Çalışılan\*\*", re.MULTILINE)


@dataclass(frozen=True)
class CockpitPaths:
    inbox: Path
    plan: Path
    attendance: Path
    english: Path
    games: Path

    @classmethod
    def from_workspace(cls, root: Path = WORKSPACE) -> "CockpitPaths":
        return cls(
            inbox=root / "notes" / "00-inbox.md",
            plan=root / "notes" / "30-reports" / "basvuru-one-gecirme-plani.md",
            attendance=root / "notes" / "30-reports" / "attendance.md",
            english=root / "notes" / "40-english" / "english-tracker.md",
            games=root / "notes" / "50-personal" / "steam-oyun-rehberi.md",
        )


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def parse_deadlines(paths: CockpitPaths, today: date, horizon_days: int = 35) -> list[dict[str, Any]]:
    found: dict[tuple[str, str], dict[str, Any]] = {}

    def _add(label: str, iso: str, dedup_id: str | None = None) -> None:
        clean = re.sub(r"`([^`]+)`", r"\1", label).strip(" :-")
        try:
            due = date.fromisoformat(iso)
        except ValueError:
            return
        days_left = (due - today).days
        if 0 <= days_left <= horizon_days:
            key = (dedup_id.lower() if dedup_id else clean.lower(), iso)
            prev = found.get(key)
            if prev is None or len(clean) > len(prev["label"]):
                found[key] = {"label": clean, "date": iso, "days_left": days_left}

    for text in (_read_text(paths.inbox), _read_text(paths.plan)):
        for match in _BOLD_DEADLINE_RE.finditer(text):
            _add(match.group(1), match.group(2))
        for match in _TGT_DEADLINE_RE.finditer(text):
            _add(f"{match.group(1)} {match.group(2).strip()}", match.group(3), dedup_id=match.group(1))

    return sorted(found.values(), key=lambda x: (x["days_left"], x["label"]))


def parse_open_inbox_count(paths: CockpitPaths) -> int:
    return len(_CHECKBOX_OPEN_RE.findall(_read_text(paths.inbox)))


def parse_pending_chunks(paths: CockpitPaths, limit: int = 2) -> list[dict[str, str]]:
    pending: list[dict[str, str]] = []
    for line in _read_text(paths.english).splitlines():
        m = _CHUNK_ROW_RE.match(line.strip())
        if not m:
            continue
        status = m.group(5).strip()
        if "oturdu" in status.lower() or "3/3" in status:
            continue
        pending.append(
            {
                "date": m.group(1).strip(),
                "chunk": m.group(2).strip(),
                "meaning": m.group(3).strip(),
                "example": m.group(4).strip(),
                "status": status,
            }
        )
    # Prioritize lowest mastery (0/3, then 1/3, then 2/3)
    pending.sort(key=lambda c: (c["status"], c["date"]))
    return pending[:limit]


def parse_iskur_status(paths: CockpitPaths, today: date) -> dict[str, Any]:
    text = _read_text(paths.attendance)
    m = _ISKUR_COUNT_RE.search(text)
    worked = int(m.group(2)) if m else 0
    dates = _ISKUR_ENTRY_RE.findall(text)
    today_iso = today.isoformat()
    return {
        "worked_days": worked,
        "logged_today": today_iso in dates,
        "last_date": dates[0] if dates else None,
    }


def parse_active_games(paths: CockpitPaths) -> dict[str, str]:
    text = _read_text(paths.games)
    out: dict[str, str] = {}
    for line in text.splitlines():
        if line.startswith("- **Bitmeye yakın"):
            out["near_finish"] = line.split(":**", 1)[-1].strip()
        elif line.startswith("- **Aktif çekirdek"):
            out["active_core"] = line.split(":**", 1)[-1].strip()
    return out


def log_iskur_day(
    paths: CockpitPaths,
    target_date: date,
    *,
    dry_run: bool = False,
) -> dict[str, Any]:
    text = _read_text(paths.attendance)
    if not text:
        raise FileNotFoundError(f"attendance.md not found: {paths.attendance}")

    iso = target_date.isoformat()
    existing = _ISKUR_ENTRY_RE.findall(text)
    if iso in existing:
        m = _ISKUR_COUNT_RE.search(text)
        return {"status": "already_logged", "date": iso, "worked_days": int(m.group(2)) if m else len(existing)}

    m = _ISKUR_COUNT_RE.search(text)
    if not m:
        raise ValueError("Could not find '**Çalışılan**' row in attendance.md")

    new_count = int(m.group(2)) + 1
    updated = _ISKUR_COUNT_RE.sub(rf"\g<1>{new_count}\g<3>", text, count=1)
    updated = re.sub(r"^updated:\s*\d{4}-\d{2}-\d{2}", f"updated: {iso}", updated, count=1, flags=re.MULTILINE)
    updated = re.sub(r"^Son güncelleme:\s*\d{4}-\d{2}-\d{2}", f"Son güncelleme: {iso}", updated, count=1, flags=re.MULTILINE)

    marker = "### 📝 İŞKUR Geçmişi"
    idx = updated.find(marker)
    if idx == -1:
        raise ValueError("Could not find '### 📝 İŞKUR Geçmişi' section in attendance.md")

    line_end = updated.find("\n", idx)
    insert_pos = line_end + 1
    # Preserve blank line after heading
    if insert_pos < len(updated) and updated[insert_pos : insert_pos + 1] == "\n":
        insert_pos += 1
    new_entry = f"- **{iso}** — **Çalışılan** — `1 gün`\n"
    updated = updated[:insert_pos] + new_entry + updated[insert_pos:]

    if not dry_run:
        paths.attendance.write_text(updated, encoding="utf-8")

    return {
        "status": "dry-run" if dry_run else "logged",
        "date": iso,
        "worked_days": new_count,
    }


def build_report(paths: CockpitPaths, today: date | None = None) -> dict[str, Any]:
    day = today or date.today()
    return {
        "date": day.isoformat(),
        "deadlines": parse_deadlines(paths, day),
        "open_inbox": parse_open_inbox_count(paths),
        "chunks": parse_pending_chunks(paths, limit=2),
        "iskur": parse_iskur_status(paths, day),
        "games": parse_active_games(paths),
    }


def format_report(report: dict[str, Any], *, color: bool = True) -> str:
    c_cyan = "\033[1;36m" if color else ""
    c_red = "\033[1;31m" if color else ""
    c_yel = "\033[1;33m" if color else ""
    c_grn = "\033[1;32m" if color else ""
    c_dim = "\033[2m" if color else ""
    c_rst = "\033[0m" if color else ""

    lines: list[str] = []
    lines.append(f"{c_cyan}━━━ TODAY · {report['date']} ━━━{c_rst}")

    # Deadlines & Inbox
    dls = report["deadlines"]
    lines.append(f"{c_red}▸ Deadlines{c_rst} {c_dim}(Inbox: {report['open_inbox']} açık){c_rst}")
    if dls:
        for d in dls[:6]:
            tag = f"{c_red}{d['days_left']}g{c_rst}" if d["days_left"] <= 14 else f"{c_yel}{d['days_left']}g{c_rst}"
            lines.append(f"  • [{tag}] {d['label']} ({d['date']})")
    else:
        lines.append("  • Yaklaşan kritik deadline yok")

    # English Chunks
    lines.append(f"{c_yel}▸ Günün İngilizce Kalıpları{c_rst} {c_dim}(chunk drill / chunk list){c_rst}")
    for ch in report["chunks"]:
        lines.append(f"  • `{ch['chunk']}` [{ch['status']}] — {ch['meaning']}")

    # İŞKUR
    isk = report["iskur"]
    today_tag = f"{c_grn}bugün işlendi ✓{c_rst}" if isk["logged_today"] else f"{c_yel}bugün işlenmedi (today iskur){c_rst}"
    lines.append(f"{c_grn}▸ İŞKUR:{c_rst} {isk['worked_days']} gün · {today_tag}")

    # Games
    games = report["games"]
    if games.get("near_finish"):
        lines.append(f"{c_cyan}▸ Oyun (Bitmeye Yakın):{c_rst} {games['near_finish']}")
    if games.get("active_core"):
        lines.append(f"{c_cyan}▸ Oyun (Aktif):{c_rst} {games['active_core']}")

    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="today", description="Zero-token daily cockpit from Markdown SSOT.")
    parser.add_argument("command", nargs="?", default="show", choices=["show", "iskur"])
    parser.add_argument("--date", help="Override YYYY-MM-DD date.")
    parser.add_argument("--dry-run", action="store_true", help="Preview without editing files.")
    parser.add_argument("--json", action="store_true", dest="as_json", help="JSON output.")
    parser.add_argument("--no-color", action="store_true", help="Disable ANSI colors.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    paths = CockpitPaths.from_workspace()
    target_day = date.fromisoformat(args.date) if args.date else date.today()

    if args.command == "iskur":
        res = log_iskur_day(paths, target_day, dry_run=args.dry_run)
        if res["status"] == "already_logged":
            print(f"İŞKUR {res['date']} zaten kayıtlı (Toplam: {res['worked_days']} gün).")
        elif res["status"] == "dry-run":
            print(f"[dry-run] İŞKUR {res['date']} eklenecek -> Toplam: {res['worked_days']} gün.")
        else:
            print(f"İŞKUR {res['date']} işlendi ✓ (Toplam: {res['worked_days']} gün).")
        return 0

    report = build_report(paths, today=target_day)
    if args.as_json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        use_color = (not args.no_color) and sys.stdout.isatty()
        print(format_report(report, color=use_color))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
