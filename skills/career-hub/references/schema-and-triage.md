# Network CRM — Schema, Triage Rubric & Outreach Guide

## 1. Tiering & Triage Rubric (Against `profile.md`)

| Tier | Criteria | Action | Cadence |
| :--- | :--- | :--- | :--- |
| **`T1` (High Leverage)** | Direct managers/supervisors, verified reference writers (academic/industry), trainers/recruiters at target companies, community program leads, or technical peers aligned with core stack/priorities. | Add to `notes/30-reports/network.md`. | Brief value-adding touch every `3–4` months or on major milestones. |
| **`T2` (Strategic Context)** | Alumni/seniors in target regions or graduate programs, cross-campus community founders, or peers with clear collaboration potential. | Add to `notes/30-reports/network.md` if context is concrete. | Reach out when a specific topic or event arises. |
| **Skip (Cold / Noise)** | Passive course/event roster members with no 1:1 interaction and no distinct strategic overlap, plus the user's own row. | Do not add to CRM (optional LinkedIn only). | None. |

### Hygiene Rules
- **Deduplicate:** Merge multiple emails (e.g., corporate + university) or repeated roster rows into a single `NET-XX` entry.
- **Verify Titles:** Check official university/company pages before recording academic (`Prof. Dr.`, `Doç. Dr.`, `Dr. Öğr. Üyesi`, `Öğr. Gör. Dr.`) or corporate titles; leave unverified fields generic or `—`.
- **Single-File Threshold:** Stay on one flat table in `notes/30-reports/network.md` while active entries are `<=25`. Do not split into per-person notes or `.base` views early.

---

## 2. Canonical `notes/30-reports/network.md` Template

```markdown
# Kişisel Network & CRM

Son güncelleme: YYYY-MM-DD

> **Gizlilik:** 3. kişilere ait e-posta ve telefon bilgileri içerir. Yalnızca yerel çalışma alanında (`notes/30-reports/network.md`) ve özel Google Drive `Kariyer` klasöründe tutulur; **public Git repolarına veya `Ortak Kariyer` klasörüne eklenmez.**

## 📊 Özet

| Metrik | Değer | Detay |
| :--- | :--- | :--- |
| **Toplam Kayıt** | 0 | `0` Tier 1 (`T1`) · `0` Tier 2 (`T2`) |
| **Kaynak Dağılımı** | 0 | — |
| **Bekleyen Slotlar** | 0 | — |

---

## 📇 Aktif Kişiler

| ID | İsim | Kurum / Rol | Katman | Bağlam (Nereden) | İletişim / Bağlantı | Son Temas | Sonraki Hamle / Değer |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **NET-01** | **Ad Soyad** | Kurum — Rol | `T1` | Kaynak / Etkinlik | `email` · [Profil](https://...) | YYYY-MM | Kısa somut sonraki adım |

---

## 🧭 Yaklaşan Ekleme Adayları (Slotlar)

- **YYYY-MM-DD — Etkinlik / Rol:** Beklenen kişi veya referans slotu.

---

## ⚙️ Kullanım Kuralları (Sıfır Bakım)

1. **Seçicilik:** Yalnızca birebir temas kurulan veya kariyer/teknik/topluluk açısından net kaldıraç değeri olan kişiler eklenir; toplu katılımcı listeleri dökülmez.
2. **Katmanlar:** `T1` = yüksek kaldıraç (3–4 ayda bir kısa, değer üreten güncelleme/temas); `T2` = bağlam veya ortak konu çıktığında temas.
3. **Ölçek Sınırı:** Aktif kayıt sayısı `25+` olana kadar tek dosya (`notes/30-reports/network.md`) korunur; kişi başı dosya veya `.base` görünümü için erken optimizasyon yapılmaz.
```

---

## 3. Slack & Outreach Patterns

- **Extracting Slack Profile Link:** Open user profile → *View full profile* → `⋯` (*More*) → *Copy link to profile* (`https://<workspace>.enterprise.slack.com/team/<USER_ID>`).
- **LinkedIn Connect Note (Warm — Post-Slack/Event):** Keep to 1–2 natural sentences referencing the shared context, zero ask on the first connect note.
- **Milestone Update (`T1` Reference Writers):** 3–4 sentences max: gratitude + concrete milestone achieved + no immediate ask unless requesting a specific reference with deadline & context attached.
