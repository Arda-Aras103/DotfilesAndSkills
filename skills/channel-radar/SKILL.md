---
name: channel-radar
description: Weekly video radar for a user-supplied YouTube channel list. Checks the previous 168 hours for long videos and live streams, skips Shorts and members-only, writes one-line cards to reports/youtube.md. Triggers include youtube, kanal, yeni video, weekly youtube, no new video, or a YouTube Sources/Output/Constraints block. Not for indir or subtitle download.
user-invocable: true
metadata:
  type: workflow
  version: "1.9"
---

# Channel Radar

Weekly YouTube channel check (previous `7 × 24 hours`) for long-form videos and live streams, saved to `reports/youtube.md`.

## When

User asks for new videos, a channel check, a weekly video pass, or pastes a channel list / `Sources / Output / Constraints` block.

## Workflow

1. **Sources:** Use the user-supplied channel list in order (`Display Name — https://www.youtube.com/@handle`). If empty, ask once—never invent handles.
2. **Fetch & Verify:** Compute the 168-hour window ending now. Verify candidates on official YouTube watch pages; on anti-bot friction, use YouTube's official RSS (`https://www.youtube.com/feeds/videos.xml?channel_id=CHANNEL_ID`) or `./.agents/skills/channel-radar/scripts/fetch_feed.sh <CHANNEL_ID>`.
3. **Filter & Order:** Keep regular long-form videos, active streams, and stream replays within the window (`YYYY-MM-DD`). Drop Shorts, members-only items, and older uploads. Process in list order (newest first per channel); collapse zero-video channels into one comma line.
4. **Save & Sync:** Update `reports/youtube.md` (prepend `## YYYY-MM-DD` on new dates; replace today's section on same date), mirror `reports/` → `notes/30-reports/`, and update `youtube.md` in place ONLY in private Drive folder `Kariyer` (`1PT7W7XMvcogFgTLd_txe-LqC9GbmXXJ7`).

## Output

```markdown
# YouTube

Kart başlık, kanal, tarih ve link. Yeni videosu olmayan kanallar tek satır. Açıklama cümlesi yok.

## YYYY-MM-DD
- [Title](https://www.youtube.com/watch?v=VIDEO_ID) — Channel — YYYY-MM-DD

Yeni video yok: Channel A, Channel B, Channel C
```

Match channel names containing ` - ` against the longest name in the source list.

## Constraints

- No summaries, explanation sentences, per-channel empty blocks, tables, or extra fields.
- Never invent titles, IDs, dates, or links (`Veri bulunamadı`).
- Discovery only—to download selected videos/subtitles, hand off to `media-web-archiver` (Mode 1).
