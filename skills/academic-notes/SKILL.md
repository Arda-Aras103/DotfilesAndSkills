---
name: academic-notes
description: Turns arXiv papers, PDFs, transcripts, and Markdown notes into Obsidian notes, .base views, .canvas maps, TextFold digests, or Summary + Cheat Sheet + Infographic packs with NotebookLM sync. Triggers include arxiv, paper ozetle, makale incele, kurs not, obsidian not, base view, canvas, lecture paste, ozetler misin, textfold, cheat sheet, infografik, calisma paketi, transkript ozet, notebooklm sync.
user-invocable: true
metadata:
  type: workflow
  version: "1.6"
---

# Academic Notes & Obsidian Vault

Builds structured study notes, papers, study packs, native `.base` views, and `.canvas` maps in plugin-free `notes/`, with optional NotebookLM Google Docs sync.

## Modes

- **Mode 1 — Paper Digest:** `arxiv.org`/DOI/title/PDF → 4-section card or 5-level TextFold.
- **Mode 2 — Course Notes & Vault Views:** Transcripts (including `media-web-archiver` Mode 4 `transcribe`) → `notes/10-courses/<course>/<topic>.md`, `.base` views, or `.canvas` maps.
- **Mode 3 — Study Pack:** Transcripts/`.md` notes → Summary + Cheat Sheet + Mermaid/HTML Infographic.

## Workflow

Read `references/obsidian-vault-guide.md` for Obsidian syntax, `.base` (`note.` prefix, Duration `.days`), `.canvas` JSON rules, and NotebookLM Drive sync.

1. **Extract:** Web pages use `defuddle parse "<URL>" --md` → empty SPA: `browser` subagent / `archive.sh`. Strip timestamps/fillers, keeping all technical facts.
2. **Mode 1:** Save to `notes/20-engineering/papers/<slug>.md` with YAML (`type: paper`, `domain`, `year`, `status`, `arxiv`, `code`, `updated`).
3. **Mode 2:** One topic = one page (`notes/10-courses/<course>/<topic>.md`); merge under `##`; YAML (`type: lecture`, `course`, `week`, `status`, `updated`); use relative links `[Topic](./topic.md)` (wikilinks only if asked).
4. **Mode 3:** Emit aligned **Özet**, **Cheat Sheet** (tables/formulas/edge cases), and **İnfografik** (Mermaid default; Tokyo Night HTML/SVG on request).
5. **NotebookLM Sync:** Follow `references/obsidian-vault-guide.md` §4 (`gdrive` + `gdocs mutate import-md --update`).

## Output & Constraints

- **Mode 1:** `1. Problem Tanımı`, `2. Önerilen Yöntem & Mimari`, `3. Deneysel Sonuçlar & Benchmark`, `4. Sınırlılıklar & Pratik Çıkarım` (TextFold: `Map` → `Takeaway` → `Key` → `Brief` → `Full`).
- **Mode 2/3:** Write to `notes/...`; reply with clickable `file://` (and Doc) links.
- Never invent metrics, facts, or code links (`Veri bulunamadı`). One paper = one card; one topic = one page.
