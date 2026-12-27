# Dual-Note System & Personal Note Style (`notes/10-courses/`)

Course and study notes use a **two-file model** side by side under `notes/10-courses/` (or the relevant topic folder) so both notes share identical relative image paths (`../assets/<slug>/...`):

| File | Frontmatter `type` | Purpose | Language | Editing Boundary |
| :--- | :--- | :--- | :--- | :--- |
| `<slug>.md` | `lecture` | **Kendi Yazım (Öğrenme & Tekrar):** Active studying, mental flow, exam review | **Source-faithful** (keep user's EN/TR mix as written) | **Hafif Temizlik ONLY** — preserve voice & shorthand |
| `<slug>-ref.md` | `lecture-ref` | **Hızlı Arama Referansı (Lookup):** Fast search via Omnisearch / `Ctrl+F`, comparisons, acronyms | **Course language** (university CS → EN; Turkish courses → TR) | Clean, structured, scannable lookup (still concise, not textbook bloat) |

Cross-link both files right under the H1 heading whenever a pair exists:
- Top of `<slug>.md`: `> Referans: [Hızlı Arama Referansı](./<slug>-ref.md)` (or `> Reference: [Quick Reference](./<slug>-ref.md)`)
- Top of `<slug>-ref.md`: `> Kendi notum: [Çalışma Notu](./<slug>.md)` (or `> Study note: [Personal Notes](./<slug>.md)`)

---

## 1. `<slug>.md` — Kendi Yazım (Hafif Temizlik Contract)

The user writes fast, high-signal, shorthand notes (`→`, `=`, `<->`, compact lines, brief indents). **Do not turn this into a textbook.**

### Preserve (DO)
- Keep `→`, `=`, `<->`, short punchy single-line notes, and natural indentation.
- Keep the user's exact wording, examples, analogies, abbreviations, and EN/TR language mix.
- Keep every image link (`![](../assets/<slug>/...)`) in its exact original flow.
- Keep existing quick tables if the user already has them.

### Light Cleanup Only (ALLOWED)
- Add/fix YAML frontmatter (`type: lecture`, `course`, `week`, `status`, `updated`).
- Fix broken Markdown syntax: escaped `\#`, `\_`, `\~`, `\`\`\` `, leading-space headings, broken table pipes, unclosed code fences, Setext `---` traps.
- Normalize heading levels (`##`, `###`) cleanly without renaming the user's section titles unnecessarily; add a concise TOC if the file is long.
- Fix obvious spelling typos that do not change meaning or tone.
- Extract base64 images into `notes/assets/<slug>/` with relative links.

### Strictly Forbidden (DON'T)
- **Never** rewrite shorthand lines into formal textbook sentences or academic paragraphs.
- **Never** wrap the user's notes in rigid callout boxes (`> [!info]`, `> [!important]`, `> [!example]-`) unless the user already wrote them.
- **Never** force boilerplate templates (`## Özet`, `## Ana Kavramlar`, `## Sınav İpuçları`) onto raw notes.
- **Never** translate the user's Turkish lines to English or English lines to Turkish.
- **Never** delete informal reminders, personal shortcuts, or brief mental-model lines.

### Concrete Style Example (`<slug>.md`)

**Good (Preserves Arda's voice):**
```markdown
### Typical DBMS Functionality

Define data types → INT, DATE
Construct / Load to secondary storage → SSD, HDD (Migration)
Manipulating the DB
  Retrieval → SELECT
  Modification → INSERT, DELETE, UPDATE

Queries → Read-Only, does NOT modify STATE
Transactions → Modifies STATE, all or nothing (rollback if fails)
```

**Bad (Over-formatted rigid textbook style — DO NOT DO THIS in `<slug>.md`):**
```markdown
### Typical DBMS Functionality

A Database Management System (DBMS) provides several core capabilities for managing persistent data:

> [!info] Core Operations
> 1. **Data Definition:** Specifying data types such as `INT` and `DATE`.
> 2. **Database Manipulation:** Executing read-only queries (`SELECT`) versus stateful transactions...
```

---

## 2. `<slug>-ref.md` — Hızlı Arama Referansı (Lookup Contract)

Designed for **finding a concept in 3 seconds** via Obsidian Omnisearch, `Ctrl+F`, or TOC — NOT for reading like a verbose textbook chapter.

### Structure & Style
- **Frontmatter:** `type: lecture-ref`, `course`, `week`, `status` (`active` | `exam-ready`), `updated` (`YYYY-MM-DD`).
- **Scannable Hierarchy:** Clear, predictable `##` / `###` headings + clickable TOC at the top.
- **Search-Friendly Terms:** Include both acronym and full expansion on first mention (e.g., `OLTP (Online Transaction Processing)`, `SRS (Software Requirements Specification)`) so searches hit either form.
- **Compact Tables Over Walls of Text:** Use tight tables for `X vs Y` comparisons, layer hierarchies, trade-offs, and rule lists.
- **Tight Bullets:** Keep definitions to 1–2 crisp lines. Avoid filler prose and long introductory paragraphs.
- **Shared Diagrams:** Reuse the exact `![](../assets/<slug>/...)` links from `<slug>.md` at the matching sections (never duplicate image files).
- **Mini Lookup / Cheat Sheet (Optional at end):** High-confusion concept pairs or key formulas/commands when the topic has many look-alike terms.
- **Language:** Match the course/exam language (English for university CS courses; Turkish for Turkish trainings like AWS LimonCloud).

---

## 3. Default Routing Rules

1. **"Notumu .md yap / temizle / aktar"** (user didn't ask for a reference rewrite):
   - Produce/update `<slug>.md` with **Hafif Temizlik** only.
   - Briefly offer to generate `<slug>-ref.md` if they also want a searchable reference copy.
2. **"İkili not yap / hem kendi notum hem referans / düzeltilmiş kopya çıkar"**:
   - Keep/clean `<slug>.md` in the user's own voice (**Hafif Temizlik**).
   - Create/update `<slug>-ref.md` as the **Hızlı Arama Referansı**, cross-linked at the top of both files.
3. **"Şu notu referansa çevir / özet referans çıkar"** (existing `<slug>.md` already in vault):
   - Leave `<slug>.md` untouched (or only add the top cross-link); write the structured version to `<slug>-ref.md`.
4. **Never overwrite `<slug>.md`** with a rigid rewrite. `<slug>.md` always stays the user's own writing.
