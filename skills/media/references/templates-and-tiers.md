# Media & Game Guide — Templates & 4-Tier Mod Rubric

## Mode 1 Cards (No tables; separate titles with `---`)
- Duration: `Y saat Z dk` (drop `0 dk`; games may use `A saat`). IMDb: one decimal (`8.4/10`, no vote count/link). Ongoing series: `(devam ediyor)` with released episodes only.

```
Title (Year) (film | mini-series | anthology | film trilogy)
Özet: 1-2 cümle.
Süre: Y saat Z dk
IMDb: X.X/10
Platform: Resmi platform veya Veri bulunamadı
---
Title (Year) (dizi)
Özet: 1-2 cümle.
Sezon: N
Toplam bölüm: M
Bölüm başı: ~X dk
Toplam: Y saat Z dk
IMDb: X.X/10
Platform: Resmi platform veya Veri bulunamadı
---
Title (Year) (oyun)
Özet: 1-2 cümle.
Main: A saat
Main+Extra: B saat
Completionist: C saat
Metacritic: NN
Platform: Steam / Game Pass / PS5 veya Veri bulunamadı
```

## Mode 2 Card
```
Title
Karar: Drop Early / Must Play / Play until stale / Push Through
Neden: 1-2 cümle
Sınır: yorgunluktan sonra en fazla 1-2 saat; yeni mekanik yoksa bırak
```

## Mode 3A Table & Mode 3B 4-Tier Mod Rubric
- **Mode 3A Table:** `| Oyun | Kurulum Aracı | Öne Çıkan QoL Modları | Kritik Oyun & Mod Ayarları (Settings) |` + optional `### 2. Diğer Oyunların Durumu` (for unmoddable/edition-locked titles; omit for a single clean moddable game). Tag content expansions `*(İçerik)*`; note Fedora/Proton flags (`WINEDLLOVERRIDES`) only when needed.
- **Mode 3B Structure:**
  - `### 1. Modların Gruplandırılması ve Açıklanması`: 5 categories (`Performans & Temel Altyapı`, `Arayüz & Bilgilendirme (HUD)`, `Yaşam Kalitesi (QoL)`, `Çok Oyunculu & Teknik`, `Grafik & Kozmetik`).
  - `### 2. Öncelik ve Mantık Sıralaması` (4 Tiers):
    1. **1. Kademe (Temel & Performans):** Rendering optimization, mod menus, config APIs, shader loaders.
    2. **2. Kademe (En Yüksek Faydalı QoL):** High-frequency HUD/inventory/inspection tools without breaking balance.
    3. **3. Kademe (Oynanış Tarzına Bağlı):** Minimaps, schematics, LOD distance, co-op host tools (prefer clean open tools like `e4mc` / `World Host`).
    4. **4. Kademe (Saf Kozmetik):** Particles, animations, 3D skin layers, sound packs.

## Mode 3 Install & Security Proof (Linux/Proton)
- Never install a mod without user confirmation; never execute Windows `.exe` installers if the needed `.dll`/`.ini` can be extracted statically.
- Check Steam Workshop, Thunderstore (`r2modman`), Modrinth (`Prism Launcher`), NexusMods, CurseForge, Reloaded-II, tModLoader, GameJolt, Codeberg/GitHub, and PCGamingWiki. Prefer open-source, non-destructive drop-in fixes (ASI/DLL/Lua) over closed-source `.exe` patchers.
- For external binaries (`.dll`/`.asi`/`.exe`) or scripts (`.lua`): verify official/open-source origin, run a static PE audit (imported DLLs, network/shell/process APIs, embedded URLs) or inspect `.lua`/`.ini` directly, and report **SHA-256 + clickable VirusTotal links** (`https://www.virustotal.com/gui/file/<sha256>`).
- Pair install steps with the exact Proton `WINEDLLOVERRIDES` string (when required) and a clean one-line uninstall command.

## Mode 4 Steam Library Export & Backlog Curation
- Run `python3 scripts/export_steam_library.py --summary` (or `--out <csv>`) to extract owned + Steam Family games, playtime, Metacritic, and install state from local binary VDF (`appinfo.vdf` + `librarycache`) without browser scraping.
- Curate backlog picks from playtime history + scores, verify HLTB durations via Mode 1, and save guides/CSVs under `notes/İş yapabilecekler/` (never career `reports/`).
