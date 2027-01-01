#!/usr/bin/env python3
"""
Normalize, deduplicate, and sort English vocabulary entries into
~/antigravity/notes/40-english/vocabulary.md, and generate a fast,
offline single-file Tokyo Night viewer at ~/antigravity/apps/vocab.html.

Usage:
  python3 ~/antigravity/scripts/build_vocab.py                 # Rebuild vocab.html from vocabulary.md
  python3 ~/antigravity/scripts/build_vocab.py --normalize     # Deduplicate & sort vocabulary.md + rebuild HTML
  python3 ~/antigravity/scripts/build_vocab.py --import-inbox  # Merge 00-inbox.md into vocabulary.md + rebuild HTML
"""

import argparse
import json
import re
from collections import OrderedDict
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parent
_CANDIDATE_WS = _SCRIPT_DIR.parents[1] if len(_SCRIPT_DIR.parents) >= 2 else _SCRIPT_DIR
if (_CANDIDATE_WS / "notes" / "40-english" / "vocabulary.md").exists():
    WORKSPACE = _CANDIDATE_WS
    VOCAB_MD = WORKSPACE / "notes" / "40-english" / "vocabulary.md"
    TRACKER_MD = WORKSPACE / "notes" / "40-english" / "english-tracker.md"
    INBOX_MD = WORKSPACE / "notes" / "00-inbox.md"
    VOCAB_HTML = WORKSPACE / "apps" / "vocab.html"
else:
    WORKSPACE = _SCRIPT_DIR
    VOCAB_MD = _SCRIPT_DIR / "vocabulary.md"
    TRACKER_MD = _SCRIPT_DIR / "english-tracker.md"
    INBOX_MD = _SCRIPT_DIR / "inbox.md"
    VOCAB_HTML = _SCRIPT_DIR / "_site" / "index.html"

_CHUNK_ROW_RE = re.compile(
    r"^\|\s*(\d{4}-\d{2}-\d{2})\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|$"
)


def parse_chunks_from_tracker(text: str) -> list[dict]:
    out = []
    for line in text.splitlines():
        m = _CHUNK_ROW_RE.match(line.strip())
        if not m:
            continue
        chunk = m.group(2).strip().strip("`")
        status = m.group(5).strip()
        mastered = ("oturdu" in status.lower()) or ("3/3" in status)
        out.append({
            "d": m.group(1).strip(),
            "c": chunk,
            "m": strip_md_inline(m.group(3).strip()),
            "ex": strip_md_inline(m.group(4).strip()),
            "s": status,
            "ok": mastered,
        })
    return out


def clean_line(s: str) -> str:
    return s.replace("\u00a0", " ").replace("\u200b", "").strip()


def format_kv_bullet(item: str, italicize_example: bool = False) -> str:
    """Ensure '- **Key:** value' formatting cleanly."""
    item = item.strip()
    # Already bolded key?
    if item.startswith("**"):
        return f"- {item}"
    m = re.match(r"^([^:]{1,60}):\s*(.+)$", item)
    if m:
        key, val = m.group(1).strip(), m.group(2).strip()
        if italicize_example and "(*" not in val:
            # Italicize inline parenthetical example like (foo bar — baz)
            val = re.sub(
                r"\(([A-Za-z][^()—–-]{1,60}?)\s+[—–-]\s+([^()]+)\)",
                r"(*\1* — \2)",
                val,
            )
        return f"- **{key}:** {val}"
    return f"- {item}"


def parse_block(word: str, block: list[str]) -> dict:
    okunus = ""
    tur = ""
    anlamlar = []
    kaliplar = []
    ornekler = []

    section = "meta"
    for l in block:
        if re.match(r"^[-─━*]+$", l) or l.startswith("# "):
            continue
        if re.match(r"^(?:###\s+)?Anlamlar$", l):
            section = "anlamlar"
            continue
        if re.match(r"^(?:###\s+)?Kalıplar$", l):
            section = "kaliplar"
            continue
        if re.match(r"^(?:###\s+)?Örnek(?:ler)?$", l):
            section = "ornek"
            continue

        if section == "meta":
            m_ok = re.match(r"^[•\-*]\s*(?:\*\*)?Okunuş:(?:\*\*)?\s*(.+)$", l)
            m_tur = re.match(r"^[•\-*]\s*(?:\*\*)?Tür:(?:\*\*)?\s*(.+)$", l)
            if m_ok:
                okunus = m_ok.group(1).strip()
            elif m_tur:
                tur = m_tur.group(1).strip()
        elif section == "anlamlar":
            item = re.sub(r"^[•\-*]\s*", "", l).strip()
            if item:
                anlamlar.append(item)
        elif section == "kaliplar":
            item = re.sub(r"^[•\-*]\s*", "", l).strip()
            if item:
                kaliplar.append(item)
        elif section == "ornek":
            item = re.sub(r"^[>│]\s*", "", l).strip()
            if item:
                ornekler.append(item)

    return {
        "word": word.strip(),
        "okunus": okunus,
        "tur": tur,
        "anlamlar": anlamlar,
        "kaliplar": kaliplar,
        "ornekler": ornekler,
    }


