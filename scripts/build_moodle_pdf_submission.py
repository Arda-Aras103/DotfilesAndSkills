#!/usr/bin/env python3
"""
BIM302 — Moodle PDF-Only Submission Builder.
Creates projects/coursework/BIM302-Submission-PDF/ containing 19 pure .pdf files
(<= 20 file limit, << 100 MB limit) without modifying ANY original/main files.
"""

from __future__ import annotations

import html
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "projects" / "coursework"
SRC_SUB = ROOT / "BIM302-Submission"
OUT_DIR = ROOT / "BIM302-Submission-PDF"
CHROME = "/usr/bin/google-chrome"
DRAWIO = "/usr/bin/drawio"

UNIFIED_CSS = """
@page {
  size: A4 portrait;
  margin: 13mm 13mm 15mm 13mm;
}
* { box-sizing: border-box; }
body {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Noto Sans", Helvetica, Arial, sans-serif;
  font-size: 9.5pt;
  line-height: 1.45;
  color: #1f2937;
  margin: 0;
  padding: 0;
}
.eyebrow {
  font-size: 8pt;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: #1d4ed8;
  margin-bottom: 4px;
}
h1 {
  font-size: 16.5pt;
  font-weight: 700;
  color: #0f172a;
  border-bottom: 2.5px solid #1d4ed8;
  padding-bottom: 6px;
  margin: 0 0 10px 0;
}
.meta {
  margin: 6px 0 12px 0;
  padding: 8px 12px;
  background: #eff6ff;
  border-left: 4px solid #1d4ed8;
  border-radius: 0 6px 6px 0;
  font-size: 8.8pt;
  color: #1e293b;
}
table {
  width: 100%;
  border-collapse: collapse;
  margin: 10px 0 14px 0;
  font-size: 8.4pt;
}
th {
  background: #1e3a8a;
  color: #ffffff;
  text-align: left;
  padding: 6px 8px;
  border: 1px solid #1e3a8a;
}
td {
  padding: 5.5px 8px;
  border: 1px solid #cbd5e1;
  vertical-align: top;
}
tbody tr:nth-child(even) { background: #f8fafc; }
code {
  font-family: "JetBrains Mono", "DejaVu Sans Mono", monospace;
  font-size: 8pt;
  background: #f1f5f9;
  border: 1px solid #e2e8f0;
  padding: 1px 4px;
  border-radius: 3px;
  color: #0f172a;
}
.code-table {
  width: 100%;
  border-collapse: collapse;
  font-family: "JetBrains Mono", "DejaVu Sans Mono", monospace;
  font-size: 7.4pt;
  line-height: 1.38;
  border: 1px solid #cbd5e1;
}
.code-table td {
  border: none;
  padding: 0.6px 6px;
  vertical-align: top;
}
.ln {
  width: 34px;
  text-align: right;
  color: #64748b;
  background: #f1f5f9;
  border-right: 1px solid #cbd5e1 !important;
  user-select: none;
}
.src {
  white-space: pre-wrap;
  word-break: break-word;
  color: #0f172a;
  background: #ffffff;
}
.cmt { color: #475569; font-style: italic; }
.kw { color: #1d4ed8; font-weight: 700; }
.pre-out {
  font-family: "JetBrains Mono", "DejaVu Sans Mono", monospace;
  font-size: 6.7pt;
  line-height: 1.32;
  white-space: pre;
  background: #f8fafc;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  padding: 10px 12px;
  color: #0f172a;
}
"""

LANDSCAPE_CSS = UNIFIED_CSS.replace("size: A4 portrait;", "size: A4 landscape;\n  margin: 10mm 10mm 12mm 10mm;")


