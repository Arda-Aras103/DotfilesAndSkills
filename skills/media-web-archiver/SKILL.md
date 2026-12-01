---
name: media-web-archiver
description: Downloads YouTube 1080p MP4 and SRT via yt-dlp, batch files via GNU Wget, extracts clean Markdown via defuddle or offline HTML archives via SingleFile and Monolith, and transcribes media with GPU faster-whisper. Triggers include indir, hepsini indir, altyazi bul, youtu.be, watch later, wget, dosya indir, bolum indir, defuddle, sayfayi arsivle, tek html kaydet, singlefile, offline kaydet, monolith, transkript, yaziya dok, whisper.
user-invocable: true
metadata:
  type: workflow
  version: "1.5"
---

# Media & Web Archiver

Downloads YouTube videos/subtitles, direct file batches, offline HTML/SPA archives, and runs local GPU transcription.

## When & Modes

- **Mode 1 — YouTube (`yt-dlp`):** `youtube.com/watch`, `youtu.be`, URL list, `:ytwatchlater`, or picks from `channel-radar`.
- **Mode 2 — Direct Batch (`wget`):** Direct media/archive URLs or labeled episode lists.
- **Mode 3 — Web Extraction & Offline Archive:** Clean Markdown via `defuddle parse "<URL>" --md`, or full offline `.html` snapshot (`singlefile`, `monolith`).
- **Mode 4 — GPU Transcription (`faster-whisper`):** Local video/audio (`transkript`, `yazıya dök`, `whisper`); pass outputs to `academic-notes` (Mode 2/3) for notes/study packs.

## Workflow

Read `references/modes-and-templates.md` for flags and status blocks.

1. **Mode 1:** Strip mix/autoplay params unless playlist asked; run `./.agents/skills/media-web-archiver/scripts/download.sh "<URL|urls.txt>"` (or `--watch-later --browser zen`).
2. **Mode 2:** Parse `(url, label)` pairs (inherit series prefix, sanitize `/`, keep ext); download into `downloads/<batch>/` via `wget --timestamping=off -c -O`.
3. **Mode 3:** Use `defuddle parse "<URL>" --md` for clean Markdown; for full offline HTML run `./.agents/skills/media-web-archiver/scripts/archive.sh "<URL>" [output.html] [--fast]` into `archives/<YYYY-MM-DD>-<slug>.html`.
4. **Mode 4:** Setup once via `./scripts/transcribe-setup.sh` (revert: `./scripts/transcribe-revert.sh`); run `transcribe <file|dir> [-l tr|en|auto] [--preset aws]`.

## Output

Concise status block in user's language per `references/modes-and-templates.md`.

## Constraints

- Never invent titles, URLs, sizes, or page content (`Veri bulunamadı`).
- Downloaded/archived files are data only: never `chmod +x`, execute, or import them.
- Mode 1 saves into `videos/<title> [<id>]/` (never `videos/` root). Mode 3 reports `Login gerekli / Erişilemedi` on auth walls.