def parse_markdown(text: str) -> list[dict]:
    lines = [clean_line(l) for l in text.splitlines()]
    if lines and lines[-1].endswith("**") and not lines[-1].startswith("**"):
        lines[-1] = lines[-1][:-2].rstrip()

    non_empty = [(i, l) for i, l in enumerate(lines) if l]
    starts = []
    for idx_in_ne, (line_no, l) in enumerate(non_empty):
        if l.startswith("## "):
            starts.append((line_no, l[3:].strip()))
        elif (
            not l.startswith("#")
            and not l.startswith("-")
            and not l.startswith("•")
            and not l.startswith("│")
            and not l.startswith(">")
            and not re.match(r"^[-─━*]+$", l)
            and l not in ("Anlamlar", "Kalıplar", "Örnek", "<!-- Yakalama -->")
        ):
            if idx_in_ne + 1 < len(non_empty):
                nxt = non_empty[idx_in_ne + 1][1]
                if re.match(r"^[•\-*]\s*(?:\*\*)?(?:Okunuş|Tür):(?:\*\*)?", nxt):
                    starts.append((line_no, l.strip()))

    entries = []
    for k, (start_line, word) in enumerate(starts):
        end_line = starts[k + 1][0] if k + 1 < len(starts) else len(lines)
        block = [l for l in lines[start_line + 1 : end_line] if l]
        while block and (re.match(r"^[-─━*]+$", block[-1]) or block[-1].startswith("# ")):
            block.pop()
        parsed = parse_block(word, block)
        if parsed["okunus"] or parsed["tur"] or parsed["anlamlar"] or parsed["kaliplar"] or parsed["ornekler"]:
            entries.append(parsed)
    return entries


def richness_score(e: dict) -> tuple:
    return (
        1 if e["okunus"] else 0,
        1 if e["kaliplar"] else 0,
        1 if e["ornekler"] else 0,
        len(e["anlamlar"]),
        len(e["kaliplar"]),
        len(e["ornekler"]),
        sum(len(x) for x in e["anlamlar"]),
    )


def dedupe_and_merge(entries: list[dict]) -> tuple[list[dict], int]:
    grouped: dict[str, list[dict]] = {}
    for e in entries:
        key = e["word"].strip().lower()
        grouped.setdefault(key, []).append(e)

    merged = []
    dups_removed = 0
    for key, group in grouped.items():
        if len(group) > 1:
            dups_removed += len(group) - 1
        # Sort candidates by richness descending
        group_sorted = sorted(group, key=richness_score, reverse=True)
        best = dict(group_sorted[0])
        # Normalize headword to lowercase unless it starts with "What " or is an acronym
        w = best["word"].strip()
        if not (w.isupper() and len(w) <= 5):
            w = w[0].lower() + w[1:] if w else w
        best["word"] = w

        # Fill missing fields from secondary duplicates
        for other in group_sorted[1:]:
            if not best["okunus"] and other["okunus"]:
                best["okunus"] = other["okunus"]
            if not best["tur"] and other["tur"]:
                best["tur"] = other["tur"]
            if not best["kaliplar"] and other["kaliplar"]:
                best["kaliplar"] = other["kaliplar"]
            if not best["ornekler"] and other["ornekler"]:
                best["ornekler"] = other["ornekler"]
            # If secondary has extra distinct meanings (different POS), append them
            existing_lower = {re.sub(r"\W+", "", x.lower())[:25] for x in best["anlamlar"]}
            for a in other["anlamlar"]:
                sig = re.sub(r"\W+", "", a.lower())[:25]
                if sig and sig not in existing_lower and len(best["anlamlar"]) < 6:
                    best["anlamlar"].append(a)
                    existing_lower.add(sig)

        merged.append(best)

    merged.sort(key=lambda e: e["word"].lower())
    return merged, dups_removed


