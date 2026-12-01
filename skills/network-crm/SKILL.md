---
name: network-crm
description: Manages a lean personal CRM in reports/network.md, triages contact lists into Tier 1 or Tier 2 against profile.md, logs interactions, drafts outreach notes, and syncs to Obsidian and private Drive Kariyer folder. Triggers include crm, network.md, kisi ekle, baglanti ekle, network takip, kimleri cekebiliriz, listeden sec, iletisim guncelle, linkedin mesaji, referans kisi.
user-invocable: true
metadata:
  type: workflow
  version: "1.0"
---

# Personal Network & CRM

Maintains a lean, privacy-safe personal CRM in `reports/network.md`.

## When & Modes

- **Mode 1 — Triage:** Filter raw rosters, LMS/Slack profiles, or event lists into `T1` / `T2` / Skip against `profile.md`.
- **Mode 2 — Update:** Add `NET-XX` contacts, merge duplicates, attach Slack/LinkedIn/email links, or log `Son Temas` / `Sonraki Hamle`.
- **Mode 3 — Review & Outreach:** Show the table, flag stale `T1` (`>90d`), or draft brief LinkedIn/Slack/email notes.

## Workflow

Read `profile.md`, `reports/network.md` (init from `references/schema-and-triage.md` if missing), and `references/schema-and-triage.md`.

1. **Triage:** Exclude self, deduplicate names/dual emails, verify public titles via web search when helpful (never guess), classify `T1`/`T2`/Skip, and wait for approval before bulk writes.
2. **Update:** Assign next `NET-XX` or patch in place, retire filled slots, recalculate summary counts, and set `Son güncelleme: YYYY-MM-DD`.
3. **Sync:** Mirror `reports/network.md` → `notes/30-reports/network.md`. If Drive sync is requested, update ONLY in private Drive `Kariyer` (`1PT7W7XMvcogFgTLd_txe-LqC9GbmXXJ7`).

## Output

- **Mode 1:** Grouped `T1` / `T2` / Skip shortlist with 1-line leverage reasons.
- **Mode 2:** Synced `reports/network.md` + mirror + brief changelog (full table if asked).
- **Mode 3:** Current table or 1–2 copy-ready outreach sentences.

## Constraints

- Keep contact PII only in `reports/network.md`; never put contacts in skill files, public Git, shared `Ortak Kariyer`, or external workers (`opencode_run` / `copilot_subagent`).
- Never dump cold rosters unfiltered or invent emails, phones, titles, or URLs (`—` if unknown).
- Stay on one flat file until `25+` active contacts; hand off applications to `application-tracker`.
