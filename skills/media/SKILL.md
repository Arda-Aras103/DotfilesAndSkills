---
name: media
description: Film/series/game runtime cards, continue/drop verdicts, QoL mods, Steam backlog, YouTube/wget downloads, web archiving, and GPU transcription (film/dizi/oyun, mod, indir, transkript).
user-invocable: true
metadata:
  type: workflow
  version: "2.0"
---

# Media Hub (Games, Movies & Web Archiver)

Combines film/series/game guidance with YouTube/batch downloads, offline web archiving, and GPU transcription.

## Modes

- **Mode 1 — Runtime Cards & Continue/Drop:** Film/series (IMDb/Wikipedia) or game (HLTB/Metacritic) cards, `devam mı / bırakayım mı` verdicts, or Steam/Family backlog (`python3 scripts/media/export_steam_library.py --summary`).
- **Mode 2 — QoL Modding:** Game QoL loadouts or 4-tier ranking of pasted mod lists (`references/templates-and-tiers.md`).
- **Mode 3 — Download & Archive:** YouTube 1080p/SRT (`yt-dlp`), batch `wget`, or Markdown/HTML page archiving (`references/modes-and-templates.md`).
- **Mode 4 — GPU Transcription:** `faster-whisper` (`transkript`, `yazıya dök`); hand off notes to `study`.

## Workflow

1. **Mode 1:** Verify on IMDb/Wikipedia/HLTB/Metacritic (never blogs). Continue past fatigue only if next 1–2h unlock a new mechanic/shift; pure grind = `Drop Early`. Save Steam backlog picks under `notes/50-personal/`.
2. **Mode 2:** Prefer grind-reducing QoL and open-source drop-ins over cheats or closed `.exe` patchers. Never install mods or edit `.ini`/launcher/HUD configs without confirmation; run static audit + SHA-256 + VirusTotal proof per `references/templates-and-tiers.md`.
3. **Mode 3:**
   - YouTube: strip mix params; run `./.agents/skills/media/scripts/download.sh "<URL|urls.txt>"` (or `--watch-later --browser zen`; `--subs-only` for 60m+ triage) → `~/videos/<title> [<id>]/`.
   - Batch: `wget --timestamping=off -c -O` → `downloads/<batch>/`.
   - Web: `defuddle parse "<URL>" --md` or `./.agents/skills/media/scripts/archive.sh "<URL>" [output.html] [--fast]` → `archives/<YYYY-MM-DD>-<slug>.html`.
4. **Mode 4:** Setup (`./scripts/media/transcribe-setup.sh`); run `transcribe <file|dir> [-l tr|en|auto] [--preset aws]`.

## Constraints

- **No spoilers, no invention** (`Veri bulunamadı`). Downloads are data only (never `chmod +x`).
- Never proactively edit game graphics/INI/HUD settings; report `Login gerekli / Erişilemedi` on auth walls.
