---
name: application-tracker
description: Manages applications in reports/applications.md, researches 4-track internships, runs CV and ATS matching, and coaches career strategy. Triggers include basvuru takip, staj takip, staj oner, basvurdum, mulakat geldi, oa geldi, red geldi, teklif aldim, applications.md, cv eslestir, ats kontrol, ilana uygunluk, ats score, tutor ol, kararimi sorgula, portfolio.
user-invocable: true
metadata:
  type: workflow
  version: "2.4"
---

# Application Tracker & Career Prep

Manages `reports/applications.md`, researches 4-track internships, runs CV/ATS matching, and coaches career decisions.

## When & Modes

- **Mode 1 — Pipeline & 4-Track Discovery:** Log/update `APP-XX`/`TGT-XX`, stats/deadlines, or research internships.
- **Mode 2 — CV & ATS Matching:** Score alignment, keyword gaps, eligibility risks, and tailored bullets.
- **Mode 3 — Career Coach:** `tutor ol`, `kararimi sorgula`, or portfolio positioning.

## Workflow

Read `profile.md` (SSOT) and `references/tracks-and-schema.md`.

### Mode 1 — Pipeline & Discovery
1. Read `reports/applications.md`.
2. **Research:** Search the 4 tracks in `references/tracks-and-schema.md`, verify on official domains (`defuddle parse "<URL>" --md` → `browser` subagent / `archive.sh`), pick proof projects, add as `🎯 Hedef` (`TGT-XX`).
3. **Log & Sync:** Promote `TGT` → `APP`; sync stats, `Yaklaşan Tarihler`, table, and notes with official links. Mirror `reports/` → `notes/30-reports/` and update `applications.md` in place ONLY in Drive `Kariyer` (`1PT7W7XMvcogFgTLd_txe-LqC9GbmXXJ7`).

### Mode 2 — CV & ATS Matching
1. Flag disqualifiers (graduation, location, visa) as **ELENME RİSKİ**.
2. Output ATS `%XX`, matched/missing/substitutable keywords, 2–3 tailored bullets, and 1–2 interview topics.

### Mode 3 — Career Coach
1. Challenge decisions directly; flag `profile.md` clashes; write English copy from shipped work only.
2. Hand off technical repo/README/CI/security audits to `repo-inspector` (Mode 2).

## Output

- **Mode 1:** Synced `reports/applications.md` + Drive `Kariyer` link + short chat summary.
- **Mode 2:** `# ATS & CV Eşleştirme Raporu: [Pozisyon / Şirket]`.
- **Mode 3:** Plain coaching (no buzzwords, no verdict marks).

## Constraints

- Never invent entries, dates, scores, or skills (`belirsiz`/`—`); never edit CV PDFs unless asked.
- Never upload `applications.md` to shared `Ortak Kariyer`. Every Mode 1 entry needs a verified official URL.
