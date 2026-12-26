#!/usr/bin/env python3
"""Generate a compact, zero-token workspace file map at `context/repo-map.md`.

Reduces blind `read_file` guesses and extra `find` turns by indexing key entry
files across `apps/`, `scripts/`, `configs/`, `projects/`, `notes/`, and `.agents/`.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT = WORKSPACE_ROOT / "context" / "repo-map.md"

_SKIP_DIRS = frozenset({".git", "__pycache__", "node_modules", "target", ".venv", ".pytest_cache", ".mypy_cache"})
_PROJECT_MARKERS = (
    "AGENTS.md",
    "Cargo.toml",
    "package.json",
    "pyproject.toml",
    "go.mod",
    "Makefile",
    "terraform.tf",
    "main.tf",
    "docker-compose.yml",
)


def _list_files(directory: Path, *, max_items: int = 12) -> list[str]:
    if not directory.is_dir():
        return []
    names = sorted(
        p.name
        for p in directory.iterdir()
        if p.is_file() and not p.name.startswith(".") and not p.name.endswith(".bak")
    )
    if len(names) > max_items:
        return [*names[:max_items], f"...(+{len(names) - max_items})"]
    return names


def build_repo_map(root: Path = WORKSPACE_ROOT) -> str:
    """Build deterministic markdown map for workspace root."""
    lines: list[str] = [
        "# Workspace Repo Map (Auto-Generated)",
        "",
        "Compact index to avoid blind `read_file` guesses. Regenerate via `python3 scripts/agent/update_repo_map.py`.",
        "",
    ]

    # 1. apps/
    apps_dir = root / "apps"
    if apps_dir.is_dir():
        lines.append("## `apps/`")
        top_files = _list_files(apps_dir, max_items=10)
        if top_files:
            lines.append(f"- root: {', '.join(f'`{n}`' for n in top_files)}")
        panels_dir = apps_dir / "panels"
        if panels_dir.is_dir():
            for panel in sorted(p for p in panels_dir.iterdir() if p.is_dir() and p.name not in _SKIP_DIRS):
                files = _list_files(panel, max_items=12)
                lines.append(f"- `apps/panels/{panel.name}/`: {', '.join(f'`{n}`' for n in files)}")
        lines.append("")

    # 2. scripts/
    scripts_dir = root / "scripts"
    if scripts_dir.is_dir():
        lines.append("## `scripts/`")
        for sub in sorted(p for p in scripts_dir.iterdir() if p.is_dir() and p.name not in _SKIP_DIRS):
            if sub.name in {"rice", "archive", "tests"}:
                count = sum(1 for f in sub.iterdir() if f.is_file())
                lines.append(f"- `scripts/{sub.name}/`: {count} files")
                continue
            files = _list_files(sub, max_items=20)
            if files:
                lines.append(f"- `scripts/{sub.name}/`: {', '.join(f'`{n}`' for n in files)}")
        lines.append("")

    # 3. configs/
    configs_dir = root / "configs"
    if configs_dir.is_dir():
        lines.append("## `configs/`")
        for sub in sorted(p for p in configs_dir.iterdir() if p.is_dir() and p.name not in _SKIP_DIRS):
            entries = sorted(
                (f"{p.name}/" if p.is_dir() else p.name)
                for p in sub.iterdir()
                if not p.name.startswith(".") and p.name not in _SKIP_DIRS
            )
            if len(entries) > 10:
                entries = [*entries[:10], f"...(+{len(entries) - 10})"]
            if entries:
                lines.append(f"- `configs/{sub.name}/`: {', '.join(f'`{n}`' for n in entries)}")
        lines.append("")

    # 4. projects/
    projects_dir = root / "projects"
    if projects_dir.is_dir():
        lines.append("## `projects/`")
        for cat in sorted(p for p in projects_dir.iterdir() if p.is_dir() and p.name not in _SKIP_DIRS):
            projs = sorted(p for p in cat.iterdir() if p.is_dir() and p.name not in _SKIP_DIRS)
            if not projs:
                continue
            parts: list[str] = []
            for proj in projs:
                markers = [m for m in _PROJECT_MARKERS if (proj / m).is_file()]
                suffix = f" ({', '.join(markers[:3])})" if markers else ""
                parts.append(f"`{proj.name}`{suffix}")
            lines.append(f"- `projects/{cat.name}/`: {', '.join(parts)}")
        lines.append("")

    # 5. notes/ & .agents/
    notes_dir = root / "notes"
    if notes_dir.is_dir():
        lines.append("## `notes/` & `.agents/`")
        reports = _list_files(notes_dir / "30-reports", max_items=15)
        if reports:
            lines.append(f"- `notes/30-reports/`: {', '.join(f'`{n}`' for n in reports)}")
        courses_dir = notes_dir / "10-courses"
        if courses_dir.is_dir():
            courses = sorted(p.name for p in courses_dir.iterdir() if p.is_dir() and not p.name.startswith("."))
            if courses:
                lines.append(f"- `notes/10-courses/`: {', '.join(f'`{c}/`' for c in courses)}")
    agents_dir = root / ".agents"
    if agents_dir.is_dir():
        skills = sorted(p.name for p in (agents_dir / "skills").iterdir() if p.is_dir()) if (agents_dir / "skills").is_dir() else []
        ondemand = sorted(p.name for p in (agents_dir / "on-demand").iterdir() if p.is_dir()) if (agents_dir / "on-demand").is_dir() else []
        if skills:
            lines.append(f"- `.agents/skills/`: {', '.join(f'`{s}`' for s in skills)}")
        if ondemand:
            lines.append(f"- `.agents/on-demand/`: {', '.join(f'`{s}`' for s in ondemand)}")
    lines.append("")

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate compact context/repo-map.md.")
    parser.add_argument("--root", type=Path, default=WORKSPACE_ROOT, help="Workspace root path.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Output markdown path.")
    parser.add_argument("--dry-run", action="store_true", help="Print map to stdout without writing.")
    parser.add_argument("--check", action="store_true", help="Exit 1 if output file differs from generated map.")
    args = parser.parse_args(argv)

    rendered = build_repo_map(args.root.resolve())
    if args.dry_run:
        sys.stdout.write(rendered)
        return 0
    if args.check:
        existing = args.output.read_text(encoding="utf-8") if args.output.is_file() else ""
        if existing != rendered:
            sys.stderr.write(f"Out of date: {args.output}\n")
            return 1
        return 0

    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.output.is_file() and args.output.read_text(encoding="utf-8") == rendered:
        return 0
    args.output.write_text(rendered, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
