# Google Docs Markdown Import & Dual-Note Playbook

Use this workflow when cleaning raw Google Docs `.md` exports (single-course or multi-tab combined exports with `[imageN]: <data:image/...;base64,...>` tails) or generating paired study + reference notes in `notes/10-courses/`. Always follow `references/dual-note-style.md` for voice, formatting, and language rules.

## Phase 1 — Inspect & Split (Zero-Context Survey)

1. Run the deterministic inspector before reading large exports:
   ```bash
   python3 scripts/notes/gdocs_md_to_obsidian.py inspect "<export.md>"
   ```
2. Check whether the export covers one course or multiple courses (use the printed `H1/H2` line numbers to determine `--start-line` / `--end-line` per course).
3. Inspect any `broken_table_rows`, `escaped_fences`, or `setext_traps` reported.

## Phase 2 — Deterministic Import to `<slug>.md` (Kendi Yazım)

Run `import` once per course so base64 payloads become real image files under `notes/assets/<slug>/` with relative links (`![](../assets/...)`):

```bash
python3 scripts/notes/gdocs_md_to_obsidian.py import "<export.md>" \
  --out "notes/10-courses/<slug>.md" \
  --course "<Course Name>" \
  --start-line <A> --end-line <B> \
  --default-lang <c|sql|csharp>
```

**Post-import checks (Hafif Temizlik ONLY):**
- Preserve the user's own `→` / `=` shorthand, short lines, mental flow, and original language (EN/TR mix allowed). Do **not** rewrite into formal textbook prose.
- If the target note in `notes/10-courses/` already existed with curated reference links (e.g., subnetting tools), preserve that content at the end.
- Manually join any multi-line broken table rows, fix obvious typos, or remove mid-line paste artifacts flagged by `inspect`.
- Ensure YAML matches `notes/views/courses.base` (`type: lecture`, `course`, `week`, `status`, `updated`).

## Phase 3 — Hygiene & Duplicate Audit

1. Run both deterministic checks:
   ```bash
   python3 scripts/notes/gdocs_md_to_obsidian.py audit notes/10-courses/
   python3 scripts/notes/vault_doctor.py --lychee
   ```
2. **Untouched-note rule:** When the user asks only to audit existing notes without rewriting them, apply **only pure-syntax fixes** (leading-space headings, escaped `\~`, broken fences) and report conceptual/acronym typos without altering wording.

## Phase 4 — Quick-Lookup Reference (`<slug>-ref.md`, Dual-Note Pair)

When the user asks for a cleaned/searchable reference note alongside their personal note (never overwrite `<slug>.md`):

1. **Create Sibling Reference:** Write `notes/10-courses/<slug>-ref.md` with frontmatter `type: lecture-ref`, `course`, `week`, `status`, `updated` so `notes/views/courses.base` lists it cleanly under **Quick References** without duplicating `<slug>.md`.
2. **Cross-Link Both Files:**
   - Top of `<slug>.md`: `> Referans: [Hızlı Arama Referansı](./<slug>-ref.md)` (or English equivalent).
   - Top of `<slug>-ref.md`: `> Kendi notum: [Çalışma Notu](./<slug>.md)` (or English equivalent).
3. **Lookup-Optimized Structure (Not Textbook Bloat):**
   - Use the **course language** (English for university CS courses; Turkish for Turkish trainings).
   - Add a clean clickable TOC and predictable `##` / `###` headings.
   - Expand acronyms on first mention (`SRS (Software Requirements Specification)`) for Omnisearch / `Ctrl+F`.
   - Consolidate scattered lists into compact comparison tables (`X vs Y`, layers, rules) and keep bullets to 1–2 crisp lines.
   - Reuse 100% of relevant diagram links (`![](../assets/<slug>/...)`) without copying image files.
   - Add a concise **Mini Cheat Sheet** table at the end only when high-confusion pairs exist.
4. **Verify:** Re-run `python3 scripts/notes/gdocs_md_to_obsidian.py audit` on both `<slug>.md` and `<slug>-ref.md`, plus `python3 scripts/notes/vault_doctor.py --lychee`, confirming 0 errors, valid TOC anchors, and valid image links.
