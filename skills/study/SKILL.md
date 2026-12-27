---
name: study
description: Obsidian course/paper notes, dual-note formatting (own voice study note + quick-lookup reference), .base/.canvas maps, GDocs import, and university/İŞKUR attendance tracking (notumu md yap, not duzenle, ikili not, referans not, makale, ders notu, ozet, devamsizlik, iskur).
user-invocable: true
metadata:
  type: workflow
  version: "2.1"
---

# Study Hub (Obsidian Notes & Attendance)

Builds plugin-free Obsidian notes (`notes/`) using the **Dual-Note Model** (personal voice study note + fast-lookup reference note) and tracks university course absences + İŞKUR days (`notes/30-reports/attendance.md`).

## Modes

- **Mode 1 — Course, Raw-to-MD & Paper Notes (`notes/`):**
  - **Dual-Note Course Workflow:** Turn raw notes / GDocs `.md` / transcripts into:
    - `notes/10-courses/<slug>.md` (`type: lecture`) — **Kendi Yazım** (learning/review note, user's own `→`/`=` style and original language preserved, light Markdown cleanup only).
    - `notes/10-courses/<slug>-ref.md` (`type: lecture-ref`) — **Hızlı Arama Referansı** (cleaned, searchable reference with TOC, acronyms, and compact comparison tables in the course language).
  - **Papers & Maps:** arXiv/DOI/PDF cards (`notes/20-engineering/papers/<slug>.md`), `.base` views, `.canvas` maps, and NotebookLM sync.
- **Mode 2 — Attendance & İŞKUR (`notes/30-reports/attendance.md`):** Add courses, log/undo absences (`yok yazildim`), or track İŞKUR worked/missed days (`iskur`).

## Workflow

### Mode 1 — Academic & Personal Notes
Read `references/dual-note-style.md` before creating/editing any course or raw-to-MD note; read `references/gdocs-course-import.md` for GDocs `.md` exports; read `references/obsidian-vault-guide.md` for `.base`/`.canvas`/NotebookLM sync.

1. **Extract:** URLs via `defuddle parse "<URL>" --md` (empty SPA → `browser`/`media/scripts/archive.sh`). For GDocs `.md`: `python3 scripts/notes/gdocs_md_to_obsidian.py inspect` → `import`.
2. **Personal Note (`<slug>.md`, `type: lecture`) — Default for raw/typed notes:**
   - Apply **Hafif Temizlik ONLY**: fix broken Markdown, headings, code fences, image links (`../assets/<slug>/...`), and obvious typos.
   - Preserve user's `→` / `=` shorthand, short lines, mental flow, and original language (EN/TR mix allowed). **Never** rewrite into formal textbook prose or force rigid callout/template blocks.
3. **Quick-Lookup Reference (`<slug>-ref.md`, `type: lecture-ref`) — On request or dual-note build:**
   - Create alongside `<slug>.md` (never overwrite `<slug>.md`) and cross-link both files at the top.
   - Use course language (university CS → EN; Turkish trainings → TR); optimize for Omnisearch/`Ctrl+F` with clear headings, TOC, expanded acronyms, compact comparison tables, and shared `../assets/<slug>/...` diagrams.
4. **Paper (`notes/20-engineering/papers/<slug>.md`):** YAML `type: paper, domain, year, status, arxiv, code, updated`; 4 sections (`1. Problem Tanımı`, `2. Önerilen Yöntem & Mimari`, `3. Deneysel Sonuçlar & Benchmark`, `4. Sınırlılıklar & Pratik Çıkarım`).
5. **Verify:** Run `python3 scripts/notes/gdocs_md_to_obsidian.py audit notes/10-courses/` and `python3 scripts/notes/vault_doctor.py --lychee` after structural edits.

### Mode 2 — Attendance & İŞKUR
1. Read `notes/30-reports/attendance.md` (init from `references/attendance-template.md` if missing).
2. Update `Ders Devamsızlık Özeti` + `Devamsızlık Geçmişi` (`YYYY-MM-DD`), keeping `## 💼 İŞKUR Takibi` strictly separate (never mix with course absences).
3. Set `Son güncelleme: YYYY-MM-DD`, and update `attendance.md` ONLY in private Drive `Kariyer` (`1PT7W7XMvcogFgTLd_txe-LqC9GbmXXJ7`).

## Constraints

- Never overwrite the user's personal `<slug>.md` note with a textbook-style rewrite; put structured reference versions in `<slug>-ref.md`.
- Never invent facts, links, courses, limits, or dates (`Veri bulunamadı`). Reply with clickable `file://` links.
- Never upload `attendance.md` to shared `Ortak Kariyer`; store all logs in `notes/30-reports/attendance.md`, never in this skill.
