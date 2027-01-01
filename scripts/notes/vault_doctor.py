#!/usr/bin/env python3
"""Zero-token workspace & Obsidian vault hygiene checker."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from urllib.parse import unquote

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from gdocs_md_to_obsidian import audit_file

_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
_MD_URL_TITLE_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
_BARE_URL_RE = re.compile(r"https?://[^\s)>\"]+")


def _norm_url(url: str) -> str:
    return url.strip().rstrip("/").lower()


def _norm_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()


_APP_LINE_RE = re.compile(r"^(?:[-*]\s+\*\*\[APP-|\|\s*\*\*APP-|###\s+\[APP-)")
_GENERIC_LINK_TITLES = frozenset({
    "youthall",
    "coderspace",
    "resmi sayfa",
    "program",
    "portal",
    "github",
    "linkedin",
    "apply",
    "ilan",
    "link",
    "basvuru",
    "basvuru sayfasi",
})


def extract_applied_keys(apps_path: Path) -> tuple[set[str], set[str]]:
    """Extract normalized URLs and primary titles of handled APP-* entries from applications.md."""
    urls: set[str] = set()
    titles: set[str] = set()
    if not apps_path.is_file():
        return urls, titles
    for raw_line in apps_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw_line.strip()
        if not _APP_LINE_RE.match(line):
            continue
        segment = line
        if line.startswith("|"):
            cols = [c.strip() for c in line.strip("|").split("|")]
            segment = cols[2] if len(cols) > 2 else line
        for idx, m in enumerate(_MD_URL_TITLE_RE.finditer(segment)):
            if idx == 0:
                nt = _norm_title(m.group(1))
                if len(nt) >= 6 and nt not in _GENERIC_LINK_TITLES:
                    titles.add(nt)
            urls.add(_norm_url(m.group(2)))
        for m in _BARE_URL_RE.finditer(segment):
            urls.add(_norm_url(m.group(0)))
    return urls, titles


def line_matches_applied(line: str, applied_urls: set[str], applied_titles: set[str]) -> bool:
    """Return True if a career.md bullet references an already-applied URL or primary title."""
    for idx, m in enumerate(_MD_URL_TITLE_RE.finditer(line)):
        if _norm_url(m.group(2)) in applied_urls:
            return True
        if idx == 0:
            nt = _norm_title(m.group(1))
            if len(nt) >= 6 and nt not in _GENERIC_LINK_TITLES and nt in applied_titles:
                return True
    for m in _BARE_URL_RE.finditer(line):
        if _norm_url(m.group(0)) in applied_urls:
            return True
    return False

_INBOX_UNCHECKED_RE = re.compile(r"^\s*[-*]\s+\[\s\]\s*")

_FRONTMATTER_RE = re.compile(r"^---\n(.*?)\n---(?:\n|$)", re.DOTALL)
_REL_LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
_CAREER_STOP_SECTIONS = ("## Uymaz", "## Kapalı", "## Bakılmadı", "## Arşiv")
_CAREER_SKIP_SUBSECTIONS = ("### Sonraki pencere",)
_EXCLUDED_NOTES_PARTS = frozenset({".obsidian", ".trash", ".git", "assets"})


@dataclass
class VaultFinding:
    """Single deterministic hygiene finding."""

    category: str
    severity: str
    path: str
    message: str


def _parse_frontmatter(text: str) -> dict[str, str] | None:
    """Extract top-level key: value pairs from YAML frontmatter if present."""
    match = _FRONTMATTER_RE.match(text)
    if not match:
        return None
    fields: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if ":" in line and not line.startswith((" ", "\t", "-")):
            key, val = line.split(":", 1)
            fields[key.strip()] = val.strip().strip("\"'")
    return fields


def _strip_inline_code(line: str) -> str:
    """Remove inline backtick spans so code examples aren't treated as Markdown links."""
    return re.sub(r"`[^`]*`", "", line)


