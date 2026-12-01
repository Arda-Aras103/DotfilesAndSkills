---
name: attendance-tracker
description: Tracks university course absences and İŞKUR worked time / missed days in reports/attendance.md and syncs to Obsidian and private Drive Kariyer folder. Triggers include devamsizlik, ders devamsizligi, derse gitmedim, yok yazildim, devamsizlik ekle, devamsizlik durumu, kac hakkim kaldi, attendance, iskur, gidilemeyen gun, iskur calisma.
user-invocable: true
metadata:
  type: workflow
  version: "1.5"
---

# Attendance Tracker

Tracks university course absences and İŞKUR worked time / missed days with dated logs in `reports/attendance.md`.

## When

- Adding courses or initializing tracking (`şu dersleri ekle`, `devamsızlık takibi başlat`).
- Logging, undoing, or editing course absences (`X dersine bugün gitmedim`, `Y'den 2 ekle`, `Z devamsızlığını sil`).
- Logging or editing İŞKUR worked days/hours and missed days (`işkurda bugün X saat/gün çalıştım`, `işkura gidemedim`).
- Checking current counts or history (`devamsızlık durumum ne`, `işkurda ne kadar çalıştım`).

## Workflow

1. Read `reports/attendance.md` (initialize using the Output template if missing).
2. Apply the update:
   - **Add Course:** Add course to `Ders Devamsızlık Özeti` with `Kullanılan` (default `0`).
   - **Log Absence:** Match course name (ask if ambiguous), increment `Kullanılan`, and prepend a dated entry (`YYYY-MM-DD`) to `Devamsızlık Geçmişi`.
   - **İŞKUR Log:** Keep İŞKUR separate under `## 💼 İŞKUR Takibi` (never mix into course absences). Update `Çalışılan` (in the unit the user gives: gün / saat) or `Gidilemeyen Gün`, and prepend a dated entry (`YYYY-MM-DD`) to `İŞKUR Geçmişi`.
   - **Undo / Edit:** Adjust or remove entry and recalculate totals.
   - **Status Check:** Show current summary tables (and history if requested).
3. Save `reports/attendance.md` with updated `Son güncelleme: YYYY-MM-DD`, mirror `reports/` → `notes/30-reports/`, and update `attendance.md` in place ONLY in private Drive folder `Kariyer` (`1PT7W7XMvcogFgTLd_txe-LqC9GbmXXJ7`) — never `Ortak Kariyer`. Reply concisely in the user's language.

## Output

Keep minimal columns unless the user explicitly provides limits or extra fields:

```markdown
# Ders Devamsızlık & İŞKUR Takibi

Son güncelleme: YYYY-MM-DD

## 📊 Ders Devamsızlık Özeti

| Ders | Kullanılan |
| :--- | :--- |
| — | 0 |

## 📝 Devamsızlık Geçmişi

- **YYYY-MM-DD** — **[Ders]** — `1`

## 💼 İŞKUR Takibi

| Metrik | Değer |
| :--- | :--- |
| **Çalışılan** | 0 |
| **Gidilemeyen Gün** | 0 |

### 📝 İŞKUR Geçmişi

- **YYYY-MM-DD** — **Çalışılan / Gidilemeyen Gün** — `[süre/gün]`
```

## Constraints

- Store all course lists, İŞKUR totals, and dated logs in `reports/attendance.md`, never inside this skill file.
- Never invent a course, limit, hour count, or date. Never upload `attendance.md` to shared `Ortak Kariyer`.
