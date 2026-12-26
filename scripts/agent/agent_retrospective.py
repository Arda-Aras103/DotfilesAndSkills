#!/usr/bin/env python3
"""Deterministic retrospective analyzer for Antigravity self-improvement audits.

Aggregates local friction telemetry (`logs/agent-friction.jsonl`), recent
conversation correction signals (`transcript.jsonl`), rule/skill size budgets,
and global skill symlink health without modifying any files.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

_HOOKS_DIR = str(Path(__file__).resolve().parents[1] / "hooks")
if _HOOKS_DIR not in sys.path:
    sys.path.insert(0, _HOOKS_DIR)

from friction_logger import redact_text

WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FRICTION_LOG = WORKSPACE_ROOT / "logs" / "agent-friction.jsonl"
DEFAULT_BRAIN_DIR = Path.home() / ".gemini" / "antigravity" / "brain"
DEFAULT_GLOBAL_SKILLS_DIR = Path.home() / ".gemini" / "config" / "skills"

RULE_BYTE_CAP = 24_000
RULE_WARN_BYTES = 18_000
SKILL_LINE_CAP = 100
SKILL_CHAR_CAP = 2500

_CORRECTION_RE = re.compile(
    r"(?i)(?:\b(?:hay[ıi]r|yanl[ıi][şs]|bozdun|[öo]yle de[ğg]il|bunu istemedim|onu de[ğg]il|"
    r"tekrar hata|hala bozuk|d[üu]zelt|yapma|sil bunu|geri al|"
    r"wrong|not what i asked|don't do|stop doing|instead of|you broke|still broken|revert)\b)"
)
_HEX_OR_NUM_RE = re.compile(r"\b(?:0x[0-9a-fA-F]+|\d{3,})\b")
_PATH_LINE_RE = re.compile(r"line \d+|col \d+")
_USER_REQUEST_RE = re.compile(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", re.S)


def _parse_iso_utc(raw: str) -> dt.datetime | None:
    """Parse an ISO-8601 UTC timestamp safely."""
    if not raw:
        return None
    try:
        cleaned = raw.replace("Z", "+00:00")
        parsed = dt.datetime.fromisoformat(cleaned)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(dt.timezone.utc)
    except ValueError:
        return None


def _normalize_error_sig(error: str) -> str:
    """Collapse variable numbers/line offsets so identical errors cluster cleanly."""
    sig = _PATH_LINE_RE.sub("line N", error.strip())
    sig = _HEX_OR_NUM_RE.sub("N", sig)
    return sig[:100]


def analyze_friction_log(
    log_path: Path,
    since: dt.datetime,
) -> dict[str, Any]:
    """Summarize PostToolUse errors and abnormal Stop events since `since`."""
    tool_error_counts: Counter[tuple[str, str]] = Counter()
    tool_counts: Counter[str] = Counter()
    sample_targets: dict[tuple[str, str], str] = {}
    stop_reasons: Counter[str] = Counter()
    total_in_window = 0
    malformed = 0

    if not log_path.exists():
        return {
            "exists": False,
            "total_events": 0,
            "malformed_lines": 0,
            "by_tool": [],
            "top_errors": [],
            "abnormal_stops": [],
        }

    for line in log_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            malformed += 1
            continue
        if not isinstance(row, dict):
            malformed += 1
            continue
        ts = _parse_iso_utc(str(row.get("ts") or ""))
        if ts is not None and ts < since:
            continue

        total_in_window += 1
        event = str(row.get("event") or "")
        if event == "PostToolUse":
            tool = str(row.get("tool") or "unknown")
            err_sig = _normalize_error_sig(str(row.get("error") or "unknown"))
            tool_counts[tool] += 1
            key = (tool, err_sig)
            tool_error_counts[key] += 1
            if key not in sample_targets and row.get("target"):
                sample_targets[key] = str(row["target"])
        elif event == "Stop":
            reason = str(row.get("terminationReason") or "UNKNOWN")
            stop_reasons[reason] += 1

    top_errors = [
        {
            "tool": tool,
            "error": err_sig,
            "count": count,
            "sample_target": sample_targets.get((tool, err_sig), ""),
        }
        for (tool, err_sig), count in tool_error_counts.most_common(10)
    ]
    return {
        "exists": True,
        "total_events": total_in_window,
        "malformed_lines": malformed,
        "by_tool": [{"tool": t, "count": c} for t, c in tool_counts.most_common(10)],
        "top_errors": top_errors,
        "abnormal_stops": [{"reason": r, "count": c} for r, c in stop_reasons.most_common(10)],
    }


def _unwrap_user_request(text: str) -> str:
    """Return inner <USER_REQUEST> body when transcript wraps user turns with metadata tags."""
    m = _USER_REQUEST_RE.search(text)
    if m:
        return m.group(1).strip()
    return text.strip()


def _extract_user_text(entry: dict[str, Any]) -> str:
    """Extract user message text from common Antigravity transcript JSONL shapes."""
    role = str(entry.get("role") or entry.get("author") or entry.get("type") or "").lower()
    if "user" not in role:
        return ""
    for key in ("content", "text", "message", "userMessage"):
        val = entry.get(key)
        if isinstance(val, str) and val.strip():
            return _unwrap_user_request(val)
        if isinstance(val, list):
            parts = [
                str(p.get("text") or p.get("content") or "")
                for p in val
                if isinstance(p, dict)
            ]
            joined = " ".join(p for p in parts if p.strip())
            if joined:
                return _unwrap_user_request(joined)
    return ""


def scan_transcript_corrections(
    brain_dir: Path,
    since: dt.datetime,
    max_samples: int = 12,
) -> dict[str, Any]:
    """Scan recent compact transcript.jsonl files for user correction signals."""
    scanned = 0
    hits: list[dict[str, str]] = []
    if not brain_dir.exists():
        return {"scanned_conversations": 0, "correction_hits": []}

    since_ts = since.timestamp()
    candidates = sorted(
        brain_dir.glob("*/.system_generated/logs/transcript.jsonl"),
        key=lambda p: p.stat().st_mtime if p.exists() else 0.0,
        reverse=True,
    )
    for tpath in candidates:
        try:
            if tpath.stat().st_mtime < since_ts:
                continue
        except OSError:
            continue
        scanned += 1
        conv_id = tpath.parents[2].name
        try:
            lines = tpath.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for line in lines:
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(entry, dict):
                continue
            text = _extract_user_text(entry)
            if not text or len(text) > 1200:
                continue
            if _CORRECTION_RE.search(text):
                hits.append(
                    {
                        "conversationId": conv_id,
                        "snippet": redact_text(text, max_len=140),
                    }
                )
                if len(hits) >= max_samples:
                    return {"scanned_conversations": scanned, "correction_hits": hits}
    return {"scanned_conversations": scanned, "correction_hits": hits}


def audit_rules_and_skills(
    workspace_root: Path,
    global_skills_dir: Path | None = DEFAULT_GLOBAL_SKILLS_DIR,
) -> dict[str, Any]:
    """Check rule byte caps, skill line/char caps, and global skill symlink hygiene."""
    rule_files: list[dict[str, Any]] = []
    rule_candidates = sorted(
        {
            *workspace_root.glob(".agents/rules/*.md"),
            *workspace_root.glob("AGENTS.md"),
            *workspace_root.glob("GEMINI.md"),
            *workspace_root.glob("projects/**/AGENTS.md"),
        }
    )
    _SKIP_DIRS = {"node_modules", ".venv", "target", "dist", ".git", ".amplify"}
    for rpath in rule_candidates:
        if not rpath.is_file() or any(part in _SKIP_DIRS for part in rpath.parts):
            continue
        size = rpath.stat().st_size
        status = "OVER_CAP" if size > RULE_BYTE_CAP else ("WARN" if size >= RULE_WARN_BYTES else "OK")
        rule_files.append(
            {
                "path": str(rpath.relative_to(workspace_root)),
                "bytes": size,
                "pct_of_cap": round((size / RULE_BYTE_CAP) * 100, 1),
                "status": status,
            }
        )

    skill_issues: list[dict[str, Any]] = []
    workspace_skills: set[str] = set()
    skills_root = workspace_root / ".agents" / "skills"
    if skills_root.exists():
        for smd in sorted(skills_root.glob("*/SKILL.md")):
            name = smd.parent.name
            workspace_skills.add(name)
            text = smd.read_text(encoding="utf-8", errors="replace")
            lines = len(text.splitlines())
            chars = len(text)
            if lines > SKILL_LINE_CAP or chars > SKILL_CHAR_CAP:
                skill_issues.append(
                    {
                        "skill": name,
                        "lines": lines,
                        "chars": chars,
                        "issue": f"Exceeds budget ({lines}L/{chars}C > {SKILL_LINE_CAP}L/{SKILL_CHAR_CAP}C)",
                    }
                )

    symlink_issues: list[dict[str, str]] = []
    if global_skills_dir is not None and global_skills_dir.exists():
        linked_names: set[str] = set()
        for entry in sorted(global_skills_dir.iterdir()):
            linked_names.add(entry.name)
            if entry.is_symlink() and not entry.exists():
                symlink_issues.append({"skill": entry.name, "issue": "Broken symlink in global skills dir"})
        for missing in sorted(workspace_skills - linked_names):
            symlink_issues.append({"skill": missing, "issue": "Missing symlink in ~/.gemini/config/skills/"})

    return {
        "rules": rule_files,
        "skill_count": len(workspace_skills),
        "skill_budget_issues": skill_issues,
        "symlink_issues": symlink_issues,
    }


def format_markdown_report(report: dict[str, Any]) -> str:
    """Render structured retrospective report as compact Markdown."""
    out: list[str] = [
        f"# Agent Retrospective Summary (Last {report['window_days']} Days)",
        f"- Generated UTC: `{report['generated_utc']}`",
        "",
        "## 1. Friction Telemetry",
    ]
    fr = report["friction"]
    if not fr["exists"]:
        out.append("- No friction log yet (`logs/agent-friction.jsonl` will be created on first tool/stop failure).")
    elif fr["total_events"] == 0:
        out.append(f"- 0 friction events recorded in the last {report['window_days']} days.")
    else:
        out.append(f"- Events in window: **{fr['total_events']}** (malformed lines: {fr['malformed_lines']})")
        if fr["top_errors"]:
            out.append("- Top tool errors:")
            for item in fr["top_errors"]:
                sample = f" (`{item['sample_target']}`)" if item["sample_target"] else ""
                out.append(f"  - `{item['tool']}` ×{item['count']}: {item['error']}{sample}")
        if fr["abnormal_stops"]:
            stops = ", ".join(f"`{s['reason']}` ×{s['count']}" for s in fr["abnormal_stops"])
            out.append(f"- Abnormal stops: {stops}")

    out.extend(["", "## 2. Transcript Correction Signals"])
    tr = report["transcripts"]
    out.append(f"- Conversations scanned: **{tr['scanned_conversations']}** | Correction hits: **{len(tr['correction_hits'])}**")
    for hit in tr["correction_hits"]:
        out.append(f"  - `{hit['conversationId'][:8]}`: {hit['snippet']}")

    out.extend(["", "## 3. Rules, Skills & Symlink Hygiene"])
    hy = report["hygiene"]
    for r in hy["rules"]:
        out.append(f"- Rule `{r['path']}`: {r['bytes']} / {RULE_BYTE_CAP} bytes ({r['pct_of_cap']}%) [{r['status']}]")
    out.append(f"- Workspace skills: **{hy['skill_count']}**")
    if hy["skill_budget_issues"]:
        for issue in hy["skill_budget_issues"]:
            out.append(f"  - BUDGET WARN `{issue['skill']}`: {issue['issue']}")
    else:
        out.append("- Skill budgets: all within `<100L / <2500C`.")
    if hy["symlink_issues"]:
        for issue in hy["symlink_issues"]:
            out.append(f"  - SYMLINK WARN `{issue['skill']}`: {issue['issue']}")
    else:
        out.append("- Global skill symlinks: all matched and healthy.")
    return "\n".join(out) + "\n"


def run_retrospective(
    *,
    days: int = 7,
    workspace_root: Path = WORKSPACE_ROOT,
    friction_log: Path = DEFAULT_FRICTION_LOG,
    brain_dir: Path = DEFAULT_BRAIN_DIR,
    global_skills_dir: Path | None = DEFAULT_GLOBAL_SKILLS_DIR,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    """Run all deterministic retrospective checks and return structured data."""
    current = (now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc)
    since = current - dt.timedelta(days=days)
    return {
        "generated_utc": current.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "window_days": days,
        "friction": analyze_friction_log(friction_log, since=since),
        "transcripts": scan_transcript_corrections(brain_dir, since=since),
        "hygiene": audit_rules_and_skills(workspace_root, global_skills_dir=global_skills_dir),
    }


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    parser = argparse.ArgumentParser(description="Deterministic Antigravity self-improvement retrospective analyzer.")
    parser.add_argument("--days", type=int, default=7, help="Lookback window in days (default: 7).")
    parser.add_argument("--friction-log", type=Path, default=DEFAULT_FRICTION_LOG)
    parser.add_argument("--brain-dir", type=Path, default=DEFAULT_BRAIN_DIR)
    parser.add_argument("--global-skills-dir", type=Path, default=DEFAULT_GLOBAL_SKILLS_DIR)
    parser.add_argument("--workspace-root", type=Path, default=WORKSPACE_ROOT)
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of Markdown.")
    args = parser.parse_args(argv)

    report = run_retrospective(
        days=max(1, args.days),
        workspace_root=args.workspace_root,
        friction_log=args.friction_log,
        brain_dir=args.brain_dir,
        global_skills_dir=args.global_skills_dir,
    )
    if args.json:
        sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    else:
        sys.stdout.write(format_markdown_report(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