def _check_career_and_applications(
    root: Path,
    today: dt.date,
) -> list[VaultFinding]:
    """Detect career.md duplicates with APP-* entries and past-due TGT-* deadlines."""
    findings: list[VaultFinding] = []
    reports_dir = root / "notes" / "30-reports"
    reports_rel = "notes/30-reports"
    if not reports_dir.is_dir():
        reports_dir = root / "reports"
        reports_rel = "reports"
    apps_path = reports_dir / "applications.md"
    career_path = reports_dir / "career.md"
    applied_urls, applied_titles = extract_applied_keys(apps_path)

    if career_path.is_file() and (applied_urls or applied_titles):
        skip_subsection = False
        for idx, raw_line in enumerate(career_path.read_text(encoding="utf-8").splitlines(), start=1):
            line = raw_line.strip()
            if any(line.startswith(sec) for sec in _CAREER_STOP_SECTIONS):
                break
            if line.startswith(("## ", "### ")):
                skip_subsection = any(line.startswith(sec) for sec in _CAREER_SKIP_SUBSECTIONS)
                continue
            if skip_subsection or not line.startswith("- "):
                continue
            if line_matches_applied(line, applied_urls, applied_titles):
                label_m = re.search(r"\[([^\]]+)\]", line)
                label = label_m.group(1) if label_m else line[:60]
                findings.append(
                    VaultFinding(
                        category="career_duplicate",
                        severity="WARN",
                        path=f"{reports_rel}/career.md:{idx}",
                        message=f"Active career entry already handled in applications.md: {label}",
                    )
                )

    if apps_path.is_file():
        in_table = False
        for idx, raw_line in enumerate(apps_path.read_text(encoding="utf-8").splitlines(), start=1):
            line = raw_line.strip()
            if line.startswith("## "):
                in_table = "Başvuru ve Hedef Tablosu" in line
                continue
            if not in_table or not line.startswith("| **TGT-"):
                continue
            cols = [c.strip() for c in line.strip("|").split("|")]
            if len(cols) < 7 or "🎯 Hedef" not in cols[4]:
                continue
            dates: list[dt.date] = []
            for m in _DATE_RE.finditer(cols[6]):
                try:
                    dates.append(dt.date.fromisoformat(m.group(1)))
                except ValueError:
                    continue
            if dates and max(dates) < today:
                tgt_id = re.sub(r"[*`]", "", cols[0]).strip()
                findings.append(
                    VaultFinding(
                        category="past_due_target",
                        severity="WARN",
                        path=f"{reports_rel}/applications.md:{idx}",
                        message=f"Target {tgt_id} deadline passed ({max(dates).isoformat()} < {today.isoformat()})",
                    )
                )
    return findings


