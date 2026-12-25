# Application Tracker Tracks, Formulas & Schema

## 4-Track Internship Strategy (Tailored to `profile.md`)
1. **Global Remote, Open Source & Research Fellowships:** CERN, EPFL, ETH, CISPA, KAUST, Purdue SURF, MLH, LFX Mentorship, GSoC, remote Go/Rust/Cloud internships.
2. **Local / Hybrid R&D Hubs:** Companies and technopark R&D centers matching `profile.md` city/region (e.g., Jotform, Rapsodo, HUGO BOSS, Teknopark/DEPARK teams).
3. **National & Defense Student Programs:** Ulusal Staj Programı (USP), ASELSAN, TUSAŞ, HAVELSAN, Baykar, Fergani, STM, Roketsan.
4. **TR Tech, Cloud & Backend Programs:** Trendyol, Vodafone, Softtech, İş Bankası, Commencis, Logo.

Always verify hard eligibility on the **company's own official career domain** using `defuddle parse "<URL>" --md` → `browser` subagent / `./.agents/skills/media/scripts/archive.sh "<URL>"` for SPAs.

## Pipeline Stages & Metrics (`notes/30-reports/applications.md`)
- Stages: `🎯 Hedef` (excluded from `Toplam Başvuru`) · `📨 Başvuruldu` · `💻 OA / Teknik Test` · `🗣️ Mülakat` · `🎉 Teklif / Kabul` · `❌ Red / İptal`.
- Sequential IDs: `APP-XX` (submitted) and `TGT-XX` (target; promote `TGT` → `APP` on submission).
- Formulas in `📊 Özet ve İstatistikler`:
  - `Toplam Başvuru`: count of `APP-*` only (excludes `🎯 Hedef`)
  - `Aktif Süreç`: `Başvuruldu + OA + Mülakat`
  - `Dönüş Oranı`: `(OA + Mülakat + Teklif + Red) / Toplam`
  - `İlerleme Oranı`: `(OA + Mülakat + Teklif) / Toplam`
- Required `notes/30-reports/applications.md` sections: `📊 Özet ve İstatistikler`, `⏰ Yaklaşan Tarihler ve Hatırlatıcılar` (soonest first), `🔍 Profiline Özel Önerilen Staj Stratejisi (4 Kulvar)` (if present), `📋 Kanban Panosu` (if present), `🗂️ Başvuru ve Hedef Tablosu`, `📝 Detaylı Süreç ve Mülakat Notları` (timestamped).

## Mode 3 — Portfolio Readiness Checklist
- **Problem & Architecture:** Clear 1-sentence value prop + architecture/data-flow diagram.
- **Demo / Proof:** Live link, video, or animated GIF in README.
- **Reproducibility:** 1-step local run command (`docker compose up` or minimal dev command).
- **Hygiene:** Automated tests, CI badge, open-source license.
