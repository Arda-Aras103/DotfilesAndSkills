---
name: media-game-guide
description: Film, series, and game runtime cards, continue or drop game decisions, QoL mod loadouts, ideal settings tables, and 4-tier mod list prioritization. Triggers include film, dizi, oyun, kac saat, kac sezon, kac bolum, IMDB, HLTB, HowLongToBeat, bitirme suresi, devam mi, birakayim mi, drop early, grind, oyun karari, mod oner, qol modlari, ideal ayarlar, hangi modlarla baslayayim, mod listesi sirala, mod kurulumu.
user-invocable: true
metadata:
  type: workflow
  version: "1.3"
---

# Media & Game Guide

Runtime cards for film/series/games, continue-or-drop game verdicts, and QoL modding/settings guidance.

## When & Modes

Route into one or more modes (combine Mode 1 + Mode 2 only when asked for both):
- **Mode 1 — Runtime & Score Card:** Bare title list or runtime/season/episode/HLTB/IMDb/Metacritic lookup.
- **Mode 2 — Continue or Drop Decision:** `devam mı`, `bırakayım mı`, `drop early`, `grind`, or fatigue check.
- **Mode 3 — Modding, QoL & Settings:** Game/library QoL loadout (`Mode 3A`) or 4-tier ranking of a pasted mod list (`Mode 3B`).

## Workflow & Sources

Read `references/templates-and-tiers.md` for exact card layouts and the 4-tier rubric.

- **Mode 1:** Verify on IMDb, Wikipedia, and official sites (film/series) or HowLongToBeat (all-playstyles average) and Metacritic metascore (games)—never pull numbers from blogs/listicles.
- **Mode 2:** A game ends when enjoyment stops. Past fatigue, continue only if the next 1–2 hours unlock a new mechanic, paradigm shift, or narrative breakthrough; pure stat scaling or repetitive grind = `Drop Early`. Weigh current enjoyment over old notes; do not invent HLTB hours if Mode 1 wasn't asked.
- **Mode 3:** Check Steam Workshop, Thunderstore (`r2modman`), Modrinth (`Prism Launcher`), NexusMods, CurseForge, Reloaded-II, tModLoader, GameJolt, Codeberg/GitHub, and PCGamingWiki. Prefer grind-reducing QoL over cheats/cosmetic bloat, and prefer **open-source, non-destructive drop-in fixes** (e.g., open-source ASI/DLL/Lua mods) over closed-source `.exe` patchers.
- **Mode 3 Install & Security Proof (Linux/Proton):** Never install a mod without user confirmation. When downloading/installing external binaries (`.dll`/`.asi`/`.exe`) or scripts (`.lua`), verify the official source & open-source status (never execute Windows `.exe` installers if the needed `.dll`/`.ini` can be extracted statically), run a **static PE audit** (imported DLLs, network/shell/process APIs, embedded URLs) or inspect `.lua`/`.ini` directly, and report **SHA-256 + clickable VirusTotal links** (`https://www.virustotal.com/gui/file/<sha256>`). Always pair install steps with the exact Proton `WINEDLLOVERRIDES` string (when required) and a clean one-line uninstall command.

## Output

Match user language and use the exact templates in `references/templates-and-tiers.md`.

## Constraints

- **No spoilers:** Never reveal endings, twists, deaths, killers, or late-act content (do not write `"spoiler yok"`).
- **No invention:** Missing runtime, score, note, or mod support → `Veri bulunamadı` (or `kayit yok` for missing personal notes).
- **No unsolicited game/graphics edits:** Focus Mode 3 on mods/QoL; only cover game graphics or overlay settings when explicitly asked, and never edit game `.ini` files, launcher `.desktop` overrides, or HUD configs directly without explicit user confirmation.
