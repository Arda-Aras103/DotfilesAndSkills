#!/usr/bin/env python3
"""
BIM302 — Unified Report PDF Builder.
Renders all 4 BIM302 reports (Google Health Connect, Polar Flow, Strava, and
Integrated Design Report) using one identical layout, typography, and color palette.

Usage:
    python3 scripts/build_bim302_pdfs.py
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path
import markdown

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_logical_model_svgs as lm_svgs

ROOT = Path(__file__).resolve().parent.parent / "projects" / "coursework"
CHROME = "/usr/bin/google-chrome"

UNIFIED_CSS = """
@page {
  size: A4;
  margin: 14mm 14mm 16mm 14mm;
}
* { box-sizing: border-box; }
body {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Noto Sans", Helvetica, Arial, sans-serif;
  font-size: 9.7pt;
  line-height: 1.48;
  color: #1f2937;
  margin: 0;
  padding: 0;
}
.doc-eyebrow {
  font-size: 8pt;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: #1d4ed8;
  margin: 0 0 4px 0;
}
h1 {
  font-size: 17.5pt;
  font-weight: 700;
  color: #0f172a;
  border-bottom: 2.5px solid #1d4ed8;
  padding-bottom: 7px;
  margin: 0 0 12px 0;
  letter-spacing: -0.01em;
}
h2 {
  font-size: 12.8pt;
  font-weight: 700;
  color: #1e3a8a;
  border-bottom: 1.5px solid #cbd5e1;
  padding-bottom: 4px;
  margin: 18px 0 9px 0;
  page-break-after: avoid;
}
h3 {
  font-size: 10.7pt;
  font-weight: 700;
  color: #1d4ed8;
  margin: 13px 0 5px 0;
  page-break-after: avoid;
}
h4 {
  font-size: 9.7pt;
  font-weight: 700;
  color: #334155;
  margin: 10px 0 4px 0;
  page-break-after: avoid;
}
p, li {
  margin: 3px 0 6px 0;
}
ul, ol {
  padding-left: 20px;
  margin: 4px 0 8px 0;
}
blockquote {
  margin: 8px 0 14px 0;
  padding: 9px 13px;
  background: #eff6ff;
  border-left: 4px solid #1d4ed8;
  color: #1e293b;
  border-radius: 0 6px 6px 0;
  font-size: 9pt;
  line-height: 1.45;
}
blockquote p {
  margin: 0;
}
code {
  font-family: "JetBrains Mono", "Fira Code", "DejaVu Sans Mono", monospace;
  font-size: 8.1pt;
  background: #f1f5f9;
  border: 1px solid #e2e8f0;
  padding: 0.5px 3.5px;
  border-radius: 3px;
  color: #0f172a;
  overflow-wrap: break-word;
}
th code {
  background: rgba(255, 255, 255, 0.16);
  border: 1px solid rgba(255, 255, 255, 0.28);
  color: #ffffff;
}
table {
  width: 100%;
  border-collapse: collapse;
  margin: 8px 0 13px 0;
  font-size: 8.4pt;
  line-height: 1.38;
}
thead {
  display: table-header-group;
}
tr {
  page-break-inside: avoid;
}
th {
  background: #1e3a8a;
  color: #ffffff;
  font-weight: 600;
  text-align: left;
  padding: 6px 8px;
  border: 1px solid #1e3a8a;
}
td {
  padding: 5.5px 8px;
  border: 1px solid #cbd5e1;
  vertical-align: top;
  overflow-wrap: break-word;
}
td:first-child {
  min-width: 112px;
}
td:first-child strong code {
  white-space: nowrap;
}
tbody tr:nth-child(even) {
  background: #f8fafc;
}
hr {
  border: none;
  border-top: 1px solid #e2e8f0;
  margin: 13px 0;
}
a {
  color: #1d4ed8;
  text-decoration: none;
  word-break: break-all;
}
.page-break {
  page-break-before: always;
}
.svg-wrap {
  margin: 6px 0 14px 0;
  page-break-inside: avoid;
}
"""

REPORTS = [
    {
        "title": "Google Health Connect — Platform Analysis (BIM302)",
        "eyebrow": "BIM302 • Platform Analysis Report (1 of 3)",
        "sources": [ROOT / "bim302-health-connect/health-connect-analysis.md"],
        "pdf": ROOT / "bim302-health-connect/health-connect-analysis.pdf",
    },
    {
        "title": "Polar Flow (AccessLink API v3) — Platform Analysis (BIM302)",
        "eyebrow": "BIM302 • Platform Analysis Report (2 of 3)",
        "sources": [ROOT / "bim302-polar-flow/polar-flow-analysis.md"],
        "pdf": ROOT / "bim302-polar-flow/polar-flow-analysis.pdf",
    },
    {
        "title": "Strava (API v3) — Platform Analysis (BIM302)",
        "eyebrow": "BIM302 • Platform Analysis Report (3 of 3)",
        "sources": [ROOT / "bim302-strava/strava-analysis.md"],
        "pdf": ROOT / "bim302-strava/strava-analysis.pdf",
    },
    {
        "title": "BIM302 — Integrated Conceptual Model & Integration Approach",
        "eyebrow": "BIM302 • Design — Integrated Conceptual Model (23 pts)",
        "sources": [
            ROOT / "bim302-integrated/01-integration-approach.md",
        ],
        "pdf": ROOT / "bim302-integrated/integrated-design-report.pdf",
    },
    {
        "title": "BIM302 — Logical Relational Model & Step-by-Step Mapping",
        "eyebrow": "BIM302 • Design — Logical Model (18 pts)",
        "header_md": (
            "# Logical Relational Model & Step-by-Step EER Mapping\n\n"
            "> **Course:** BIM302 — Introduction to Databases (Digital Health and Fitness Data Integration)  \n"
            "> **Source Conceptual Model:** `integrated-eer.drawio` (Google Health Connect + Polar Flow + Strava)  \n"
            "> **Physical DDL Target:** `03-schema.sql` (45 SQLite 3 tables — 44 conceptual relations + 1 trigger audit log)  \n"
            "> **Methodology:** Elmasri–Navathe 9-Step EER-to-Relational Mapping with visual relational schema diagrams per step and 1NF → 2NF → 3NF / BCNF proof.\n\n---\n"
        ),
        "sources": [
            ROOT / "bim302-integrated/02-logical-model.md",
        ],
        "pdf": ROOT / "bim302-integrated/logical-model.pdf",
    },
]


def inject_svgs(html_str: str, svgs: dict[str, str]) -> str:
    html_str = html_str.replace("<p>{{SVG_LEGEND}}</p>", svgs["legend"])
    html_str = html_str.replace("{{SVG_LEGEND}}", svgs["legend"])
    for key in [f"step{i}" for i in range(1, 10)] + ["nf1", "nf2", "nf3", "bcnf"]:
        token = f"{{{{SVG_{key.upper()}}}}}"
        wrapped = f'<div class="svg-wrap">{svgs[key]}</div>'
        html_str = html_str.replace(f"<p>{token}</p>", wrapped)
        html_str = html_str.replace(token, wrapped)
    return html_str


def render_pdf(title: str, eyebrow: str, sources: list[Path], pdf_out: Path, svgs: dict[str, str], header_md: str = "") -> None:
    md_blocks = [src.read_text(encoding="utf-8") for src in sources]
    if header_md:
        # Standalone logical-model.pdf promotes Part 3 subsections cleanly under its own H1 header
        md_blocks[0] = (
            header_md
            + md_blocks[0]
            .replace("## Part 3: Logical Relational Model & Normalization\n\n### 3.1 ", "## 1. ")
            .replace("### 3.2 ", "## 2. ")
            .replace("### 3.3 ", "## 3. ")
        )
    html_parts = [
        inject_svgs(markdown.markdown(block, extensions=["tables", "fenced_code", "sane_lists"]), svgs)
        for block in md_blocks
    ]
    body = '\n<div class="page-break"></div>\n'.join(html_parts)
    full_html = (
        f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        f"<title>{title}</title><style>{UNIFIED_CSS}</style></head><body>"
        f'<div class="doc-eyebrow">{eyebrow}</div>'
        f"{body}</body></html>"
    )
    with tempfile.TemporaryDirectory() as tmp:
        html_file = Path(tmp) / "report.html"
        html_file.write_text(full_html, encoding="utf-8")
        subprocess.run(
            [
                CHROME,
                "--headless=new",
                "--disable-gpu",
                "--no-pdf-header-footer",
                f"--print-to-pdf={pdf_out}",
                f"file://{html_file}",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
    print(f"[OK] {pdf_out.relative_to(ROOT)} ({pdf_out.stat().st_size:,} bytes)")


def main() -> int:
    svgs = lm_svgs.generate_all_svgs()
    for r in REPORTS:
        render_pdf(r["title"], r["eyebrow"], r["sources"], r["pdf"], svgs, r.get("header_md", ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
