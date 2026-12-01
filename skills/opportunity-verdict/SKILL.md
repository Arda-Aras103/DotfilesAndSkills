---
name: opportunity-verdict
description: Evaluates specific job, internship, program, scholarship, hackathon, and Luma tech event listings against user profile with apply or skip verdicts and 100-point Fit Score cards. Triggers include basvurayim mi, firsat, ilan bak, burs tara, haftalik burs, KYK disi burs, hackathon, Unstop, Kaggle, Devfolio, TAIKAI, Cerebral Valley, luma etkinlik, worth maybe skip, fit score.
user-invocable: true
metadata:
  type: workflow
  version: "4.4"
---

# Opportunity Verdict

Evaluates specific opportunities (jobs, internships, programs, scholarships, or hackathons) against `profile.md`.

## When & Modes

- **Mode 1 — Listing / Scholarship Verdict:** Link, screenshot, or name asking `başvurayım mı`, `ilan bak`, or scholarship checks (`burs tara`, `KYK dışı burs`).
- **Mode 2 — Selective Hackathon Radar:** Requests for scored hackathons/competitions (`Worth / Maybe / Skip`, `Fit Score`).

## Workflow

Read `profile.md` and `references/sources-and-rubric.md` first.

### Mode 1 — Listing & Scholarship Verdicts
1. Verify eligibility, deadline, pay/amount, and overlap on the **official** domain (`defuddle parse "<URL>" --md` → `browser` subagent / `media-web-archiver/scripts/archive.sh` for SPAs).
2. Apply hard filters (graduation year, location, major, explicit official restrictions); note light calendar overlap without auto-skipping.
3. Write `reports/scholarships.md` only if the user explicitly asks for a saved board.
4. **Browser Hiding:** On a `❌ Skip` listing URL (or hide request), run `python3 scripts/hide-opportunity.py add "<URL>"` (or `add-text "<domain>" "<title>"` for SPAs). Note permanently ineligible families for `reports/career.md` `## Uymaz, tekrar yazma`.

### Mode 2 — Selective Hackathon Radar
1. Search sources in `references/sources-and-rubric.md`, open official pages, apply hard filters, and score out of `100`.
2. Sort descending; return only `Worth` or `Maybe` cards (or `No worthwhile opportunities found.`).

## Output

Use the exact Mode 1 / Mode 2 templates in `references/sources-and-rubric.md` (match user language; keep Mode 2 card labels verbatim).

## Constraints

- Never infer eligibility from title alone; never invent deadlines, amounts (`aciklanmamis`), pay (`unclear`), or prizes (`Veri bulunamadı`).
- Do not emit `Skip` cards in Mode 2.
- Base portfolio claims strictly on shipped work in `profile.md`.
