#!/usr/bin/env python3
"""Source-grounded briefing, exam quiz, and English practice CLI over Obsidian notes.

Uses `gemini-api analyze --stdin` with strict source-only grounding so outputs cite
local files instead of hallucinating outside facts. Refuses private/PII directories
(`notes/30-reports/`, `context/`, `~/Documents/`) unless `--allow-private` is passed.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

WORKSPACE = Path("/home/ardaaras/antigravity")
DEFAULT_ENGLISH_SOURCE = WORKSPACE / "notes/40-english/vocabulary.md"
DEFAULT_MODEL = "gemini-helium"
ALLOWED_EXTENSIONS = {".md", ".txt", ".rst", ".csv", ".json", ".yaml", ".yml", ".py", ".go", ".rs", ".tf"}

PRIVATE_PATH_PARTS = (
    ("notes", "30-reports"),
    ("context",),
)

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
SECRET_RE = re.compile(r"(?i)\b(api[_-]?key|token|secret|password)\s*[:=]\s*['\"]?[A-Za-z0-9_\-./+=]{8,}['\"]?")

SYSTEM_PROMPT = (
    "You are a strict source-grounded study assistant (NotebookLM style). "
    "Use ONLY the provided source excerpts enclosed in <source> tags. "
    "Do NOT invent facts outside the sources. If a detail is missing from the sources, "
    "explicitly state that it is not in the provided notes. "
    "Cite every claim or answer with the source filename in brackets, e.g. [os-notes.md]."
)


def is_private_path(path: Path) -> bool:
    """Return True if path lives under a private/PII directory."""
    resolved = path.expanduser().resolve()
    docs_dir = (Path.home() / "Documents").resolve()
    if resolved == docs_dir or docs_dir in resolved.parents:
        return True
    parts = resolved.parts
    for seq in PRIVATE_PATH_PARTS:
        n = len(seq)
        for i in range(len(parts) - n + 1):
            if parts[i : i + n] == seq:
                return True
    return False


def scrub_text(text: str) -> str:
    """Redact obvious emails and inline secret assignments before sending to an external API."""
    text = EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    text = SECRET_RE.sub(lambda m: f"{m.group(1)}=[REDACTED]", text)
    return text


def collect_sources(raw_paths: list[str], allow_private: bool = False) -> list[Path]:
    """Expand files and directories into a sorted, deduplicated list of readable source files."""
    files: list[Path] = []
    seen: set[Path] = set()
    for raw in raw_paths:
        p = Path(raw).expanduser()
        if not p.exists():
            raise FileNotFoundError(f"Source path not found: {raw}")
        candidates = [p] if p.is_file() else sorted(f for f in p.rglob("*") if f.is_file())
        for item in candidates:
            if item.is_file() and p.is_dir() and item.suffix.lower() not in ALLOWED_EXTENSIONS:
                continue
            resolved = item.resolve()
            if not allow_private and is_private_path(resolved):
                raise PermissionError(
                    f"Refusing private/PII path without --allow-private: {resolved}"
                )
            if resolved not in seen:
                seen.add(resolved)
                files.append(resolved)
    if not files:
        raise ValueError("No readable source files found in the given paths.")
    return files


def build_context_bundle(files: list[Path], max_chars: int = 60000) -> tuple[str, int]:
    """Concatenate scrubbed source files into <source> blocks up to max_chars."""
    chunks: list[str] = []
    total = 0
    included = 0
    for f in files:
        raw = f.read_text(encoding="utf-8", errors="ignore")
        cleaned = scrub_text(raw).strip()
        if not cleaned:
            continue
        header = f'<source file="{f.name}">\n'
        footer = "\n</source>\n"
        remaining = max_chars - total - len(header) - len(footer)
        if remaining <= 200:
            break
        if len(cleaned) > remaining:
            cleaned = cleaned[:remaining].rstrip() + "\n[...truncated]"
        block = f"{header}{cleaned}{footer}"
        chunks.append(block)
        total += len(block)
        included += 1
    return "\n".join(chunks), included


def build_question(mode: str, count: int, topic: str | None) -> str:
    topic_clause = f" Focus specifically on: {topic}." if topic else ""
    if mode == "quiz":
        return (
            f"Generate {count} exam-style active-recall questions strictly from the provided sources.{topic_clause} "
            "Format:\n"
            "1. Numbered questions first (mix conceptual + applied).\n"
            "2. A separate '## Answer Key' section at the end with concise answers and [filename] citations."
        )
    if mode == "english":
        return (
            f"Using ONLY the vocabulary/notes in the provided sources, create a B2->C1 active English practice drill "
            f"with {count} items.{topic_clause} "
            "Include: (a) a short 1-paragraph technical/everyday briefing weaving in the terms naturally, "
            "(b) fill-in-the-blank or rephrase prompts, and (c) an answer key citing [filename]."
        )
    return (
        f"Produce a concise, structured briefing of the provided sources in up to {count} key takeaways.{topic_clause} "
        "Cite [filename] for every takeaway and end with 2 open study questions grounded in the notes."
    )


def run_gemini(bundle: str, question: str, model: str, gemini_bin: str = "gemini-api") -> str:
    cmd = [
        gemini_bin,
        "analyze",
        "--stdin",
        "-m",
        model,
        "--system",
        SYSTEM_PROMPT,
        question,
    ]
    proc = subprocess.run(
        cmd,
        input=bundle,
        text=True,
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        err = proc.stderr.strip() or proc.stdout.strip() or f"exit code {proc.returncode}"
        raise RuntimeError(f"gemini-api failed: {err}")
    return proc.stdout.strip()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Source-grounded NotebookLM-style quiz/summary/English CLI over Obsidian notes."
    )
    parser.add_argument(
        "paths",
        nargs="*",
        help="Markdown/text files or directories (defaults to notes/40-english/vocabulary.md in --mode english).",
    )
    parser.add_argument(
        "--mode",
        choices=("summary", "quiz", "english"),
        default="summary",
        help="Briefing mode (default: summary).",
    )
    parser.add_argument("-n", "--count", type=int, default=5, help="Number of questions/takeaways (default: 5).")
    parser.add_argument("-t", "--topic", default=None, help="Optional topic focus filter.")
    parser.add_argument("-m", "--model", default=DEFAULT_MODEL, help=f"Gemini model (default: {DEFAULT_MODEL}).")
    parser.add_argument("--max-chars", type=int, default=60000, help="Max input characters (default: 60000).")
    parser.add_argument("--out", default=None, help="Optional output Markdown file path.")
    parser.add_argument("--dry-run", action="store_true", help="Print bundle stats and prompt without calling API.")
    parser.add_argument(
        "--allow-private",
        action="store_true",
        help="Allow reading private/PII directories (notes/30-reports/, context/, ~/Documents/).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    paths = list(args.paths)
    if not paths:
        if args.mode == "english" and DEFAULT_ENGLISH_SOURCE.is_file():
            paths = [str(DEFAULT_ENGLISH_SOURCE)]
        else:
            print("error: provide at least one source file or directory", file=sys.stderr)
            return 2

    try:
        files = collect_sources(paths, allow_private=args.allow_private)
    except (FileNotFoundError, PermissionError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    bundle, included = build_context_bundle(files, max_chars=args.max_chars)
    question = build_question(args.mode, args.count, args.topic)

    if args.dry_run:
        print(f"[dry-run] mode={args.mode} model={args.model} files={included}/{len(files)} chars={len(bundle)}")
        print(f"[dry-run] sources: {', '.join(f.name for f in files[:included])}")
        print(f"[dry-run] question: {question}")
        return 0

    gemini_bin = os.environ.get("GEMINI_API_BIN", "gemini-api")
    try:
        output = run_gemini(bundle, question, model=args.model, gemini_bin=gemini_bin)
    except (FileNotFoundError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.out:
        out_path = Path(args.out).expanduser()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(output + "\n", encoding="utf-8")
        print(f"Saved briefing to {out_path}")
    else:
        print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