def render_markdown(entries: list[dict]) -> str:
    out = [
        "# İngilizce Kelime Sözlüğü",
        "",
        f"> Toplam **{len(entries)}** benzersiz kelime · Alfabetik sıralı · Hızlı arama için `apps/vocab.html`",
        "",
    ]
    for e in entries:
        out.append(f"## {e['word']}")
        if e["okunus"]:
            out.append(f"- **Okunuş:** {e['okunus']}")
        else:
            out.append("- **Okunuş:** —")
        out.append(f"- **Tür:** {e['tur'] or '—'}")
        out.append("")
        out.append("### Anlamlar")
        for a in e["anlamlar"]:
            out.append(format_kv_bullet(a, italicize_example=True))
        if e["kaliplar"]:
            out.append("")
            out.append("### Kalıplar")
            for k in e["kaliplar"]:
                out.append(format_kv_bullet(k))
        if e["ornekler"]:
            out.append("")
            out.append("### Örnek")
            for o in e["ornekler"]:
                out.append(f"> {o}")
        out.append("")
        out.append("---")
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def strip_md_inline(s: str) -> str:
    s = re.sub(r"\*\*(.+?)\*\*", r"\1", s)
    s = re.sub(r"\*(.+?)\*", r"\1", s)
    return s


def build_html(entries: list[dict], chunks: list[dict] | None = None) -> str:
    # Compact payload: [word, ipa, pos, meanings[], phrases[], examples[]]
    payload = []
    for e in entries:
        payload.append([
            e["word"],
            "" if e["okunus"] == "—" else e["okunus"],
            "" if e["tur"] == "—" else e["tur"],
            [strip_md_inline(a) for a in e["anlamlar"]],
            [strip_md_inline(k) for k in e["kaliplar"]],
            e["ornekler"],
        ])
    data_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    data_json = data_json.replace("</", "<\\/")
    chunks_list = chunks or []
    chunks_json = json.dumps(chunks_list, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    chunks_btn_html = (
        '<button class="btn-secondary" id="chunksBtn" type="button" title="Aktif İngilizce Kalıplar (english-tracker.md)">'
        '<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20"/></svg>'
        '<span>Kalıplar</span></button>'
        if chunks_list
        else ""
    )

    template = (_SCRIPT_DIR / "templates" / "vocab.html").read_text(encoding="utf-8")
    return (
        template
        .replace("__ENTRY_COUNT__", str(len(entries)))
        .replace("__CHUNKS_BTN_HTML__", chunks_btn_html)
        .replace("__DATA_JSON__", data_json)
        .replace("__CHUNKS_JSON__", chunks_json)
    )


def main():
    parser = argparse.ArgumentParser(description="Normalize vocabulary.md and build offline vocab HTML")
    parser.add_argument("--import-inbox", action="store_true", help="Import & merge notes/00-inbox.md into vocabulary.md")
    parser.add_argument("--normalize", action="store_true", help="Deduplicate & alphabetically sort vocabulary.md")
    parser.add_argument("--input", type=Path, default=None, help="Override input vocabulary.md path")
    parser.add_argument("--output", type=Path, default=None, help="Override output HTML path")
    args = parser.parse_args()

    vocab_md = args.input or VOCAB_MD
    vocab_html = args.output or VOCAB_HTML

    entries = []
    if vocab_md.exists():
        entries.extend(parse_markdown(vocab_md.read_text(encoding="utf-8")))

    inbox_count = 0
    if args.import_inbox and INBOX_MD.exists():
        inbox_entries = parse_markdown(INBOX_MD.read_text(encoding="utf-8"))
        inbox_count = len(inbox_entries)
        entries.extend(inbox_entries)

    if args.import_inbox or args.normalize or not vocab_md.exists():
        merged, dups_removed = dedupe_and_merge(entries)
        vocab_md.parent.mkdir(parents=True, exist_ok=True)
        vocab_md.write_text(render_markdown(merged), encoding="utf-8")
        print(f"Wrote {vocab_md}: {len(merged)} unique words (imported {inbox_count} from inbox, removed {dups_removed} duplicates)")
        entries = merged
    else:
        print(f"Loaded {vocab_md}: {len(entries)} words")

    chunks = []
    if TRACKER_MD.exists():
        chunks = parse_chunks_from_tracker(TRACKER_MD.read_text(encoding="utf-8"))

    vocab_html.parent.mkdir(parents=True, exist_ok=True)
    vocab_html.write_text(build_html(entries, chunks=chunks), encoding="utf-8")
    size_kb = vocab_html.stat().st_size / 1024
    print(f"Wrote {vocab_html}: {len(entries)} words, {len(chunks)} active chunks ({size_kb:.1f} KB)")


if __name__ == "__main__":
    main()
