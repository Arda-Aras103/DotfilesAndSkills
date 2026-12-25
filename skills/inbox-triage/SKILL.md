---
name: inbox-triage
description: Triages dropped videos, screenshots, repos, links, and notes/00-inbox.md against profile/prefs, routing keepers and cleaning clutter (inbox, ekran goruntusu, link incele).
user-invocable: true
metadata:
  type: workflow
  version: "1.5"
---

# Inbox Triage & Media Routing

Reviews dropped videos, root PNGs, links, and `notes/00-inbox.md` with Keep/Skip verdicts, routes keepers, hides skipped listings, and cleans processed clutter.

## Workflow

1. **Discover & Free Pre-Triage:** Run `python3 ./.agents/skills/inbox-triage/scripts/scan_inbox.py` and pre-score public pasted captures in `notes/00-inbox.md` with `scripts/agent/decision_triage.py --preset inbox --batch --file notes/00-inbox.md --json` (uses Free Tier `gemini-decision-2`, 0 output tokens, auto-scrubs PII; use `--preset opportunity` for pasted listings) before deep-reading raw web clutter. Read `profile.md` + `context/prefs-and-decisions.md`.
2. **Inspect (Read-Only):** Read full `.srt` captions (if missing, offer `media` Mode 4 `transcribe`; for 60m+ streams prefer `download.sh --subs-only`), view root PNGs with `read_file`, and verify links (`defuddle parse "<URL>" --md` → `browser` / `media/scripts/archive.sh`). For ad-hoc YouTube URL(s) requested as SRT-only (`sadece srt çek`), pull subs via `yt-dlp --skip-download --write-subs --write-auto-subs --sub-langs "tr,en" --convert-subs srt` into `<artifact-dir>/scratch/yt_subs/` (skip `~/videos/`), deduplicate to plain text, and summarize. Pre-check opportunity URLs via `python3 scripts/career/career_board_check.py is-blocked "<URL>"`.
3. **Propose First:** Output categorized Turkish verdict tables (`İzle / Hızlı Göz At / Özet Yeter`; `Kur / Backlog / Geç`; `Başvur / Shaky / Geç`) with `file://` links; wait for approval before edits/deletes.
4. **Route, Hide, Sync & Clean:**
   - Route keepers: `applications.md` (`career-hub`), shared-safe `career.md` (no `APP-XX`/`TGT-XX`), `backlog.md`, video summaries (`notes/60-clippings/YYYY-MM-DD-video-ozetleri.md`), study material (`study`), or `.agents/skills/`.
   - Hide confirmed `Geç` opportunity URLs via `python3 scripts/career/hide-opportunity.py add "<URL>"`.
   - Sync updated `notes/30-reports/` → Drive `Kariyer` (`1PT7W7XMvcogFgTLd_txe-LqC9GbmXXJ7`), and `Ortak Kariyer` (`1_d1f8PxF9xwJ6hfu8H5gAJ4o-8wg-q8m`) ONLY if `career.md` changed.
   - Clear `notes/00-inbox.md` below `<!-- Yakalama -->`, delete confirmed processed PNGs/videos and any `scratch/yt_subs/` temp files, verify via `ls -la` + `sha256sum`.

## Constraints

- Never bypass login/anti-bot gates (`Doğrulanamadı / Geç`).
- Never delete unapproved files or overwrite diverged `notes/30-reports/` without `sha256sum`. Zero PII in shared outputs.
