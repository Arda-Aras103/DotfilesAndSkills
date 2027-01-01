#!/usr/bin/env python3
"""Fill missing IPA pronunciations ('- **Okunuş:** —') in notes/40-english/vocabulary.md.

Uses FreeDictionaryAPI (primary) with Wiktionary fallback, caches responses in
$XDG_CACHE_HOME/antigravity/vocab-ipa-cache.json, and updates vocabulary.md in place.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[2]
VOCAB_MD = WORKSPACE / "notes" / "40-english" / "vocabulary.md"
CACHE_PATH = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "antigravity" / "vocab-ipa-cache.json"
USER_AGENT = "antigravity-vocab-ipa/1.0"


def load_cache() -> dict[str, str]:
    if CACHE_PATH.exists():
        try:
            return json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_cache(cache: dict[str, str]) -> None:
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")


def fetch_freedict_ipa(word: str) -> str:
    url = f"https://api.dictionaryapi.dev/api/v2/entries/en/{urllib.parse.quote(word)}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return ""
    if not isinstance(data, list):
        return ""
    for entry in data:
        if entry.get("phonetic"):
            return str(entry["phonetic"]).strip()
        for ph in entry.get("phonetics", []):
            txt = str(ph.get("text", "")).strip()
            if txt:
                return txt
    return ""


def fetch_wiktionary_ipa(word: str) -> str:
    url = f"https://en.wiktionary.org/api/rest_v1/page/html/{urllib.parse.quote(word)}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
    except Exception:
        return ""
    m = re.search(r'class="IPA"[^>]*>(/[^<]{1,60}/)<', html)
    return m.group(1).strip() if m else ""


def lookup_ipa(word: str) -> str:
    clean = word.strip().lower()
    # Try full word first, then base word if parenthetical/slash present
    candidates = [clean]
    base = re.split(r"\s*[/(]", clean)[0].strip()
    if base and base != clean:
        candidates.append(base)
    if " " not in base and base.endswith("s") and len(base) > 4:
        candidates.append(base[:-1])

    for cand in candidates:
        ipa = fetch_freedict_ipa(cand)
        if ipa:
            return ipa
        ipa = fetch_wiktionary_ipa(cand)
        if ipa:
            return ipa
    return ""


def enrich_markdown(text: str, cache: dict[str, str], dry_run: bool = False) -> tuple[str, int, int]:
    pattern = re.compile(r"(?m)^(## ([^\n]+)\n- \*\*Okunuş:\*\* )—$")
    matches = list(pattern.finditer(text))
    words_needed = [m.group(2).strip() for m in matches if m.group(2).strip().lower() not in cache]

    if words_needed:
        with ThreadPoolExecutor(max_workers=6) as pool:
            futs = {pool.submit(lookup_ipa, w): w for w in words_needed}
            for fut in as_completed(futs):
                w = futs[fut]
                try:
                    cache[w.lower()] = fut.result()
                except Exception:
                    cache[w.lower()] = ""

    filled = 0
    still_missing = 0

    def repl(m: re.Match[str]) -> str:
        nonlocal filled, still_missing
        word = m.group(2).strip()
        ipa = cache.get(word.lower(), "")
        if ipa:
            filled += 1
            return f"{m.group(1)}{ipa}"
        still_missing += 1
        return m.group(0)

    updated = pattern.sub(repl, text)
    return updated, filled, still_missing


def main() -> int:
    ap = argparse.ArgumentParser(description="Fill missing IPA entries in vocabulary.md")
    ap.add_argument("--input", type=Path, default=VOCAB_MD)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    text = args.input.read_text(encoding="utf-8")
    cache = load_cache()
    t0 = time.monotonic()
    updated, filled, still_missing = enrich_markdown(text, cache, dry_run=args.dry_run)
    save_cache(cache)

    if not args.dry_run and filled > 0:
        args.input.write_text(updated, encoding="utf-8")

    elapsed = time.monotonic() - t0
    print(f"Filled {filled} IPA entries in {elapsed:.1f}s ({still_missing} still missing; dry_run={args.dry_run})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
