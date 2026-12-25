---
name: career-hub
description: Job/internship pipeline, opportunity/scholarship/hackathon scan, CV/ATS match, and personal CRM in notes/30-reports/ (basvuru, ilan tara, basvurayim mi, burs, crm).
user-invocable: true
metadata:
  type: workflow
  version: "3.1"
---

# Career Hub (Applications, Opportunities & CRM)

Covers `notes/30-reports/applications.md`, `career.md`, and `network.md`.

## Modes
- **Mode 1 — Applications & CV/ATS:** Log/update `APP-XX`/`TGT-XX` (`references/tracks-and-schema.md`), ATS `%XX` + gap (`ELENME RİSKİ`), or career coaching (`tutor ol`).
- **Mode 2 — Opportunity Scan & Verdict:** Sweeps (`references/sources.md`), listing verdicts, or scored hackathons (`references/verdict-rubric.md`).
- **Mode 3 — Personal CRM (`network.md`):** Triage `T1`/`T2`/Skip, manage `NET-XX`, flag stale `T1` (`>90d`), draft outreach (`references/schema-and-triage.md`).

## Workflow
Read `profile.md` + the mode's `references/*.md` first.

1. **Mode 1:** Verify official URLs (`defuddle` → SPA: `browser` / `media/scripts/archive.sh`). Check CV PDF ATS text (`pdftotext -layout <CV.pdf> - | head -n 80`). Promote `TGT` → `APP` in `applications.md`; sync ONLY to private Drive `Kariyer` (`1PT7W7XMvcogFgTLd_txe-LqC9GbmXXJ7`).
2. **Mode 2:** Run `python3 scripts/career/career_board_check.py check` before/after edits. For bulk public candidate listings, pre-filter first via `python3 scripts/career/career_board_check.py prefilter` (checks `is-blocked` + Free Tier `gemini-decision-2` via `scripts/agent/decision_triage.py`, 0 output tokens). Skip blocked/ineligible/rejected; report `APP`/`TGT` overlaps **in chat only**. Update `career.md` (paid first, `YYYY-MM-DD`, expired → `## Kapalı`, prior → `## Arşiv`, keep `## Uymaz, tekrar yazma`) and sync to `Kariyer` + `Ortak Kariyer` (`1_d1f8PxF9xwJ6hfu8H5gAJ4o-8wg-q8m`). On `❌ Skip`, run `python3 scripts/career/hide-opportunity.py add "<URL>"`.
3. **Mode 3:** Exclude self, dedupe, classify `T1`/`T2`/Skip (approve bulk writes), update `NET-XX` + `Son güncelleme: YYYY-MM-DD` in `network.md`, sync only to `Kariyer`.

## Constraints
- **Privacy:** Never write `APP`/`TGT`, GPA, or submission statuses in `career.md`; never upload `applications.md`/`network.md` to `Ortak Kariyer`; never send PII to external workers.
- **No invention:** Missing fields → `belirsiz`/`—`/`Veri bulunamadı`. No verdict marks in `career.md`; never edit CV PDFs unless asked.
