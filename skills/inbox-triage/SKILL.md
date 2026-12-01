---
name: inbox-triage
description: Triages dropped videos, screenshots, repos, links, and notes/00-inbox.md against user profile and prefs, routes keepers to reports or notes, hides skipped listings, and cleans clutter. Triggers include videolari yorumla, videoya bak, fotolara bak, ekran goruntusu incele, inbox temizle, inbox.md bak, toplu incele, neleri alabiliriz, linkleri yorumla.
user-invocable: true
metadata:
  type: workflow
  version: "1.2"
---

# Inbox Triage & Media Routing

Reviews dropped videos, root PNGs, links, and `notes/00-inbox.md` with Keep/Skip verdicts, routes keepers, hides skipped listings, and cleans processed clutter.

## When

Triaging dropped YouTube video dirs, root PNGs, repo/social links, or `notes/00-inbox.md`.

## Workflow

1. **Discover:** Run `python3 ./.agents/skills/inbox-triage/scripts/scan_inbox.py`; read `profile.md` + `context/prefs-and-decisions.md`.
2. **Inspect (Read-Only):** Read full `.srt` captions (if missing, offer `media-web-archiver` Mode 4 `transcribe`), view root PNGs with `read_file`, and verify links (`defuddle parse "<URL>" --md` → `browser` subagent / `archive.sh`). Pre-check opportunity URLs via `python3 scripts/career_board_check.py is-blocked "<URL>"`.
3. **Propose First:** Output categorized verdicts and destinations; wait for confirmation unless edits/cleanup were already approved.
4. **Route, Hide, Sync & Clean:**
   - Route keepers: `applications.md` (`application-tracker`), shared-safe `career.md` (no `APP-XX`/`TGT-XX`), `backlog.md`, study material (`academic-notes`), rules (`.agents/skills/`).
   - Hide confirmed `Geç` opportunity URLs via `python3 scripts/hide-opportunity.py add "<URL>"`.
   - Sync updated `reports/` → `notes/30-reports/` + Drive `Kariyer` (`1PT7W7XMvcogFgTLd_txe-LqC9GbmXXJ7`), and `Ortak Kariyer` (`1_d1f8PxF9xwJ6hfu8H5gAJ4o-8wg-q8m`) ONLY if `career.md` changed.
   - Clear `notes/00-inbox.md` below `<!-- Yakalama -->`, delete confirmed processed PNGs/videos, verify via `ls -la` + `sha256sum`.

## Output

Turkish verdict tables (`İzle / Hızlı Göz At / Özet Yeter`; `Kur / Backlog / Geç`; `Başvur / Shaky / Geç`) with `file://` links + cleanup offer.

## Constraints

- Never bypass login/anti-bot gates (`Doğrulanamadı / Geç`).
- Never delete unapproved files or overwrite diverged `notes/30-reports/` without `sha256sum`. Zero PII in shared outputs.
