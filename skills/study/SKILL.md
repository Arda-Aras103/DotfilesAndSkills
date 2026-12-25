---
name: study
description: Obsidian course/paper notes, .base/.canvas maps, GDocs import, study guides, and university/İŞKUR attendance tracking (makale, ders notu, ozet, devamsizlik, iskur).
user-invocable: true
metadata:
  type: workflow
  version: "2.0"
---

# Study Hub (Obsidian Notes & Attendance)

Builds plugin-free Obsidian notes (`notes/`) and tracks university course absences + İŞKUR days (`notes/30-reports/attendance.md`).

## Modes

- **Mode 1 — Papers & Courses (`notes/`):** arXiv/DOI/PDF cards (`notes/20-engineering/papers/<slug>.md`), transcripts → `notes/10-courses/<course>/<topic>.md`, `.base`/`.canvas`, study packs (Özet + Cheat Sheet + İnfografik), or GDocs `.md` import + study-guide rewrites.
- **Mode 2 — Attendance & İŞKUR (`notes/30-reports/attendance.md`):** Add courses, log/undo absences (`yok yazildim`), or track İŞKUR worked/missed days (`iskur`).

## Workflow

### Mode 1 — Academic Notes
Read `references/obsidian-vault-guide.md` (syntax, `.base`, `.canvas`, NotebookLM `§4`) or `references/gdocs-course-import.md` for GDocs `.md`.
1. **Extract:** URLs via `defuddle parse "<URL>" --md` (empty SPA → `browser`/`media/scripts/archive.sh`); strip fillers.
2. **Paper:** YAML `type: paper, domain, year, status, arxiv, code, updated`; 4 sections (`1. Problem Tanımı`, `2. Önerilen Yöntem & Mimari`, `3. Deneysel Sonuçlar & Benchmark`, `4. Sınırlılıklar & Pratik Çıkarım`).
3. **Course / Pack:** Merge under `##`; YAML `type: lecture, course, week, status, updated`; relative links `[Topic](./topic.md)`.
4. **GDocs `.md`:** `python3 scripts/notes/gdocs_md_to_obsidian.py inspect` → `import` → `audit` + `vault_doctor.py`. Back up `<Course>.md` to `<Course>-yedek.md` before rewrites.

### Mode 2 — Attendance & İŞKUR
1. Read `notes/30-reports/attendance.md` (init from `references/attendance-template.md` if missing).
2. Update `Ders Devamsızlık Özeti` + `Devamsızlık Geçmişi` (`YYYY-MM-DD`), keeping `## 💼 İŞKUR Takibi` strictly separate (never mix with course absences).
3. Set `Son güncelleme: YYYY-MM-DD`, and update `attendance.md` ONLY in private Drive `Kariyer` (`1PT7W7XMvcogFgTLd_txe-LqC9GbmXXJ7`).

## Constraints

- Never invent facts, links, courses, limits, or dates (`Veri bulunamadı`). Reply with clickable `file://` links.
- Never upload `attendance.md` to shared `Ortak Kariyer`; store all logs in `notes/30-reports/attendance.md`, never in this skill.
