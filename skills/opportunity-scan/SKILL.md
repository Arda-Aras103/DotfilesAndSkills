---
name: opportunity-scan
description: Weekly and monthly scan of open internships, research fellowships, hackathons, bootcamps, Luma tech events, student vouchers, and mentorship windows in reports/career.md with Drive sync and silent delta checks. Triggers include haftalik firsat, ilan tara, kariyer kontrol, donem kapisi, aylik tarama, sessiz kontrol, delta kontrol, youthall, coderspace, techcareer, Devpost, LFX, GSoC, Outreachy, MLH, CERN, Teknofest takvim, student voucher, luma.com/tech.
user-invocable: true
metadata:
  type: workflow
  version: "6.2"
---

# Opportunity Scan

Discovers verified open opportunities, updates `reports/career.md`, and syncs Obsidian + Drive (`Kariyer` and shared `Ortak Kariyer`).

## When

Weekly scans, monthly term-window sweeps (`dönem kapısı`, `aylık tarama`), or silent delta checks (`sessiz kontrol`, `delta kontrol`, `/schedule`).

## Workflow

1. **Preflight:** Read `profile.md`, `references/sources.md`, and run `python3 scripts/career_board_check.py check` for expired, `<7`-day, privacy/schema, and overlap flags.
2. **Live Scan:** Search `references/sources.md` groups in parallel. Verify on official pages: `defuddle parse "<URL>" --md` → empty SPA: `browser` subagent / `archive.sh` → else `erisilemedi` / `login gerekli` / `dogrulanmadi`.
3. **Cross-Check:** Run `career_board_check.py is-blocked "<URL>"`. Skip `hidden-opportunities.txt`, `## Uymaz, tekrar yazma`, rejected `❌ Red`, and non-technical/senior roles. Report `APP-XX`/`TGT-XX` overlaps **in chat only**, never in `career.md`.
4. **Update & Sync:** Write `reports/career.md` per `references/sources.md` (paid/stipend first; ISO `YYYY-MM-DD`; expired → `## Kapalı`; prior board → `## Arşiv` on new date; keep `## Uymaz, tekrar yazma`). Re-run `career_board_check.py check`, mirror `reports/` → `notes/30-reports/`, and update `career.md` in place in BOTH Drive `Kariyer` (`1PT7W7XMvcogFgTLd_txe-LqC9GbmXXJ7`) and shared `Ortak Kariyer` (`1_d1f8PxF9xwJ6hfu8H5gAJ4o-8wg-q8m`).
5. **Silent Delta:** Emit only new roles or `<7`-day deadlines (`career_board_check.py deadlines --days 7`), or `Değişiklik veya <7 gün içinde acil son tarih yok.`

## Constraints

- **Shared-Board Privacy:** `career.md` goes to shared `Ortak Kariyer`—never write `APP-XX`/`TGT-XX`, personal GPA, or submission statuses in it.
- No verdict marks (`✅`/`⚠️`/`❌`), no gender/age ranking, no invented data (`resmi degil` for third-party claims); every verified line needs pay + official URL.
