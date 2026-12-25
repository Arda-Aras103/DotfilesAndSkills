#!/usr/bin/env python3
"""Deterministic checker for reports/career.md against applications.md and hidden-opportunities.txt.

Enforces the `opportunity-scan` contract without spending LLM tokens on mechanical checks:
- Expired active listings (deadline < today)
- Imminent deadlines (today <= deadline <= today + N days)
- Schema hygiene (clickable URL, valid pay field, no verdict marks, duplicate URLs)
- Cross-checks against reports/applications.md (submitted/rejected) and configs/zen/hidden-opportunities.txt
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from datetime import date, timedelta
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import parse_qsl, urlencode, urlparse

WORKSPACE_DIR = Path(__file__).resolve().parents[2]
DEFAULT_CAREER = WORKSPACE_DIR / "notes" / "30-reports" / "career.md"
DEFAULT_APPS = WORKSPACE_DIR / "notes" / "30-reports" / "applications.md"
DEFAULT_HIDDEN = WORKSPACE_DIR / "configs" / "zen" / "hidden-opportunities.txt"

VALID_PAY = frozenset({"paid", "stipend", "unclear", "unpaid", "ucretsiz"})
ACTIVE_SUBSECTIONS = frozenset(
    {
        "Staj ve iş",
        "Hackathon",
        "Bootcamp & Öğrenci Fırsatları",
    }
)
FORBIDDEN_MARKS = ("✅", "⚠️", "❌")

_LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
_ISO_DATE_RE = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")
_ISO_RANGE_RE = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\s*[–—-]\s*(20\d{2}-\d{2}-\d{2})\b")
_HREF_RULE_RE = re.compile(r'^([a-z0-9.-]+)##.*?href\*="([^"]+)"', re.I)
_TEXT_RULE_RE = re.compile(r'^([a-z0-9.-]+)##.*?:has-text\(([^)]+)\)', re.I)
_PRIVATE_ID_RE = re.compile(r"\b(?:APP|TGT)-\d+\b|\[Başvuruldu:", re.I)


@dataclass
class CareerEntry:
    line: int
    section: str
    subsection: str
    title: str
    urls: list[str]
    deadline: str | None
    pay: str | None
    raw: str


@dataclass
class AppEntry:
    app_id: str
    company: str
    title: str
    status: str
    urls: list[str]


@dataclass
class HiddenRule:
    domain: str
    kind: str  # "href" or "text"
    needle: str
    note: str


_IDENTITY_QUERY_KEYS = frozenset(
    {
        "poid",
        "pnid",
        "jobid",
        "selectedjob",
        "compid",
        "id",
        "vacancyid",
        "postingid",
    }
)


def normalize_url(raw_url: str) -> str:
    """Normalize URL to lowercase host (without www.) + trimmed path + canonical identity query params."""
    parsed = urlparse(raw_url.strip())
    host = (parsed.hostname or "").lower().removeprefix("www.")
    path = parsed.path.rstrip("/") or "/"
    id_params = sorted(
        (k.lower(), v.strip().lower())
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() in _IDENTITY_QUERY_KEYS
    )
    query = f"?{urlencode(id_params)}" if id_params else ""
    return f"{host}{path}{query}".lower()


def _split_top_level_fields(text: str) -> list[str]:
    """Split on ` — ` only outside Markdown `[...]` link text and `(...)` targets/notes."""
    fields: list[str] = []
    buf: list[str] = []
    bracket_depth = 0
    paren_depth = 0
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "[":
            bracket_depth += 1
        elif ch == "]" and bracket_depth > 0:
            bracket_depth -= 1
        elif ch == "(":
            paren_depth += 1
        elif ch == ")" and paren_depth > 0:
            paren_depth -= 1
        if bracket_depth == 0 and paren_depth == 0 and text[i : i + 3] == " — ":
            fields.append("".join(buf).strip())
            buf = []
            i += 3
            continue
        buf.append(ch)
        i += 1
    fields.append("".join(buf).strip())
    return fields


_POSTING_DATE_RE = re.compile(
    r"\b(?:ilan\s+tarihi|yay[ıi]n\s+tarihi|yay[ıi]mlanma|posted(?:\s+on)?|published(?:\s+on)?|güncellendi|updated)\s*:?\s*20\d{2}-\d{2}-\d{2}\b",
    re.I,
)


def _parse_deadline(segment: str) -> str | None:
    """Extract the primary closing YYYY-MM-DD deadline from a deadline field."""
    # Prefer dates outside parenthetical notes first so secondary notes don't override main deadline
    outside = re.sub(r"\([^)]*\)", " ", segment)
    cleaned = _POSTING_DATE_RE.sub(" ", segment)
    for text in (outside, cleaned):
        range_match = _ISO_RANGE_RE.search(text)
        if range_match:
            return range_match.group(2)
        iso_match = _ISO_DATE_RE.search(text)
        if iso_match:
            return iso_match.group(1)
    return None


def parse_career(path: Path) -> dict[str, list[CareerEntry]]:
    """Parse reports/career.md into structured entries grouped by top-level section."""
    result: dict[str, list[CareerEntry]] = {
        "active": [],
        "next_window": [],
        "uymaz": [],
        "kapali": [],
        "bakilmadi": [],
    }
    if not path.is_file():
        return result

    section = ""
    subsection = ""
    for lineno, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        stripped = raw_line.strip()
        if stripped.startswith("## "):
            heading = stripped[3:].strip()
            subsection = ""
            if heading.startswith("Doğrulanan"):
                section = "dogrulanan"
            elif heading.startswith("Uymaz"):
                section = "uymaz"
            elif heading.startswith("Kapalı"):
                section = "kapali"
            elif heading.startswith("Bakılmadı"):
                section = "bakilmadi"
            else:
                section = "other"
            continue

        if stripped.startswith("### "):
            subsection = stripped[4:].strip()
            continue

        if not stripped.startswith("- "):
            continue

        body = stripped[2:].strip()
        links = _LINK_RE.findall(body)
        urls = [url for _, url in links]
        title = links[0][0].strip() if links else body.split(" — ", 1)[0].strip()

        parts = _split_top_level_fields(body)
        deadline: str | None = None
        pay: str | None = None
        if section == "dogrulanan":
            if len(parts) >= 4:
                deadline = _parse_deadline(parts[3])
            else:
                deadline = _parse_deadline(body)
            if len(parts) >= 2 and parts[-1].lower() in VALID_PAY:
                pay = parts[-1].lower()
            elif len(parts) >= 5:
                pay = parts[-1].strip()

        entry = CareerEntry(
            line=lineno,
            section=section,
            subsection=subsection,
            title=title,
            urls=urls,
            deadline=deadline,
            pay=pay,
            raw=body,
        )

        if section == "dogrulanan":
            if subsection == "Sonraki pencere":
                result["next_window"].append(entry)
            elif subsection in ACTIVE_SUBSECTIONS:
                result["active"].append(entry)
        elif section in result:
            result[section].append(entry)

    return result


def parse_applications(path: Path) -> list[AppEntry]:
    """Parse markdown table rows from reports/applications.md."""
    if not path.is_file():
        return []
    entries: list[AppEntry] = []
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        stripped = raw_line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        if len(cells) < 5:
            continue
        id_clean = re.sub(r"[*`]", "", cells[0]).strip()
        if not re.match(r"^(?:APP|TGT)-\d+$", id_clean):
            continue
        company = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cells[1]).strip()
        links = _LINK_RE.findall(cells[2])
        title = links[0][0].strip() if links else cells[2]
        urls = [url for _, url in _LINK_RE.findall(raw_line)]
        status = re.sub(r"`", "", cells[4]).strip()
        entries.append(AppEntry(app_id=id_clean, company=company, title=title, status=status, urls=urls))
    return entries


def parse_hidden(path: Path) -> list[HiddenRule]:
    """Parse uBlock Origin rules from configs/zen/hidden-opportunities.txt."""
    if not path.is_file():
        return []
    rules: list[HiddenRule] = []
    last_note = ""
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        stripped = raw_line.strip()
        if not stripped:
            continue
        if stripped.startswith("!"):
            if stripped.startswith("! [20"):
                last_note = stripped[2:].strip()
            continue
        href_m = _HREF_RULE_RE.match(stripped)
        if href_m:
            rules.append(
                HiddenRule(
                    domain=href_m.group(1).lower().removeprefix("www."),
                    kind="href",
                    needle=href_m.group(2).lower(),
                    note=last_note,
                )
            )
            continue
        text_m = _TEXT_RULE_RE.match(stripped)
        if text_m:
            needle = text_m.group(2).replace("\\)", ")").replace("\\,", ",").replace("\\\\", "\\").strip().lower()
            rules.append(
                HiddenRule(
                    domain=text_m.group(1).lower().removeprefix("www."),
                    kind="text",
                    needle=needle,
                    note=last_note,
                )
            )
    return rules


def _match_hidden(urls: list[str], title: str, rules: list[HiddenRule]) -> HiddenRule | None:
    title_low = title.lower()
    for rule in rules:
        if rule.kind == "href":
            for url in urls:
                parsed = urlparse(url)
                host = (parsed.hostname or "").lower().removeprefix("www.")
                if (host == rule.domain or host.endswith("." + rule.domain)) and rule.needle in url.lower():
                    return rule
        elif rule.kind == "text" and rule.needle and rule.needle in title_low:
            return rule
    return None


def _match_application(urls: list[str], title: str, apps: list[AppEntry]) -> AppEntry | None:
    entry_norms = {normalize_url(u) for u in urls}
    for app in apps:
        app_norms = {normalize_url(u) for u in app.urls}
        # Only match specific paths (skip bare domain homepages like / or /tr/kariyer)
        specific_overlap = {
            u for u in (entry_norms & app_norms) if urlparse("https://" + u).path not in {"", "/", "/tr", "/en"}
        }
        if specific_overlap:
            return app
    title_low = title.lower()
    for app in apps:
        if app.app_id.startswith("APP-") and len(app.title) >= 8 and app.title.lower() in title_low:
            return app
    return None


def run_check(
    career_path: Path,
    apps_path: Path,
    hidden_path: Path,
    today: date,
    urgent_days: int = 7,
) -> dict:
    parsed = parse_career(career_path)
    apps = parse_applications(apps_path)
    hidden = parse_hidden(hidden_path)

    expired: list[dict] = []
    urgent: list[dict] = []
    schema_issues: list[dict] = []
    app_overlaps: list[dict] = []
    hidden_overlaps: list[dict] = []
    uymaz_overlaps: list[dict] = []

    seen_urls: dict[str, int] = {}
    uymaz_urls = {normalize_url(u) for e in parsed["uymaz"] for u in e.urls if urlparse(u).path not in {"", "/"}}

    # Check forbidden marks and personal APP/TGT ID leaks (career.md is shared to Ortak Kariyer)
    if career_path.is_file():
        for lineno, line in enumerate(career_path.read_text(encoding="utf-8").splitlines(), start=1):
            if line.strip().startswith("## Arşiv"):
                break
            if any(mark in line for mark in FORBIDDEN_MARKS):
                schema_issues.append({"line": lineno, "issue": "forbidden_verdict_mark", "detail": line.strip()[:120]})
            if _PRIVATE_ID_RE.search(line):
                schema_issues.append({"line": lineno, "issue": "shared_privacy_leak", "detail": line.strip()[:120]})

    horizon = today + timedelta(days=urgent_days)

    for entry in parsed["active"]:
        # Schema validation
        if not entry.urls and "url bulunamadi" not in entry.raw.lower():
            schema_issues.append({"line": entry.line, "title": entry.title, "issue": "missing_official_url"})
        if entry.pay not in VALID_PAY:
            schema_issues.append({"line": entry.line, "title": entry.title, "issue": "invalid_or_missing_pay", "value": entry.pay})

        for url in entry.urls:
            norm = normalize_url(url)
            if urlparse(url).path not in {"", "/"}:
                if norm in seen_urls:
                    schema_issues.append(
                        {"line": entry.line, "title": entry.title, "issue": "duplicate_url", "first_line": seen_urls[norm], "url": url}
                    )
                else:
                    seen_urls[norm] = entry.line
                if norm in uymaz_urls:
                    uymaz_overlaps.append({"line": entry.line, "title": entry.title, "url": url})

        # Deadline classification
        if entry.deadline:
            dl = date.fromisoformat(entry.deadline)
            days_left = (dl - today).days
            if dl < today:
                expired.append(
                    {
                        "line": entry.line,
                        "subsection": entry.subsection,
                        "title": entry.title,
                        "deadline": entry.deadline,
                        "days_overdue": -days_left,
                        "url": entry.urls[0] if entry.urls else "",
                    }
                )
            elif dl <= horizon:
                urgent.append(
                    {
                        "line": entry.line,
                        "subsection": entry.subsection,
                        "title": entry.title,
                        "deadline": entry.deadline,
                        "days_left": days_left,
                        "url": entry.urls[0] if entry.urls else "",
                    }
                )

        # Cross-check applications.md (flag submitted APP-* or rejected rows)
        matched_app = _match_application(entry.urls, entry.title, apps)
        if matched_app and (matched_app.app_id.startswith("APP-") or "Red" in matched_app.status):
            app_overlaps.append(
                {
                    "line": entry.line,
                    "title": entry.title,
                    "app_id": matched_app.app_id,
                    "status": matched_app.status,
                }
            )

        # Cross-check hidden-opportunities.txt
        matched_hidden = _match_hidden(entry.urls, entry.title, hidden)
        if matched_hidden:
            hidden_overlaps.append(
                {
                    "line": entry.line,
                    "title": entry.title,
                    "domain": matched_hidden.domain,
                    "needle": matched_hidden.needle,
                    "note": matched_hidden.note,
                }
            )

    urgent.sort(key=lambda x: (x["deadline"], x["title"]))
    expired.sort(key=lambda x: (x["deadline"], x["title"]))

    return {
        "today": today.isoformat(),
        "counts": {
            "active": len(parsed["active"]),
            "next_window": len(parsed["next_window"]),
            "uymaz": len(parsed["uymaz"]),
            "kapali": len(parsed["kapali"]),
            "bakilmadi": len(parsed["bakilmadi"]),
            "expired": len(expired),
            "urgent": len(urgent),
            "schema_issues": len(schema_issues),
            "app_overlaps": len(app_overlaps),
            "hidden_overlaps": len(hidden_overlaps),
            "uymaz_overlaps": len(uymaz_overlaps),
        },
        "expired": expired,
        "urgent": urgent,
        "schema_issues": schema_issues,
        "app_overlaps": app_overlaps,
        "hidden_overlaps": hidden_overlaps,
        "uymaz_overlaps": uymaz_overlaps,
    }


def run_is_blocked(
    query: str,
    career_path: Path,
    apps_path: Path,
    hidden_path: Path,
) -> list[dict]:
    """Check whether a candidate URL or title is already hidden, rejected, applied, or excluded."""
    matches: list[dict] = []
    is_url = query.startswith(("http://", "https://"))
    urls = [query] if is_url else []
    title = "" if is_url else query
    norm_q = normalize_url(query) if is_url else query.lower().strip()

    hidden = parse_hidden(hidden_path)
    matched_hidden = _match_hidden(urls, title, hidden)
    if matched_hidden:
        matches.append({"source": "hidden-opportunities.txt", "detail": matched_hidden.note or matched_hidden.needle})

    apps = parse_applications(apps_path)
    matched_app = _match_application(urls, title, apps)
    if matched_app:
        matches.append({"source": "applications.md", "app_id": matched_app.app_id, "status": matched_app.status, "title": matched_app.title})

    parsed = parse_career(career_path)
    for bucket in ("uymaz", "kapali", "active"):
        for entry in parsed[bucket]:
            entry_norms = {normalize_url(u) for u in entry.urls}
            hit = (is_url and norm_q in entry_norms) or (not is_url and norm_q in entry.raw.lower())
            if hit:
                matches.append({"source": f"career.md:{bucket}", "line": entry.line, "title": entry.title})
    return matches


def run_deadlines(career_path: Path, today: date, days: int | None) -> list[dict]:
    """List concrete upcoming YYYY-MM-DD deadlines from active career.md subsections."""
    parsed = parse_career(career_path)
    items: list[dict] = []
    horizon = today + timedelta(days=days) if days is not None else None
    for entry in parsed["active"]:
        if not entry.deadline:
            continue
        dl = date.fromisoformat(entry.deadline)
        if dl < today:
            continue
        if horizon is not None and dl > horizon:
            continue
        items.append(
            {
                "deadline": entry.deadline,
                "days_left": (dl - today).days,
                "subsection": entry.subsection,
                "title": entry.title,
                "pay": entry.pay or "unclear",
                "url": entry.urls[0] if entry.urls else "",
            }
        )
    items.sort(key=lambda x: (x["deadline"], x["title"]))
    return items


def _print_check_text(report: dict) -> None:
    c = report["counts"]
    print(
        f"Career Board Check ({report['today']}): active={c['active']} | next_window={c['next_window']} | "
        f"uymaz={c['uymaz']} | kapali={c['kapali']} | bakilmadi={c['bakilmadi']}"
    )
    if report["expired"]:
        print(f"\n[EXPIRED -> Move to ## Kapalı] ({len(report['expired'])})")
        for item in report["expired"]:
            print(f"  - L{item['line']} [{item['subsection']}] {item['title']} — {item['deadline']} ({item['days_overdue']}d overdue)")
    if report["urgent"]:
        print(f"\n[URGENT DEADLINES] ({len(report['urgent'])})")
        for item in report["urgent"]:
            print(f"  - L{item['line']} [{item['subsection']}] {item['title']} — {item['deadline']} ({item['days_left']}d left) {item['url']}")
    if report["app_overlaps"]:
        print(f"\n[ALREADY IN applications.md (APP / Red)] ({len(report['app_overlaps'])})")
        for item in report["app_overlaps"]:
            print(f"  - L{item['line']} {item['title']} -> {item['app_id']} ({item['status']})")
    if report["hidden_overlaps"]:
        print(f"\n[MATCHES hidden-opportunities.txt] ({len(report['hidden_overlaps'])})")
        for item in report["hidden_overlaps"]:
            print(f"  - L{item['line']} {item['title']} -> {item['domain']}:{item['needle']} ({item['note']})")
    if report["uymaz_overlaps"]:
        print(f"\n[MATCHES ## Uymaz, tekrar yazma] ({len(report['uymaz_overlaps'])})")
        for item in report["uymaz_overlaps"]:
            print(f"  - L{item['line']} {item['title']} ({item['url']})")
    if report["schema_issues"]:
        print(f"\n[SCHEMA ISSUES] ({len(report['schema_issues'])})")
        for item in report["schema_issues"]:
            print(f"  - L{item['line']} {item['issue']}: {item.get('title', item.get('detail', ''))}")
    if not any(report[k] for k in ("expired", "app_overlaps", "hidden_overlaps", "uymaz_overlaps", "schema_issues")):
        print("\nBoard hygiene: CLEAN (no expired, hidden, duplicate, or schema issues).")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Deterministic audit & cross-check helper for reports/career.md.")
    parser.add_argument("--career", type=Path, default=DEFAULT_CAREER, help="Path to reports/career.md")
    parser.add_argument("--apps", type=Path, default=DEFAULT_APPS, help="Path to reports/applications.md")
    parser.add_argument("--hidden", type=Path, default=DEFAULT_HIDDEN, help="Path to hidden-opportunities.txt")
    parser.add_argument("--today", type=date.fromisoformat, default=date.today(), help="Override current date (YYYY-MM-DD)")

    sub = parser.add_subparsers(dest="cmd")

    p_check = sub.add_parser("check", help="Run full hygiene, expiry, deadline, and cross-check audit")
    p_check.add_argument("--days", type=int, default=7, help="Urgent deadline window in days (default: 7)")
    p_check.add_argument("--json", action="store_true", help="Emit JSON output")

    p_block = sub.add_parser("is-blocked", help="Check if a URL or title is already hidden, excluded, or applied")
    p_block.add_argument("query", help="URL or title substring to check")
    p_block.add_argument("--json", action="store_true", help="Emit JSON output")

    p_dl = sub.add_parser("deadlines", help="List upcoming YYYY-MM-DD deadlines from active career.md items")
    p_dl.add_argument("--days", type=int, default=None, help="Limit to deadlines within N days (omit for all upcoming)")
    p_dl.add_argument("--json", action="store_true", help="Emit JSON output")

    p_pre = sub.add_parser("prefilter", help="Check is-blocked then Free-Tier prefilter public listings via Gemini Decision 2")
    p_pre.add_argument("--file", type=Path, default=None, help="Read candidate lines from file (default: stdin)")
    p_pre.add_argument("--min-fit", type=float, default=1.5, help="Minimum fit score 0..3 to keep (default: 1.5)")
    p_pre.add_argument("--min-yes", type=float, default=0.5, help="Minimum relevant P(yes) to keep (default: 0.5)")
    p_pre.add_argument("--dry-run", action="store_true", help="Preview candidates without calling Decision 2 API")
    p_pre.add_argument("--json", action="store_true", help="Emit JSON output")

    args = parser.parse_args(argv)
    cmd = args.cmd or "check"

    if cmd == "check":
        days = getattr(args, "days", 7)
        as_json = getattr(args, "json", False)
        report = run_check(args.career, args.apps, args.hidden, today=args.today, urgent_days=days)
        if as_json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            _print_check_text(report)
        return 0

    if cmd == "is-blocked":
        matches = run_is_blocked(args.query, args.career, args.apps, args.hidden)
        if args.json:
            print(json.dumps({"query": args.query, "blocked": bool(matches), "matches": matches}, ensure_ascii=False, indent=2))
        elif matches:
            for m in matches:
                print(f"[MATCH] {m['source']}: {m}")
        else:
            print(f"[CLEAN] {args.query}")
        return 0

    if cmd == "deadlines":
        items = run_deadlines(args.career, today=args.today, days=args.days)
        if args.json:
            print(json.dumps(items, ensure_ascii=False, indent=2))
        elif not items:
            print("Yaklaşan somut tarih yok.")
        else:
            for item in items:
                print(f"- {item['deadline']} ({item['days_left']}d) [{item['subsection']}] {item['title']} — {item['pay']} — {item['url']}")
        return 0

    if cmd == "prefilter":
        raw = args.file.read_text(encoding="utf-8") if args.file else sys.stdin.read()
        lines = [ln.strip() for ln in raw.splitlines() if ln.strip() and not ln.strip().startswith("#")]
        blocked: list[dict] = []
        clean_lines: list[str] = []
        for ln in lines:
            url_m = re.search(r"https?://\S+", ln)
            query = url_m.group(0).rstrip(").,>") if url_m else ln.split("|", 1)[0].strip()
            matches = run_is_blocked(query, args.career, args.apps, args.hidden)
            if matches:
                blocked.append({"line": ln, "matches": matches})
            else:
                clean_lines.append(ln)

        if not clean_lines:
            out = {"blocked": blocked, "keepers": [], "filtered_out": []}
            if args.json:
                print(json.dumps(out, ensure_ascii=False, indent=2))
            else:
                print(f"Blocked: {len(blocked)}, Clean: 0")
            return 0

        triage_script = WORKSPACE_DIR / "scripts" / "agent" / "decision_triage.py"
        cmd_args = [
            str(triage_script),
            "--preset", "opportunity",
            "--batch",
            "--split-mode", "lines",
            "--stdin",
            "--json",
        ]
        if args.dry_run:
            cmd_args.append("--dry-run")
        proc = subprocess.run(
            cmd_args,
            input="\n".join(clean_lines),
            text=True,
            capture_output=True,
            check=False,
        )
        if proc.returncode != 0:
            print(proc.stderr.strip() or proc.stdout.strip(), file=sys.stderr)
            return proc.returncode

        triage_data = json.loads(proc.stdout)
        if args.dry_run:
            out = {"dry_run": True, "blocked": blocked, "to_evaluate": triage_data.get("items", [])}
            print(json.dumps(out, ensure_ascii=False, indent=2))
            return 0

        keepers: list[dict] = []
        filtered_out: list[dict] = []
        for it in triage_data.get("items", []):
            ans = it["answers"]
            p_yes = ans.get("relevant", {}).get("p_yes", 0.0)
            fit = ans.get("fit", {}).get("score", 0.0)
            if p_yes >= args.min_yes and fit >= args.min_fit:
                keepers.append(it)
            else:
                filtered_out.append(it)

        out = {"blocked": blocked, "keepers": keepers, "filtered_out": filtered_out}
        if args.json:
            print(json.dumps(out, ensure_ascii=False, indent=2))
        else:
            print(f"Prefilter summary: blocked={len(blocked)}, keepers={len(keepers)}, filtered_out={len(filtered_out)}")
            for k in keepers:
                a = k["answers"]
                print(f"  [KEEP] {k['title']} | relevant={a['relevant']['p_yes']:.2f} | cat={a['category']['choice']} | fit={a['fit']['score']:.2f}/3")
            for f in filtered_out:
                a = f["answers"]
                print(f"  [DROP] {f['title']} | relevant={a['relevant']['p_yes']:.2f} | cat={a['category']['choice']} | fit={a['fit']['score']:.2f}/3")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