def _check_notes_vault(root: Path) -> tuple[list[VaultFinding], int]:
    """Inspect notes/ for broken relative links, empty files, frontmatter, and inbox size."""
    findings: list[VaultFinding] = []
    notes_dir = root / "notes"
    if not notes_dir.is_dir():
        return findings, 0

    inbox_count = 0
    inbox_path = notes_dir / "00-inbox.md"
    if inbox_path.is_file():
        for raw_line in inbox_path.read_text(encoding="utf-8").splitlines():
            if _INBOX_UNCHECKED_RE.match(raw_line):
                inbox_count += 1
        if inbox_count >= 10:
            findings.append(
                VaultFinding(
                    category="inbox_backlog",
                    severity="WARN",
                    path="notes/00-inbox.md",
                    message=f"{inbox_count} unchecked items waiting in 00-inbox.md (>=10)",
                )
            )

    for md_path in sorted(notes_dir.rglob("*.md")):
        rel_parts = md_path.relative_to(notes_dir).parts
        if any(part in _EXCLUDED_NOTES_PARTS for part in rel_parts):
            continue

        rel_str = md_path.relative_to(root).as_posix()
        text = md_path.read_text(encoding="utf-8", errors="replace")

        if md_path.name != "00-inbox.md":
            body_text = _FRONTMATTER_RE.sub("", text, count=1)
            stripped_lines = [
                ln.strip()
                for ln in body_text.splitlines()
                if ln.strip() and not ln.strip().startswith(("<!--", "---"))
            ]
            if not body_text.strip() or not stripped_lines:
                findings.append(
                    VaultFinding(
                        category="empty_note",
                        severity="WARN",
                        path=rel_str,
                        message="Empty markdown note file",
                    )
                )

        if len(rel_parts) >= 2 and (
            rel_parts[0] == "10-courses" or rel_parts[:2] == ("20-engineering", "papers")
        ):
            fm = _parse_frontmatter(text)
            missing = [k for k in ("type", "status") if not fm or not fm.get(k)]
            if missing:
                findings.append(
                    VaultFinding(
                        category="missing_frontmatter",
                        severity="WARN",
                        path=rel_str,
                        message=f"Missing required YAML frontmatter field(s): {', '.join(missing)}",
                    )
                )

        in_fence = False
        for line_no, raw_line in enumerate(text.splitlines(), start=1):
            stripped = raw_line.lstrip()
            if stripped.startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            for raw_target in _REL_LINK_RE.findall(_strip_inline_code(raw_line)):
                target = raw_target.strip("<>")
                if not target or target.startswith("#") or _SCHEME_RE.match(target):
                    continue
                target_no_frag = unquote(target.split("#", 1)[0].split("?", 1)[0])
                if not target_no_frag:
                    continue
                resolved = (md_path.parent / target_no_frag).resolve()
                if not resolved.exists():
                    findings.append(
                        VaultFinding(
                            category="broken_link",
                            severity="ERROR",
                            path=f"{rel_str}:{line_no}",
                            message=f"Broken relative link target: {target}",
                        )
                    )

        if len(rel_parts) >= 2 and rel_parts[0] == "10-courses":
            course_errors, _ = audit_file(md_path)
            for err in course_errors:
                if err == "Missing YAML frontmatter" or "broken image link" in err:
                    continue
                findings.append(
                    VaultFinding(
                        category="course_md_hygiene",
                        severity="ERROR",
                        path=rel_str,
                        message=err,
                    )
                )
    return findings, inbox_count


def _check_context_budgets(root: Path) -> list[VaultFinding]:
    """Ensure always-on AGENTS.md and on-demand context/ files stay within line limits."""
    findings: list[VaultFinding] = []
    budgets = (
        (root / ".agents" / "rules" / "AGENTS.md", 60),
        (root / "context" / "prefs-and-decisions.md", 55),
    )
    for path, max_lines in budgets:
        if not path.is_file():
            continue
        line_count = len(path.read_text(encoding="utf-8").splitlines())
        if line_count > max_lines:
            findings.append(
                VaultFinding(
                    category="budget_overflow",
                    severity="WARN",
                    path=path.relative_to(root).as_posix(),
                    message=f"File exceeds {max_lines}-line budget ({line_count} lines)",
                )
            )
    return findings