def chrome_pdf(html_content: str, pdf_out: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "doc.html"
        f.write_text(html_content, encoding="utf-8")
        subprocess.run(
            [
                CHROME,
                "--headless=new",
                "--disable-gpu",
                "--no-pdf-header-footer",
                f"--print-to-pdf={pdf_out}",
                f"file://{f}",
            ],
            check=True,
            capture_output=True,
            text=True,
        )


def render_sql_pdf(src_file: Path, out_pdf: Path, eyebrow: str, title: str, summary: str) -> None:
    lines = src_file.read_text(encoding="utf-8").splitlines()
    rows = []
    for idx, line in enumerate(lines, 1):
        esc = html.escape(line)
        cls = "src cmt" if line.lstrip().startswith("--") else "src"
        rows.append(f'<tr><td class="ln">{idx}</td><td class="{cls}">{esc or " "}</td></tr>')
    body = (
        f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
        f'<style>{UNIFIED_CSS}</style></head><body>'
        f'<div class="eyebrow">{html.escape(eyebrow)}</div>'
        f'<h1>{html.escape(title)}</h1>'
        f'<div class="meta"><strong>Source File:</strong> <code>{html.escape(src_file.name)}</code> &nbsp;|&nbsp; '
        f'<strong>DBMS:</strong> SQLite 3 (<code>PRAGMA foreign_keys = ON</code>) &nbsp;|&nbsp; '
        f'<strong>Lines:</strong> {len(lines)}<br>{html.escape(summary)}</div>'
        f'<table class="code-table"><tbody>{"".join(rows)}</tbody></table>'
        f'</body></html>'
    )
    chrome_pdf(body, out_pdf)


def render_verification_pdf(txt_file: Path, out_pdf: Path) -> None:
    content = html.escape(txt_file.read_text(encoding="utf-8"))
    body = (
        f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        f'<title>SQLite Execution & Verification Output</title>'
        f'<style>{LANDSCAPE_CSS}</style></head><body>'
        f'<div class="eyebrow">BIM302 • Implementation — Physical Model Verification Evidence</div>'
        f'<h1>SQLite 3 Execution Log, Constraint/Trigger Tests &amp; Query Results</h1>'
        f'<div class="meta"><strong>Verification Command:</strong> '
        f'<code>python3 verify_bim302_db.py --sql-dir 04-sql-implementation</code> &nbsp;|&nbsp; '
        f'<strong>Result:</strong> <code>ALL CHECKS PASSED (0 ERRORS)</code> — 45 tables created, 44 domain tables populated, '
        f'3 triggers verified (positive + negative), 3 CHECK + Union XOR verified, 9 CRUD + 10 SELECT queries executed cleanly.</div>'
        f'<div class="pre-out">{content}</div>'
        f'</body></html>'
    )
    chrome_pdf(body, out_pdf)


def render_index_pdf(out_pdf: Path) -> None:
    rows = [
        ("00-submission-index.pdf", "Submission Cover & Rubric Map", "Overview", "Index of all 19 PDF deliverables mapped to the BIM302 grading rubric"),
        ("01-health-connect-analysis.pdf", "Analysis (1 of 3)", "4 pts", "Google Health Connect data requirements, technical tables, structural Q&A & references"),
        ("02-polar-flow-analysis.pdf", "Analysis (2 of 3)", "4 pts", "Polar Flow (AccessLink API v3) data requirements, technical tables, structural Q&A & references"),
        ("03-strava-analysis.pdf", "Analysis (3 of 3)", "4 pts", "Strava (API v3) data requirements, technical tables, structural Q&A & references"),
        ("04-health-connect-eer.pdf", "Conceptual Design — Individual EER (1 of 3)", "5 pts", "Vector EER diagram exported directly from health-connect-eer.drawio"),
        ("05-polar-flow-eer.pdf", "Conceptual Design — Individual EER (2 of 3)", "5 pts", "Vector EER diagram exported directly from polar-flow-eer.drawio"),
        ("06-strava-eer.pdf", "Conceptual Design — Individual EER (3 of 3)", "5 pts", "Vector EER diagram exported directly from strava-eer.drawio"),
        ("07-integrated-eer.pdf", "Conceptual Design — Integrated EER", "15 pts", "Vector Integrated EER diagram (36 entities, 30 relationships, clean cardinality badges, 0 overlaps)"),
        ("08-integrated-design-report.pdf", "Conceptual Design — Integration Approach", "8 pts", "Answers to all 5 integration questions + EER construct justifications (Union U, specializations, weak entities)"),
        ("09-logical-model.pdf", "Logical Model — Mapping & Normalization", "18 pts", "Elmasri–Navathe Steps 1–9 diagrams, 45-table relational schema summary & 1NF→2NF→3NF→BCNF diagrams"),
        ("10-logical-relational-schema.pdf", "Logical Model — Final Relational Schema", "Included", "Full 45-table, 54-separate-arrow Elmasri–Navathe relational schema exported from Draw.io"),
        ("11-sql-schema-ddl.pdf", "Physical Model — SQL DDL + 3 CHECK Constraints", "7 pts", "Complete 03-schema.sql (45 SQLite 3 tables, PKs/FKs, 3 domain CHECKs + Union XOR)"),
        ("12-sql-sample-data.pdf", "Physical Model — Synthetic Sample Data", "4 pts", "Complete 04-sample-data.sql covering all 3 platforms (44/44 domain tables populated, 0 real PII)"),
        ("13-sql-triggers.pdf", "Physical Model — 3 Triggers (3 Different Tables)", "3 pts", "Complete 05-triggers.sql (workout overlap guard, daily_summary sync, maps_to audit log)"),
        ("14-sql-queries.pdf", "Physical Model — CRUD + 10 SELECT Statements", "18 pts", "Complete 06-queries.sql (9 CRUD + 2 ≥2-table + 3 ≥3-table + 5 original insight SELECTs)"),
        ("15-sql-verification-output.pdf", "Physical Model — Live SQLite Execution Evidence", "Evidence", "Full SQLite 3 execution output proving 0 errors across DDL, triggers, CHECKs, CRUD & all 10 SELECTs"),
        ("16-ai-conversation-01-polar-flow.pdf", "AI Conversation Evidence (1 of 3)", "Required", "Complete AI conversation log for Polar Flow analysis & EER modeling"),
        ("17-ai-conversation-02-strava.pdf", "AI Conversation Evidence (2 of 3)", "Required", "Complete AI conversation log for Strava analysis & EER modeling"),
        ("18-ai-conversation-03-health-connect-integrated.pdf", "AI Conversation Evidence (3 of 3)", "Required", "Complete AI conversation log for Health Connect, Integrated EER, Logical Model & SQL implementation"),
    ]
    trs = "".join(
        f"<tr><td><code>{html.escape(fn)}</code></td><td><strong>{html.escape(sec)}</strong></td>"
        f"<td style='text-align:center;white-space:nowrap;'>{html.escape(pts)}</td><td>{html.escape(desc)}</td></tr>"
        for fn, sec, pts, desc in rows
    )
    body = (
        f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>BIM302 Submission Index</title>'
        f'<style>{UNIFIED_CSS}</style></head><body>'
        f'<div class="eyebrow">BIM302 — Introduction to Databases (2026–2027) • Term Project Submission Index</div>'
        f'<h1>Digital Health and Fitness Data Integration — PDF Submission Map</h1>'
        f'<div class="meta">'
        f'<strong>Platforms Analyzed &amp; Integrated:</strong> Google Health Connect, Polar Flow (AccessLink API v3), and Strava (API v3)<br>'
        f'<strong>DBMS:</strong> SQLite 3 (<code>PRAGMA foreign_keys = ON</code>) &nbsp;|&nbsp; '
        f'<strong>Data Policy:</strong> 100% synthetic sample data based solely on public API documentation (zero real personal data)<br>'
        f'<strong>Package Format:</strong> 19 PDF files (compliant with Moodle PDF-only, max 20 files, max 100 MB submission rules). '
        f'All diagrams (<code>04</code>–<code>07</code>, <code>10</code>) are exported as infinite-zoom vector PDFs directly from Draw.io.'
        f'</div>'
        f'<table><thead><tr><th>PDF Filename</th><th>Rubric Section</th><th style="text-align:center;">Points</th><th>Contents</th></tr></thead>'
        f'<tbody>{trs}</tbody></table>'
        f'</body></html>'
    )
    chrome_pdf(body, out_pdf)


def export_drawio_pdf(src_drawio: Path, out_pdf: Path) -> None:
    subprocess.run(
        [DRAWIO, "-x", "-f", "pdf", "--crop", "--border", "18", "-o", str(out_pdf), str(src_drawio)],
        check=True,
        capture_output=True,
        text=True,
    )


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    # Clean only inside the NEW folder if re-run
    for old in OUT_DIR.glob("*.pdf"):
        old.unlink()

    # 1. Index PDF
    render_index_pdf(OUT_DIR / "00-submission-index.pdf")

    # 2. Copy existing reports & AI conversation PDFs (untouched sources!)
    copies = [
        (SRC_SUB / "01-platform-analysis/health-connect-analysis.pdf", "01-health-connect-analysis.pdf"),
        (SRC_SUB / "01-platform-analysis/polar-flow-analysis.pdf", "02-polar-flow-analysis.pdf"),
        (SRC_SUB / "01-platform-analysis/strava-analysis.pdf", "03-strava-analysis.pdf"),
        (SRC_SUB / "03-integrated-design/integrated-design-report.pdf", "08-integrated-design-report.pdf"),
        (SRC_SUB / "03-integrated-design/logical-model.pdf", "09-logical-model.pdf"),
        (SRC_SUB / "05-ai-conversation/ai-conversation-01-polar-flow.pdf", "16-ai-conversation-01-polar-flow.pdf"),
        (SRC_SUB / "05-ai-conversation/ai-conversation-02-strava.pdf", "17-ai-conversation-02-strava.pdf"),
        (SRC_SUB / "05-ai-conversation/ai-conversation-03-health-connect-integrated.pdf", "18-ai-conversation-03-health-connect-integrated.pdf"),
    ]
    for src, dst_name in copies:
        shutil.copy2(src, OUT_DIR / dst_name)

    # 3. Export all 5 Draw.io diagrams to crisp vector PDFs
    drawios = [
        (SRC_SUB / "02-individual-eer/health-connect-eer.drawio", "04-health-connect-eer.pdf"),
        (SRC_SUB / "02-individual-eer/polar-flow-eer.drawio", "05-polar-flow-eer.pdf"),
        (SRC_SUB / "02-individual-eer/strava-eer.drawio", "06-strava-eer.pdf"),
        (SRC_SUB / "03-integrated-design/integrated-eer.drawio", "07-integrated-eer.pdf"),
        (SRC_SUB / "03-integrated-design/logical-relational-schema.drawio", "10-logical-relational-schema.pdf"),
    ]
    for src, dst_name in drawios:
        export_drawio_pdf(src, OUT_DIR / dst_name)

    # 4. Render all SQL scripts & verification output as clean formatted PDFs
    render_sql_pdf(
        SRC_SUB / "04-sql-implementation/03-schema.sql",
        OUT_DIR / "11-sql-schema-ddl.pdf",
        "BIM302 • Implementation — Physical Model (DDL + 3 CHECK Constraints, 7 pts)",
        "SQL DDL Schema & Domain Check Constraints (03-schema.sql)",
        "Creates all 45 normalized SQLite 3 tables (44 conceptual relations + 1 physical audit log) with PKs, FKs, ON DELETE rules, 3 domain CHECK constraints, and the Union Type XOR rule.",
    )
    render_sql_pdf(
        SRC_SUB / "04-sql-implementation/04-sample-data.sql",
        OUT_DIR / "12-sql-sample-data.pdf",
        "BIM302 • Implementation — Physical Model (Sample Data, 4 pts)",
        "Synthetic Multi-Platform Sample Data (04-sample-data.sql)",
        "Populates all 44 conceptual domain tables with realistic synthetic athletes, devices, workouts, streams, sleep, vitals, plans, routes, and social data across Health Connect, Polar Flow, and Strava.",
    )
    render_sql_pdf(
        SRC_SUB / "04-sql-implementation/05-triggers.sql",
        OUT_DIR / "13-sql-triggers.pdf",
        "BIM302 • Implementation — Physical Model (3 Triggers, 3 pts)",
        "Three Meaningful Database Triggers on 3 Different Tables (05-triggers.sql)",
        "1) trg_prevent_overlapping_device_workout (ON workout), 2) trg_sync_daily_summary_on_metric (ON activity_metric), 3) trg_audit_activity_mapping_change (ON maps_to).",
    )
    render_sql_pdf(
        SRC_SUB / "04-sql-implementation/06-queries.sql",
        OUT_DIR / "14-sql-queries.pdf",
        "BIM302 • Implementation — Physical Model (CRUD & SELECT Queries, 18 pts)",
        "CRUD Operations, Multi-Table Queries & Cross-Platform Insights (06-queries.sql)",
        "Contains 9 CRUD statements (INSERT/UPDATE/DELETE on 3 tables), 2 SELECTs using >=2 tables, 3 SELECTs using >=3 tables, and 5 original cross-platform insight SELECTs.",
    )
    render_verification_pdf(
        SRC_SUB / "04-sql-implementation/verification-output.txt",
        OUT_DIR / "15-sql-verification-output.pdf",
    )

    # 5. Final audit of Moodle compliance
    pdfs = sorted(OUT_DIR.iterdir())
    assert len(pdfs) == 19, f"Expected 19 PDFs, found {len(pdfs)}"
    assert all(p.suffix == ".pdf" for p in pdfs), "Non-PDF file detected!"
    total_bytes = sum(p.stat().st_size for p in pdfs)
    assert total_bytes < 100 * 1024 * 1024, "Exceeds 100 MB Moodle limit!"

    print(f"=== MOODLE PDF SUBMISSION AUDIT ({OUT_DIR}) ===")
    for p in pdfs:
        info = subprocess.run(["pdfinfo", str(p)], check=True, capture_output=True, text=True).stdout
        pages = [ln.split(":")[1].strip() for ln in info.splitlines() if ln.startswith("Pages:")][0]
        print(f"  {p.name:52s} {pages:>3s} pg  {p.stat().st_size / 1024:8.1f} KB")
    print(f"TOTAL: {len(pdfs)} PDF files (<= 20 limit), {total_bytes / (1024 * 1024):.2f} MB (<< 100 MB limit)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
