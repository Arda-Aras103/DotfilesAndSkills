# Google Docs Markdown Import & Study-Guide Playbook

Use this workflow when cleaning raw Google Docs `.md` exports (single-course or multi-tab combined exports with `[imageN]: <data:image/...;base64,...>` tails) or turning raw vault notes into exam-ready study guides.

## Phase 1 — Inspect & Split (Zero-Context Survey)

1. Run the deterministic inspector before reading large exports:
   ```bash
   python3 scripts/notes/gdocs_md_to_obsidian.py inspect "<export.md>"
   ```
2. Check whether the export covers one course or multiple courses (use the printed `H1/H2` line numbers to determine `--start-line` / `--end-line` per course).
3. Inspect any `broken_table_rows`, `escaped_fences`, or `setext_traps` reported.

## Phase 2 — Deterministic Import to `notes/10-courses/`

Run `import` once per course so base64 payloads become real image files under `notes/assets/<course-slug>/` with relative links (`![](../assets/...)`):

```bash
python3 scripts/notes/gdocs_md_to_obsidian.py import "<export.md>" \
  --out "notes/10-courses/<Course>.md" \
  --course "<Course Name>" \
  --start-line <A> --end-line <B> \
  --default-lang <c|sql|csharp>
```

**Post-import checks on raw text:**
- If the target note in `notes/10-courses/` already existed with curated reference links (e.g., subnetting tools), preserve that content under `## Araçlar ve Hızlı Referanslar`.
- Manually join any multi-line broken table rows or remove mid-line paste artifacts (such as duplicated bullet blocks) flagged by `inspect`.
- Ensure YAML matches `notes/views/courses.base` (`type: lecture`, `course`, `week`, `status`, `updated`).

## Phase 3 — Hygiene & Duplicate Audit

1. Run both deterministic checks:
   ```bash
   python3 scripts/notes/gdocs_md_to_obsidian.py audit notes/10-courses/
   python3 scripts/notes/vault_doctor.py
   ```
2. **Untouched-note rule:** When the user asks only to check existing course notes for duplicates or errors without rewriting them, apply **only pure-syntax fixes** (leading-space headings, escaped `\~`, broken fences) and report conceptual/acronym typos in prose without altering the user's wording.

## Phase 4 — Study-Guide Rewrite (On Explicit Request)

Only when the user asks to deeply reorganize, deduplicate, and rewrite a course note for comprehension/exam prep:

1. **Mandatory Backup:** Copy `notes/10-courses/<Course>.md` to `notes/10-courses/<Course>-yedek.md` and set its frontmatter to `type: lecture-backup` and `status: archive` so `notes/views/courses.base` stays free of duplicate rows. Link it at the top of the main note with a `> [!note] Yedek Kopya` callout.
2. **Pedagogical Rewrite:**
   - Add a top-level **Big-Picture Mermaid Flowchart** (`flowchart TD`, quote labels with `()`/`[]`, no HTML tags) connecting the full semester flow.
   - Write clear Turkish explanations while keeping every English exam keyword in bold/parentheses.
   - Preserve 100% of extracted diagram links (`![](../assets/...)`) in their exact conceptual positions.
   - Merge scattered rule catalogs, role tables, and overlapping steps into consolidated comparison tables; place long worked scenarios inside collapsible `> [!example]-` callouts.
   - End with a **Mini Cheat Sheet** table of high-confusion concept pairs.
3. **Verify:** Re-run `python3 scripts/notes/gdocs_md_to_obsidian.py audit` on both `<Course>.md` and `<Course>-yedek.md` to confirm 0 errors, balanced code/mermaid blocks, valid TOC anchors, and 100% valid image links.