def _check_lychee_links(
    root: Path,
    *,
    online: bool = False,
    existing_broken: set[str] | None = None,
) -> list[VaultFinding]:
    """Run optional lychee Markdown link sweep over notes/ (offline by default)."""
    notes_dir = root / "notes"
    if not notes_dir.is_dir():
        return []

    lychee_bin = shutil.which("lychee")
    if not lychee_bin:
        return [
            VaultFinding(
                category="lychee_missing",
                severity="WARN",
                path="notes/",
                message="lychee binary not found on PATH; skipping lychee link sweep",
            )
        ]

    cmd = [
        lychee_bin,
        "--format",
        "json",
        "--no-progress",
        "--exclude-path",
        r"(^|/)(\.obsidian|\.trash|\.git|assets)(/|$)",
    ]
    if not online:
        cmd.append("--offline")
    cmd.append(str(notes_dir))

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=90 if online else 30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [
            VaultFinding(
                category="lychee_error",
                severity="WARN",
                path="notes/",
                message=f"lychee invocation failed: {exc}",
            )
        ]

    raw_out = proc.stdout.strip()
    if not raw_out:
        return []
    try:
        data = json.loads(raw_out)
    except json.JSONDecodeError as exc:
        return [
            VaultFinding(
                category="lychee_error",
                severity="WARN",
                path="notes/",
                message=f"lychee returned non-JSON output: {exc}",
            )
        ]

    seen_paths = existing_broken or set()
    findings: list[VaultFinding] = []
    error_map = data.get("error_map") or {}
    root_resolved = root.resolve()

    for file_str, entries in sorted(error_map.items()):
        file_path = Path(file_str).resolve()
        try:
            rel_str = file_path.relative_to(root_resolved).as_posix()
        except ValueError:
            rel_str = file_str
        for entry in entries or []:
            span = entry.get("span") or {}
            line_no = span.get("line")
            loc = f"{rel_str}:{line_no}" if isinstance(line_no, int) else rel_str
            url = str(entry.get("url") or "")
            is_local = url.startswith("file://") or not _SCHEME_RE.match(url)
            if is_local and loc in seen_paths:
                continue
            status = entry.get("status") or {}
            reason = str(status.get("text") or "Link check failed")
            findings.append(
                VaultFinding(
                    category="lychee_link",
                    severity="ERROR" if is_local else "WARN",
                    path=loc,
                    message=f"{url} — {reason}",
                )
            )
    return findings


def run_vault_doctor(
    root: Path,
    today: dt.date | None = None,
    *,
    use_lychee: bool = False,
    lychee_online: bool = False,
) -> dict[str, Any]:
    """Run all deterministic vault and workspace hygiene checks."""
    ref_day = today or dt.date.today()
    findings: list[VaultFinding] = []
    findings.extend(_check_career_and_applications(root, ref_day))
    note_findings, inbox_count = _check_notes_vault(root)
    findings.extend(note_findings)
    if use_lychee or lychee_online:
        existing_broken = {f.path for f in note_findings if f.category == "broken_link"}
        findings.extend(
            _check_lychee_links(root, online=lychee_online, existing_broken=existing_broken)
        )
    findings.extend(_check_context_budgets(root))

    status = "CLEAN" if not findings else "WARN"
    if any(f.severity == "ERROR" for f in findings):
        status = "ERROR"

    return {
        "root": str(root),
        "today": ref_day.isoformat(),
        "status": status,
        "finding_count": len(findings),
        "inbox_count": inbox_count,
        "findings": [asdict(f) for f in findings],
    }


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for vault_doctor."""
    parser = argparse.ArgumentParser(description="Zero-token workspace & Obsidian vault hygiene checker")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[2]), help="Workspace root directory")
    parser.add_argument("--json", action="store_true", help="Emit JSON report")
    parser.add_argument("--strict", action="store_true", help="Exit 1 if any finding is reported")
    parser.add_argument("--lychee", action="store_true", help="Run fast offline lychee link sweep on notes/")
    parser.add_argument("--lychee-online", action="store_true", help="Also verify external HTTP/HTTPS URLs via lychee")
    args = parser.parse_args(argv)

    report = run_vault_doctor(
        Path(args.root).resolve(),
        use_lychee=args.lychee,
        lychee_online=args.lychee_online,
    )
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(
            f"Vault Doctor: {report['status']} | findings={report['finding_count']} | inbox={report['inbox_count']}"
        )
        for item in report["findings"]:
            print(f"- [{item['severity']}] ({item['category']}) {item['path']}: {item['message']}")

    if args.strict and report["finding_count"] > 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
