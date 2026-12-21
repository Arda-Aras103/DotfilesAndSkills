#!/usr/bin/env python3
"""
BIM302 — AI Conversation Evidence PDF Exporter.
Exports all 3 team AI conversation logs (Polar Flow, Strava, and
Google Health Connect + Integrated Design & SQL) into clean, PII-scrubbed,
BIM302-styled A4 PDF documents for the Evaluation Note requirement.

Usage:
    python3 scripts/export_bim302_chats.py
"""

from __future__ import annotations

import html
import json
import re
import subprocess
import tempfile
from datetime import datetime, timezone, timedelta
from pathlib import Path
import markdown

BRAIN = Path("/home/ardaaras/.gemini/antigravity/brain")
OUT_DIR = Path("/home/ardaaras/antigravity/projects/coursework/BIM302-Submission/05-ai-conversation")
CHROME = "/usr/bin/google-chrome"
TZ_TR = timezone(timedelta(hours=3))

CONVERSATIONS = [
    {
        "kind": "jsonl",
        "id": "0541f4c0-a0ee-4e36-a17c-77786c325a58",
        "eyebrow": "BIM302 • AI Conversation Evidence (1 of 3)",
        "title": "AI Conversation Log — Polar Flow Analysis & EER Design",
        "subtitle": "Platform analysis, AccessLink API v3 review, and conceptual EER modeling for Polar Flow.",
        "pdf": OUT_DIR / "ai-conversation-01-polar-flow.pdf",
    },
    {
        "kind": "strava_archive",
        "id": "023e0aeb & 3e62a0a3",
        "eyebrow": "BIM302 • AI Conversation Evidence (2 of 3)",
        "title": "AI Conversation Log — Strava EER Modeling & Attribute Design",
        "subtitle": "Two Strava modeling sessions: EER attribute updates (SEGMENT, ROUTE, CLUB, ACTIVITY_STREAM, ACTIVITY_ZONE) and conceptual EER design questions (Union Type, achievement_count, PolylineMap, kilojoules / RIDE_ACTIVITY).",
        "pdf": OUT_DIR / "ai-conversation-02-strava.pdf",
    },
    {
        "kind": "jsonl",
        "id": "fc38e7dc-f965-4827-9f96-2a69809f1aca",
        "eyebrow": "BIM302 • AI Conversation Evidence (3 of 3)",
        "title": "AI Conversation Log — Health Connect, Strava, Integrated EER & SQL Implementation",
        "subtitle": "Google Health Connect & Strava analysis, Integrated EER design, Elmasri–Navathe logical model, normalization, SQLite 3 DDL/triggers/queries, and verification.",
        "pdf": OUT_DIR / "ai-conversation-03-health-connect-integrated.pdf",
    },
]

STRAVA_MESSAGES = [
    # --- Session 1: 023e0aeb-89c1-405d-9825-a47369cf9524 (5 turns) ---
    {
        "section": "Session 1 / 2 — Strava EER Diagram Attribute Updates (ID: 023e0aeb-89c1-405d-9825-a47369cf9524)",
        "role": "user",
        "time": "2026-12-19 12:45:00 +03",
        "text": "`Copy of Strava_EER_Diagram.drawio` bu dosyanın bir kopyasını oluşturup segment entitysine `created_at`, `/effort_count(derived)`, `/athelete_count(derived)`, `hazardous`, `/star_count(derived)`, `polyline`, `segment_id`, `name`, `location(composite, city, state, country)`, `total_elevation_gain`, `average_grade`, `max_grade`, `elevation_gain`, `start_latlng`, `end_latlng`, `climb_category`, `distance` attributelarını ekle",
    },
    {
        "role": "assistant",
        "time": "2026-12-19 12:48:00 +03",
        "text": """Orijinal dosyanın kopyası aynı Google Drive klasöründe oluşturuldu ve `SEGMENT` entity'sine istediğiniz tüm attribute'lar diyagramın mevcut EER stiline uygun şekilde eklendi:

- **Yeni Google Drive Dosyası:** `Copy of Strava_EER_Diagram (Segment Updated).drawio` (`ID: 19reWdO4fbH-lUntLeO3_Bug85mWJH4bq`)
- **Orijinal Dosya (Değiştirilmedi):** `Copy of Strava_EER_Diagram.drawio` (`1Fe76Ps0aJKEEkc7jsEfEmVm4MTDp7qtJ`)

### `SEGMENT` Entity'sine Eklenen Attribute'lar
1. **Primary Key (`fontStyle=4`, altı çizili):** `segment_id`
2. **Normal Attribute'lar:** `name`, `created_at`, `distance`, `climb_category`, `hazardous`, `polyline`, `start_latlng`, `end_latlng`, `average_grade`, `max_grade`, `elevation_gain`, `total_elevation_gain`
3. **Derived Attribute'lar (`dashed=1`, kesikli çerçeve):** `/effort_count`, `/athelete_count`, `/star_count`
4. **Composite Attribute:** `location` → alt attribute'lar: `city`, `state`, `country`

### Doğrulama
- Yeni oluşturulan Drive dosyası indirilip XML yapısı doğrulandı: toplam `248 mxCell`, yeni eklenen `20` attribute düğümü ve `20` bağlantı kenarı mevcut; yerleşimde çakışma (`0` collision) yok.

### Geri Alma (Rollback) Komutları
Oluşturulan Drive kopyasını çöp kutusuna taşımak (ve geçici yerel scratch dosyalarını temizlemek) için aşağıdaki PowerShell komutlarını kullanabilirsiniz (otomatik çalıştırılmaz):

```powershell
gdrive mutate trash 19reWdO4fbH-lUntLeO3_Bug85mWJH4bq
Remove-Item -Recurse -Force "~\\.gemini\\antigravity\\brain\\023e0aeb-89c1-405d-9825-a47369cf9524\\scratch"
```""",
    },
    {
        "role": "user",
        "time": "2026-12-19 14:15:00 +03",
        "text": "`Copy of Strava_EER_Diagram (Segment Updated).drawio` buradaki route entitysine `description`, `distance`, `elevation_gain`, `route_id`, `poyline`, `name`, `private`, `created_at`, `route_type`, `route_sub_type` attributelarını ekle",
    },
    {
        "role": "assistant",
        "time": "2026-12-19 14:16:00 +03",
        "text": """Google Drive üzerindeki `Copy of Strava_EER_Diagram (Segment Updated).drawio` dosyasının güncel sürümü (`19reWdO4fbH-lUntLeO3_Bug85mWJH4bq`) indirildi ve `ROUTE` entity'sine (`bb0QzogKRmlelcoLgsj4-18`) istediğiniz tüm attribute'lar diyagramın mevcut stiline uygun şekilde eklendi:

### `ROUTE` Entity'sine Eklenen Attribute'lar
1. **Primary Key (`fontStyle=4`, altı çizili):** `route_id`
2. **Normal Attribute'lar:** `name`, `description`, `distance`, `elevation_gain`, `polyline`, `private`, `created_at`, `route_type`, `route_sub_type`

*(Not: Yazım olarak `poyline` yerine diyagramdaki `ACTIVITY` ve `SEGMENT` ile tutarlı olacak şekilde `polyline` kullanıldı; özellikle `poyline` kalmasını isterseniz düzeltebilirim.)*

### Doğrulama
- `ROUTE` çevresindeki yerleşimde mevcut düğümlerle çakışma olmadığı (`0` collision, 15px boşluk payıyla) doğrulandı; sağ taraf (`STARS_SEGMENT` / diğer ilişkiler yönü) açık bırakılarak sol/üst/alt yay şeklinde konumlandırıldı.
- Güncellenen dosya Drive'a yüklendikten sonra tekrar indirilip XML doğrulaması yapıldı (`total_cells=279`, `route_vertices=10`, `route_edges=10`).

### Geri Alma (Rollback) Komutları
```powershell
gdrive mutate update 19reWdO4fbH-lUntLeO3_Bug85mWJH4bq "~\\.gemini\\antigravity\\brain\\023e0aeb-89c1-405d-9825-a47369cf9524\\scratch\\Backup_Before_Route_Edit.drawio" --mime-type "application/vnd.jgraph.mxfile" --json
```""",
    },
    {
        "role": "user",
        "time": "2026-12-19 14:39:00 +03",
        "text": "aynı dosyaya club entitysine `activity_types`, `location(composite içinde city, state, country)`, `private`, `/member_count(derived)`, `featured`, `verified`, `club_id(PK)`, `name` attrivutelarını ekle",
    },
    {
        "role": "assistant",
        "time": "2026-12-19 14:41:00 +03",
        "text": """Google Drive üzerindeki `Copy of Strava_EER_Diagram (Segment Updated).drawio` dosyasının en güncel sürümü (`19reWdO4fbH-lUntLeO3_Bug85mWJH4bq`) indirildi ve `CLUB` entity'sine (`bb0QzogKRmlelcoLgsj4-36`) istediğiniz tüm attribute'lar diyagram stiline uygun şekilde eklendi:

### `CLUB` Entity'sine Eklenen Attribute'lar
1. **Primary Key (`fontStyle=4`, altı çizili):** `club_id`
2. **Normal Attribute'lar:** `name`, `private`, `featured`, `verified`
3. **Derived Attribute (`dashed=1`, kesikli çerçeve):** `/member_count`
4. **Multi-valued Attribute (`shape=doubleEllipse`, çift elips — `tags` ile aynı stil):** `activity_types`
5. **Composite Attribute:** `location` → alt attribute'lar: `city`, `state`, `country`

### Doğrulama
- `CLUB` çevresindeki yerleşimde mevcut düğümlerle çakışma olmadığı (`0` collision, 15px boşluk payıyla) ve `ATHLETE` yönündeki ilişki koridorunun açık bırakıldığı doğrulandı.
- Güncellenen dosya Drive'a yüklendikten sonra tekrar indirilip XML doğrulaması yapıldı (`total_cells=317`, `club_vertices=11`, `club_edges=11`).

### Geri Alma (Rollback) Komutları
```powershell
gdrive mutate update 19reWdO4fbH-lUntLeO3_Bug85mWJH4bq "~\\.gemini\\antigravity\\brain\\023e0aeb-89c1-405d-9825-a47369cf9524\\scratch\\Backup_Before_Club_Edit.drawio" --mime-type "application/vnd.jgraph.mxfile" --json
```""",
    },
    {
        "role": "user",
        "time": "2026-12-19 14:57:00 +03",
        "text": "`ACTIVITY_STREAM` entitysine `properties`, `stream_type`, `resolution`, `series_type`, `original_size` ve `datpoints(multivalued)` attributelarını ekle",
    },
    {
        "role": "assistant",
        "time": "2026-12-19 14:58:00 +03",
        "text": """Google Drive üzerindeki `Copy of Strava_EER_Diagram (Segment Updated).drawio` dosyasının güncel sürümü (`19reWdO4fbH-lUntLeO3_Bug85mWJH4bq`) indirildi ve `ACTIVITY_STREAM` entity'sine (`bb0QzogKRmlelcoLgsj4-48`) istediğiniz tüm attribute'lar diyagram stiline uygun şekilde eklendi:

### `ACTIVITY_STREAM` Entity'sine Eklenen Attribute'lar
1. **Normal Attribute'lar:** `properties`, `stream_type`, `resolution`, `series_type`, `original_size`
2. **Multi-valued Attribute (`shape=doubleEllipse`, çift elips — `tags` ve `activity_types` ile aynı stil):** `datapoints`

*(Not: Yazım olarak `datpoints` yerine `datapoints` kullanıldı; özellikle `datpoints` kalmasını isterseniz güncelleyebilirim.)*

### Doğrulama
- `ACTIVITY_STREAM` çevresindeki yerleşimde mevcut düğümlerle çakışma olmadığı (`0` collision, 15px boşluk payıyla) ve üstteki `ACTIVITY` yönündeki ilişki alanının açık bırakıldığı doğrulandı.
- Güncellenen dosya Drive'a yüklendikten sonra tekrar indirilip XML doğrulaması yapıldı (`total_cells=341`, `stream_vertices=6`, `stream_edges=6`).

### Geri Alma (Rollback) Komutları
```powershell
gdrive mutate update 19reWdO4fbH-lUntLeO3_Bug85mWJH4bq "~\\.gemini\\antigravity\\brain\\023e0aeb-89c1-405d-9825-a47369cf9524\\scratch\\Backup_Before_Stream_Edit.drawio" --mime-type "application/vnd.jgraph.mxfile" --json
```""",
    },
    {
        "role": "user",
        "time": "2026-12-19 15:07:00 +03",
        "text": "`ACTIVITY_ZONES` entitysine `custom_zones`, `sensor_based`, `zone_type(PK)`, `distribution_buckets(min, max, time)` attributelarını ekleyin",
    },
    {
        "role": "assistant",
        "time": "2026-12-19 15:08:00 +03",
        "text": """Google Drive üzerindeki `Copy of Strava_EER_Diagram (Segment Updated).drawio` dosyasının en güncel sürümü (`19reWdO4fbH-lUntLeO3_Bug85mWJH4bq`) indirildi ve `ACTIVITY_ZONE` entity'sine (`bb0QzogKRmlelcoLgsj4-55`) istediğiniz tüm attribute'lar diyagram stiline uygun şekilde eklendi:

### `ACTIVITY_ZONE` Entity'sine Eklenen Attribute'lar
1. **Primary Key (`fontStyle=4`, altı çizili):** `zone_type`
2. **Normal Attribute'lar:** `custom_zones`, `sensor_based`
3. **Multi-valued Composite Attribute (`shape=doubleEllipse`, çift elips):** `distribution_buckets` → alt attribute'lar: `min`, `max`, `time`

### Doğrulama
- `ACTIVITY_ZONE` çevresindeki yerleşimde mevcut düğümlerle çakışma olmadığı (`0` collision, 15px boşluk payıyla) doğrulandı.
- Güncellenen dosya Drive'a yüklendikten sonra tekrar indirilip XML doğrulaması yapıldı (`total_cells=364`, `zone_vertices=7`, `zone_edges=7`).

### Geri Alma (Rollback) Komutları
```powershell
gdrive mutate update 19reWdO4fbH-lUntLeO3_Bug85mWJH4bq "~\\.gemini\\antigravity\\brain\\023e0aeb-89c1-405d-9825-a47369cf9524\\scratch\\Backup_Before_Zones_Edit.drawio" --mime-type "application/vnd.jgraph.mxfile" --json
```""",
    },
    # --- Session 2: 3e62a0a3-b600-48fc-9e66-cf5cb9c88933 (4 turns) ---
    {
        "section": "Session 2 / 2 — Strava EER Modeling Questions (ID: 3e62a0a3-b600-48fc-9e66-cf5cb9c88933)",
        "role": "user",
        "time": "2026-12-15 21:16:00 +03",
        "text": "bir aktivite bir athlete tarafından veya bir device tarafından yüklenebiliyorsa ama biri tarafından yüklenmek zorundaysa bu eerda nasıl gösterilir",
    },
    {
        "role": "assistant",
        "time": "2026-12-15 21:16:00 +03",
        "text": r"""`Strava_Conceptual_Model.md` dosyanızdaki **Elmasri & Navathe EER** notasyonuna ve proje yönergesindeki (`BIM302 2026-2027 Project Digital Health and Fitness Data Integration.pdf`) **Category (Union Type)** beklentisine göre bu kuralı göstermenin en doğru yolu **Category (Union Type — `U`)** kullanmaktır.

### 1. En Doğru Yöntem: Category / Union Type (`U`)
`ATHLETE` (kullanıcı) ve `DEVICE` (donanım) birbirinden tamamen farklı varlık tipleri olduğu için, ikisinin ortaklaşa üstlenebileceği "yükleyici" rolü Elmasri & Navathe'de **Union Type (`U`)** ile modellenir (kitaptaki `PERSON ∪ BANK ∪ COMPANY → OWNER` örneği gibi):

```text
[ATHLETE]                 [DEVICE]
     \                       /
      \ (tek çizgi)         / (tek çizgi)
       v                   v
       +--------( U )------+
                  |
                  | (⊂)
                  v
              [UPLOADER]
                  |
                  | (tek çizgi, 0..N veya 1..N)
                  v
              <UPLOADS>
                  ║
                  ║ (ÇİFT çizgi = Total Participation, 1..1)
                  ║
              [ACTIVITY]
```

**Bu gösterimde kurallar nasıl sağlanır?**
1. **`ATHLETE` ve `DEVICE` → `U` (Partial Category):** İki varlıktan `U` dairesine **tek çizgi** çekilir (her sporcu veya her cihaz mutlaka bir aktivite yüklemiş olmak zorunda değildir; eğer sistemdeki her cihaz ve sporcunun en az bir yükleme yapması zorunluysa çift çizgi olur, genelde tek çizgi doğrudur).
2. **`U` → `UPLOADER`:** `UPLOADER` (veya `UPLOAD_SOURCE`) varlığı, `ATHLETE ∪ DEVICE` birleşiminin bir alt kümesidir; yani her `UPLOADER` ya bir `ATHLETE` ya da bir `DEVICE`'dır.
3. **`UPLOADER` — `UPLOADS` — `ACTIVITY`:** `ACTIVITY` tarafından `UPLOADS` ilişkisine **çift çizgi (Total Participation)** ve **`(1,1)`** kardinalitesi yazılır. `(1,1)` ve çift çizgi sayesinde her `ACTIVITY`'nin mutlaka bir yükleyicisi olması (ikisi de boş olamaz) ve **en fazla bir** yükleyicisi olması (ikisi birden yüklemiş olamaz) garanti edilir.

> **Tasarım Notu:** Cihaz yüklese bile aktivitenin hangi sporcuya ait olduğunu bilmeniz gerekiyorsa, `ATHLETE — RECORDS/OWNS — ACTIVITY` (sahiplik) ilişkisini ayrı tutup `UPLOADS` ilişkisini yalnızca "veriyi sisteme kim/ne gönderdi?" anlamında kullanmalısınız.

### 2. Neden `d` (Disjoint Specialization) Değil de `U` (Union Type)?
- `d` (Generalization/Specialization), aynı üst kavramın alt türlerinde kullanılır (`GEAR → BIKE / SHOE` gibi). Üst sınıftaki anahtar ve temel öznitelikler tüm alt sınıflara miras geçer.
- `ATHLETE` ve `DEVICE` aynı üst varlığın alt türleri değildir; farklı birincil anahtarlara ve birbirinden bağımsız rollere sahiptirler. Bu yüzden Elmasri & Navathe notasyonunda `d` yerine **`U` (Category)** kullanılır.

### 3. Alternatif: İki Ayrı İlişki + `{xor}` Kısıtı
Category (`U`) açmak istemezseniz:
- `ATHLETE (0,N) — UPLOADED_BY_ATHLETE — (0,1) ACTIVITY`
- `DEVICE (0,N) — UPLOADED_BY_DEVICE — (0,1) ACTIVITY`

şeklinde iki ilişki çizip `ACTIVITY` tarafındaki iki çizgiyi bir yay ile birleştirerek üzerine `{xor}` yazabilirsiniz. Ancak saf Elmasri & Navathe EER notasyonunda `{xor}` yayı standart bir sembol değildir (UML / Barker notasyonundan gelir); `{xor}` belirtilmezse iki `(0,1)` ilişki "ikisi de boş olabilir" veya "ikisi de dolu olabilir" anlamına gelir. Bu nedenle **1. yöntem (`U`)** notasyon açısından daha temizdir.

### 4. Mantıksal / SQL Modeline Dönüşümü
EER'daki bu yapıyı SQL tablolarına aktarırken `ACTIVITY` tablosunda iki nullable foreign key (`uploaded_by_athlete_id`, `uploaded_by_device_id`) tutup şu `CHECK` kısıtı ile hem zorunluluğu hem de karşılıklı dışlamayı sağlarsınız (veya `UPLOADER` için ayrı bir tablo + surrogate PK kullanabilirsiniz):

```sql
CHECK (
    (uploaded_by_athlete_id IS NOT NULL AND uploaded_by_device_id IS NULL)
    OR
    (uploaded_by_athlete_id IS NULL AND uploaded_by_device_id IS NOT NULL)
)
```""",
    },
    {
        "role": "user",
        "time": "2026-12-16 17:25:00 +03",
        "text": "bana stravadaki `achievement_count` attributeını ve countın nereden tutulduğunu açıklar mısın",
    },
    {
        "role": "assistant",
        "time": "2026-12-16 17:25:00 +03",
        "text": """Strava'daki `achievement_count` özniteliği ve bu sayının veri modelinde nereden geldiği iki katmanda açıklanabilir: Strava API yapısı ve sizin mevcut EER/analiz modeliniz.

### 1. `achievement_count` Nedir?
- `activity.md` (satır 36) ve `activity.json` (satır 150–152) tanımına göre `Activity` nesnesi üzerinde bulunan bir tam sayıdır (`integer`):
  > *"The number of achievements gained during this activity"* (Bu aktivite sırasında kazanılan toplam başarı sayısı).
- Ayrıca `activity_total.md` (satır 11, `ActivityTotal`) içinde sporcunun belirli bir dönemdeki/toplamdaki tüm aktivitelerinden gelen `achievement_count` toplamı olarak da yer alır.
- **`pr_count` ile farkı:** `Strava_Analysis_Report.md` (satır 355) içinde yer alan `pr_count` yalnızca kişisel rekorları sayarken, `achievement_count` tüm başarıları (PR/2./3. en iyi dereceler + KOM/QOM/Top 10 + koşulardaki Best Efforts madalyaları) toplar.

### 2. Strava'da Bu Sayı Nereden Tutulur / Hesaplanır?
Strava'nın kendi veritabanı ve API v3 şemasında bağımsız bir `Achievement` endpoint'i veya tablosu yoktur; başarılar **aktivite içindeki alt efor kayıtlarının (`segment_efforts` ve koşularda `best_efforts`)** üzerinde tutulur. `segment_effort.md` (satır 16–58) ve `swagger.json` (satır 667–669) incelendiğinde her `SegmentEffort` nesnesinin içinde şu alanlar vardır:
1. **`kom_rank` (`1..10` veya `null`):** Aktivite yüklendiği anda sporcunun o segmentin **genel liderlik tablosunda** ilk 10'a girip girmediği (`1 = KOM/QOM/CR`).
2. **`pr_rank` (`1..3` veya `null`):** Aktivite yüklendiği anda sporcunun **kendi kişisel sıralamasında** o segmentteki en iyi 3 derecesinden biri olup olmadığı (`1 = PR`, `2 = 2. en iyi`, `3 = 3. en iyi`).
3. **`achievements` (`array`):** O segment geçişinde kazanılan somut başarıların listesi (örneğin `type: "pr", rank: 1` veya `type: "overall", rank: 4`).

Yani `Activity.achievement_count`, o aktiviteye ait tüm `segment_efforts` (ve varsa `best_efforts`) içindeki `achievements` kayıtlarının toplam sayısından türetilen özet bir sayaçtır. (Ayrıca bu dereceler aktivitenin upload edildiği andaki sıralamaya göre hesaplanır; sonradan başkası rekoru kırsa bile aktivite üzerindeki tarihsel `achievement_count` korunur.)

### 3. Sizin EER ve Rapor Modelinizde Nereden Tutuluyor?
Sizin `Strava_Analysis_Report.md` (satır 363) ve `Strava_EER_Diagram.drawio` (satır 379) tasarımınızda:
- `ACTIVITY` üzerinde **`/achievement_count` Derived (Türetilmiş)** öznitelik olarak işaretlenmiştir.
- Bunun veri kaynağı, `Strava_Analysis_Report.md` (satır 456–476) içindeki **`SEGMENT_EFFORT`** zayıf varlığında bulunan şu alanlardır: `kom_rank (1..10)`, `pr_rank (1..3)`, `is_kom (boolean)`.

**Proje savunmasında bilmeniz gereken önemli nokta:**
- Mevcut modelinizde `SEGMENT_EFFORT` üzerinde ayrı bir `{achievements}` dizisi ya da `ACHIEVEMENT` varlığı açılmamış, başarı durumu `kom_rank` ve `pr_rank` üzerinden modellenmiştir.
- Dolayısıyla bir aktivite için `/achievement_count`, o aktiviteye `CONTAINS_EFFORT` ile bağlı `SEGMENT_EFFORT` satırlarındaki dolu `kom_rank` ve `pr_rank` sayılarının toplamı olarak türetilir (bir eforda hem `kom_rank` hem `pr_rank` doluysa 2 başarı sayılır).
- Eğer Strava'daki koşu *"Best Efforts"* (en hızlı 5K/10K vb.) veya *"Local Legend"* gibi segment dışı/ek başarıları da birebir tutmak isterseniz, `SEGMENT_EFFORT` içine veya `ACTIVITY` altına ayrı bir başarı detayı (`ACHIEVEMENT`) eklenebilir; ancak mevcut şemanızda `/achievement_count` değerinin dayanağı `SEGMENT_EFFORT` (`kom_rank`, `pr_rank`) kayıtlarıdır.""",
    },
    {
        "role": "user",
        "time": "2026-12-16 19:33:00 +03",
        "text": "stravanın `map.json`unu açıkla",
    },
    {
        "role": "assistant",
        "time": "2026-12-16 19:34:00 +03",
        "text": """Strava'daki `map.json` (ve özeti `map.md`), API v3'te GPS izlerini harita üzerinde gösterebilmek için kullanılan **`PolylineMap`** alt nesnesinin şemasıdır. Tek başına bir API endpoint'i veya bağımsız bir kayıt değildir; başka varlıkların içine gömülü (`$ref`) bir harita özet yapısıdır.

### 1. `PolylineMap` İçindeki Alanlar

| Alan | Tip | Açıklama |
| :--- | :--- | :--- |
| **`id`** | `string` | Harita nesnesinin Strava içi kimliği (ör. `swagger.json` satır 987 örneğinde `"a12345678908766"`). |
| **`polyline`** | `string` | **Tam/detaylı** GPS rotasını temsil eden encoded polyline metni. Yalnızca `Detailed` (detaylı) API yanıtlarında döner; özet liste yanıtlarında yer almaz. |
| **`summary_polyline`** | `string` | Akış/liste görünümlerinde hızlı çizim için **sadeleştirilmiş (daha az noktalı)** encoded polyline metni. GPS verisi olmayan (ör. manuel girilen veya salon içi) aktivitelerde `null` olabilir. |

**Encoded Polyline nedir?**  
Google Maps'in *Encoded Polyline Algorithm* formatıdır. Yüzlerce veya binlerce `(enlem, boylam)` koordinatını JSON dizisi olarak göndermek yerine, delta sıkıştırmasıyla tek bir ASCII metnine (`"ki{eFvqfiVsBmA..."` gibi) dönüştürür.

### 2. Strava Şemasında Nerelerde Kullanılıyor?
Raw-JSON dosyalarında `map.json#/PolylineMap` yapısına 3 ana varlık referans verir:
1. **`Activity`** — `activity.json` (satır 176, kaydedilen aktivitenin izi)
2. **`Route`** — `route.json` (satır 32, planlanan rotanın izi)
3. **`Segment`** — `segment.json` (satır 25, segment parkurunun izi)

### 3. Sizin Analiz ve EER Modelinizdeki Karşılığı
`Strava_Analysis_Report.md` tasarımınızda `PolylineMap` için ayrı bir `MAP` varlığı açılmamış, ilgili güçlü varlıkların içine `text` özniteliği olarak yerleştirilmiştir:
- `ACTIVITY` → `route_polyline` (Opsiyonel) — satır 336
- `SEGMENT` → `polyline` (Opsiyonel) — satır 447
- `ROUTE` → `polyline` (Opsiyonel) — satır 494

**Neden ayrı tablo/varlık yapılmadı? (Savunma gerekçesi):**
- Bir `PolylineMap` yalnızca tek bir `ACTIVITY`, `SEGMENT` veya `ROUTE` ile **1:1** ilişkilidir ve tek başına bir anlam taşımaz.
- `summary_polyline`, `polyline` verisinin düşük çözünürlüklü bir türevi/kopyası olduğundan veritabanında veri tekrarını önlemek için sadece tam `polyline` özniteliğinin tutulması yeterlidir.
- Aktivitenin ham nokta-nokta GPS koordinatları ise zaten `ACTIVITY_STREAM_SAMPLE` (`LatLngStream`) zayıf varlığında saklanmaktadır.""",
    },
    {
        "role": "user",
        "time": "2026-12-16 21:56:00 +03",
        "text": "sadece bisiklet kullanılırken kaydedilen `kilojoules` attributeını nasıl EER modelde gösterebilirim",
    },
    {
        "role": "assistant",
        "time": "2026-12-16 21:57:00 +03",
        "text": """EER modelinizde (`Strava_Conceptual_Model.md` içindeki **Elmasri & Navathe** notasyonuna göre) yalnızca bisiklet aktivitelerinde anlamlı olan `kilojoules` özniteliğini göstermenin en temiz yolu **Specialization (Alt Sınıf)** kullanmaktır; ancak tasarladığınız iş kuralına göre 3 farklı seçenek vardır:

### 1. En Doğru EER Yöntemi: `ACTIVITY` Alt Sınıfı (`RIDE_ACTIVITY`)
Elmasri & Navathe EER'da bir varlığın yalnızca belirli bir alt kümesinde bulunan öznitelikleri (koşu, yüzme gibi diğer kayıtlarda `NULL` kalmaması için) modellemenin standart yolu **Specialization**'dır. Üstelik `activity.md` (satır 56–60) dosyasında sadece `kilojoules` değil; `average_watts`, `max_watts` ve `weighted_average_watts` alanları da *"Rides only"* olarak tanımlanmıştır. Bunları tek bir alt sınıfa toplamak modeli çok güçlendirir:

```text
      [ACTIVITY]
          |
          | (tek çizgi = Partial Specialization)
          |
        ( d )   (veya tek alt sınıf varsa doğrudan ⊂)
          |
          | ⊂
          v
    [RIDE_ACTIVITY] ---- (kilojoules)
                    ---- (average_watts)
                    ---- (max_watts)
                    ---- (weighted_average_watts)
```

- **Partial (Tek çizgi):** Her aktivite bir bisiklet sürüşü olmadığı için (koşu, yüzme vb. de var) `ACTIVITY` tarafından alt sınıfa **tek çizgi** çekilir. (Diğer sporlar için de alt sınıf açmayacaksanız sadece `RIDE_ACTIVITY` yeterlidir; koşu/yüzme için de açarsanız `d, partial` veya `OTHER_ACTIVITY` ile `d, total` yapabilirsiniz.)
- **Ek avantajı:** İsterseniz `BIKE` (`GEAR`'ın alt sınıfı) ile `USES_GEAR` ilişkisini `RIDE_ACTIVITY` üzerine indirip "koşu aktivitesine yanlışlıkla bisiklet ekipmanı bağlanmasını" da EER düzeyinde engelleyebilirsiniz.

### 2. Alternatif: İlişki Özniteliği (`USES_BIKE` Üzerinde `kilojoules`)
Eğer kastettiğiniz kural "spor türü değil, gerçekten sadece `BIKE` varlığı bağlıyken ölçülür" ise:
- `ACTIVITY (0,1) — USES_BIKE — (0,N) BIKE` şeklinde bir ilişki kurulup `kilojoules` bu ilişkinin üzerine **relationship attribute** olarak konulabilir.
- **Dikkat edilmesi gereken tuzak:** Strava'nın gerçek veri modelinde sporcu bisiklet ekipmanını (`gear_id`) seçmeden bir `Ride` yüklediğinde de `kilojoules` hesaplanır. Eğer `kilojoules`'u `USES_BIKE` ilişkisine koyarsanız, `BIKE` seçilmemiş bir bisiklet sürüşünde `kilojoules` tutamazsınız. Bu yüzden **1. yöntem (`RIDE_ACTIVITY`)** Strava gerçeğine daha uygundur.

### 3. Mevcut Şemanızı Korumak İsterseniz: Opsiyonel Attribute + SQL Kısıtı
Mevcut `Strava_Analysis_Report.md` (satır 344–348) tasarımınızda `kilojoules` (ve watt öznitelikleri) doğrudan `ACTIVITY` üzerinde Optional (`NULL` alabilir) olarak bırakılmıştır. Bu durumda EER'da `ACTIVITY` üzerinde opsiyonel kalır; "sadece bisiklette dolu olabilir" iş kuralı Logical/Physical aşamada `CHECK` veya `TRIGGER` ile (örneğin `sport_type` bisiklet değilse `kilojoules IS NULL` zorunluluğuyla) korunur.

**Özetle:** Hocaya *"NULL değer yığınından kaçınmak ve bisiklete özgü metrikleri ayırmak için specialization yaptık"* demek istiyorsanız **1. yöntem (`RIDE_ACTIVITY` alt sınıfı)** EER açısından en güçlü cevaptır; diyagramı sade tutmak istiyorsanız **3. yöntem + SQL `CHECK`/Trigger** ile savunabilirsiniz.""",
    },
]

CSS = """
@page {
  size: A4;
  margin: 13mm 13mm 15mm 13mm;
}
* { box-sizing: border-box; }
body {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Noto Sans", Helvetica, Arial, sans-serif;
  font-size: 9pt;
  line-height: 1.44;
  color: #1f2937;
  margin: 0;
  padding: 0;
}
.doc-eyebrow {
  font-size: 7.8pt;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: #1d4ed8;
  margin: 0 0 4px 0;
}
h1.doc-title {
  font-size: 16pt;
  font-weight: 700;
  color: #0f172a;
  border-bottom: 2.5px solid #1d4ed8;
  padding-bottom: 6px;
  margin: 0 0 10px 0;
}
.meta-box {
  margin: 0 0 14px 0;
  padding: 8px 12px;
  background: #eff6ff;
  border-left: 4px solid #1d4ed8;
  border-radius: 0 6px 6px 0;
  font-size: 8.6pt;
  color: #1e293b;
}
.section-banner {
  margin: 14px 0 9px 0;
  padding: 7px 11px;
  background: #1e3a8a;
  color: #ffffff;
  font-size: 9.2pt;
  font-weight: 700;
  border-radius: 5px;
  page-break-after: avoid;
}
.msg {
  margin: 0 0 10px 0;
  border-radius: 6px;
  padding: 8px 11px;
  page-break-inside: auto;
}
.msg-user {
  background: #eff6ff;
  border: 1px solid #bfdbfe;
  border-left: 4px solid #1d4ed8;
}
.msg-assistant {
  background: #ffffff;
  border: 1px solid #cbd5e1;
  border-left: 4px solid #1e3a8a;
}
.msg-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 5px;
  padding-bottom: 3px;
  border-bottom: 1px solid rgba(15, 23, 42, 0.08);
  page-break-after: avoid;
}
.role-badge {
  font-size: 7.6pt;
  font-weight: 700;
  letter-spacing: 0.05em;
  text-transform: uppercase;
  padding: 1.5px 6px;
  border-radius: 3px;
}
.role-user {
  background: #1d4ed8;
  color: #ffffff;
}
.role-assistant {
  background: #1e3a8a;
  color: #ffffff;
}
.msg-time {
  font-size: 7.5pt;
  color: #64748b;
  font-family: "JetBrains Mono", "DejaVu Sans Mono", monospace;
}
.msg-body h1, .msg-body h2, .msg-body h3, .msg-body h4 {
  color: #1e3a8a;
  margin: 8px 0 4px 0;
  page-break-after: avoid;
}
.msg-body h1 { font-size: 11.5pt; }
.msg-body h2 { font-size: 10.5pt; }
.msg-body h3 { font-size: 9.6pt; color: #1d4ed8; }
.msg-body h4 { font-size: 9pt; color: #334155; }
.msg-body p, .msg-body li { margin: 2.5px 0 4.5px 0; }
.msg-body ul, .msg-body ol { padding-left: 18px; margin: 3px 0 6px 0; }
.msg-body code {
  font-family: "JetBrains Mono", "DejaVu Sans Mono", monospace;
  font-size: 7.9pt;
  background: #f1f5f9;
  border: 1px solid #e2e8f0;
  padding: 0.5px 3px;
  border-radius: 3px;
  color: #0f172a;
  overflow-wrap: break-word;
}
.msg-body pre {
  background: #f8fafc;
  border: 1px solid #cbd5e1;
  border-radius: 4px;
  padding: 6px 8px;
  overflow-x: hidden;
  white-space: pre-wrap;
  word-break: break-word;
  font-size: 7.6pt;
  line-height: 1.35;
  margin: 5px 0 7px 0;
}
.msg-body pre code {
  background: transparent;
  border: none;
  padding: 0;
}
.msg-body table {
  width: 100%;
  border-collapse: collapse;
  margin: 6px 0 8px 0;
  font-size: 7.8pt;
}
.msg-body th {
  background: #1e3a8a;
  color: #ffffff;
  text-align: left;
  padding: 4px 6px;
  border: 1px solid #1e3a8a;
}
.msg-body th code {
  background: rgba(255,255,255,0.16);
  border-color: rgba(255,255,255,0.28);
  color: #ffffff;
}
.msg-body td {
  padding: 4px 6px;
  border: 1px solid #cbd5e1;
  vertical-align: top;
  overflow-wrap: break-word;
}
.msg-body tbody tr:nth-child(even) { background: #f8fafc; }
.msg-body blockquote {
  margin: 5px 0 7px 0;
  padding: 5px 9px;
  background: #f8fafc;
  border-left: 3px solid #94a3b8;
  color: #334155;
  font-size: 8.4pt;
}
.attach-note, .paste-note {
  margin-top: 5px;
  padding: 4px 8px;
  background: #f1f5f9;
  border: 1px dashed #94a3b8;
  border-radius: 4px;
  font-size: 7.8pt;
  color: #475569;
  font-style: italic;
}
a { color: #1d4ed8; text-decoration: none; word-break: break-all; }
"""


def scrub_pii(text: str) -> str:
    text = re.sub(r"[A-Za-z0-9._%+-]*cavdur[A-Za-z0-9._%+-]*@[A-Za-z0-9.-]+", "[redacted-email]", text, flags=re.I)
    text = re.sub(r"file:///home/ardaaras/antigravity/", "", text)
    text = re.sub(r"/home/ardaaras/antigravity/", "<workspace>/", text)
    text = re.sub(r"/home/ardaaras/", "~/", text)
    text = re.sub(r"C:\\Users\\[^\\]+\\", "~\\\\", text)
    text = text.replace("<!-- GOAL_COMPLETE -->", "").strip()
    return text


def fmt_time(iso: str | None) -> str:
    if not iso:
        return ""
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(TZ_TR)
        return dt.strftime("%Y-%m-%d %H:%M:%S +03")
    except Exception:
        return iso


def clean_user_content(raw: str) -> tuple[str, str | None]:
    raw = re.sub(r"<ADDITIONAL_METADATA>[\s\S]*?</ADDITIONAL_METADATA>", "", raw).strip()

    prefix_notes = ""
    m_req = re.search(r"<USER_REQUEST>\s*([\s\S]*?)\s*</USER_REQUEST>", raw)
    if m_req:
        before = raw[: m_req.start()].strip()
        before = re.sub(
            r"The user has left some comments on their files\.\s*Please respond to the user and take whatever actions they ask you to\.",
            "",
            before,
        ).strip()
        if before:
            prefix_notes = before + "\n\n"
        body = m_req.group(1).strip()
    else:
        body = raw

    full_text = scrub_pii((prefix_notes + body).strip())
    paste_note = None

    is_web_paste = (
        len(full_text) > 1500
        and (
            "[Skip to main content]" in full_text
            or "[Ana içeriğe geç]" in full_text
            or "openapi:" in full_text
            or "developer.android.com/reference" in full_text
            or full_text.count("\n") > 45
        )
    )
    if is_web_paste or len(full_text) > 2600:
        orig_len = len(full_text)
        marker_idx = -1
        for mk in ("[Skip to main content]", "[Ana içeriğe geç]"):
            idx = full_text.find(mk)
            if idx != -1:
                marker_idx = idx
                break
        if marker_idx != -1:
            user_prefix = full_text[:marker_idx].strip()
            url_m = re.search(r"\((https?://[^\s)]+)\)", full_text[marker_idx : marker_idx + 400])
            url_str = url_m.group(1) if url_m else "official documentation page"
            tail_lines = [l.strip() for l in full_text[-350:].splitlines() if l.strip()]
            user_suffix = ""
            if tail_lines and not any(
                k in tail_lines[-1] for k in ("©", "Google", "Terms", "Privacy", "http", "Was this helpful", "Geri bildirim")
            ):
                cand = tail_lines[-1]
                if len(cand) < 160 and "developer.android" not in cand:
                    user_suffix = f"\n\n{cand}"
            shown = user_prefix if user_prefix else f"*(Shared reference documentation: {url_str})*"
            full_text = (shown + user_suffix).strip()
            paste_note = f"Pasted official documentation excerpt condensed for PDF readability ({orig_len:,} characters; source: {url_str})."
        else:
            full_text = full_text[:1100].rstrip() + "\n..."
            paste_note = f"Long pasted technical content condensed for PDF readability ({orig_len:,} characters total)."

    return full_text, paste_note


def load_messages(cfg: dict) -> list[dict]:
    if cfg["kind"] == "strava_archive":
        out = []
        for m in STRAVA_MESSAGES:
            out.append(
                {
                    "role": m["role"],
                    "time": m["time"],
                    "text": scrub_pii(m["text"]),
                    "paste_note": None,
                    "media_count": 0,
                    "section": m.get("section"),
                }
            )
        return out

    cid = cfg["id"]
    log_dir = BRAIN / cid / ".system_generated/logs"
    path = log_dir / "transcript_full.jsonl"
    if not path.exists():
        path = log_dir / "transcript.jsonl"
    msgs = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        obj = json.loads(line)
        t = obj.get("type")
        if t == "USER_INPUT":
            raw = obj.get("content") or ""
            text, paste_note = clean_user_content(raw)
            has_media = bool(obj.get("media"))
            if not text and not has_media:
                continue
            msgs.append(
                {
                    "role": "user",
                    "time": fmt_time(obj.get("created_at")),
                    "text": text,
                    "paste_note": paste_note,
                    "media_count": len(obj.get("media") or []),
                    "section": None,
                }
            )
        elif t == "PLANNER_RESPONSE":
            content = scrub_pii(obj.get("content") or "")
            if not content:
                continue
            msgs.append(
                {
                    "role": "assistant",
                    "time": fmt_time(obj.get("created_at")),
                    "text": content,
                    "paste_note": None,
                    "media_count": 0,
                    "section": None,
                }
            )
    return msgs


def render_chat_pdf(cfg: dict) -> None:
    msgs = load_messages(cfg)
    user_cnt = sum(1 for m in msgs if m["role"] == "user")
    asst_cnt = sum(1 for m in msgs if m["role"] == "assistant")
    times = [m["time"] for m in msgs if m["time"]]
    start_t = min(times) if times else "-"
    end_t = max(times) if times else "-"

    cards = []
    turn_idx = 0
    for m in msgs:
        if m.get("section"):
            cards.append(f'<div class="section-banner">{html.escape(m["section"])}</div>')
        turn_idx += 1
        role = m["role"]
        cls = "msg-user" if role == "user" else "msg-assistant"
        badge_cls = "role-user" if role == "user" else "role-assistant"
        badge_label = f"Student • #{turn_idx}" if role == "user" else f"AI Assistant • #{turn_idx}"
        body_md = m["text"] or "*(Image attachment submitted)*"
        body_html = markdown.markdown(body_md, extensions=["tables", "fenced_code", "sane_lists"])
        extras = []
        if m["media_count"]:
            noun = "image" if m["media_count"] == 1 else "images"
            extras.append(f'<div class="attach-note">Attached {m["media_count"]} screenshot / diagram {noun}.</div>')
        if m["paste_note"]:
            extras.append(f'<div class="paste-note">{html.escape(m["paste_note"])}</div>')
        cards.append(
            f'<div class="msg {cls}">'
            f'  <div class="msg-header">'
            f'    <span class="role-badge {badge_cls}">{badge_label}</span>'
            f'    <span class="msg-time">{html.escape(m["time"])}</span>'
            f"  </div>"
            f'  <div class="msg-body">{body_html}{"".join(extras)}</div>'
            f"</div>"
        )

    full_html = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>{html.escape(cfg["title"])}</title><style>{CSS}</style></head><body>
<div class="doc-eyebrow">{html.escape(cfg["eyebrow"])}</div>
<h1 class="doc-title">{html.escape(cfg["title"])}</h1>
<div class="meta-box">
  <strong>Course:</strong> BIM302 — Introduction to Databases (Digital Health and Fitness Data Integration)<br>
  <strong>Scope:</strong> {html.escape(cfg["subtitle"])}<br>
  <strong>Session Window:</strong> {html.escape(start_t)} &rarr; {html.escape(end_t)} &nbsp;|&nbsp;
  <strong>Messages:</strong> {user_cnt} student prompts, {asst_cnt} AI assistant responses<br>
  <strong>Privacy Note:</strong> Only public API documentation and synthetic data were used; personal paths/emails are redacted and long raw web-page pastes are condensed for readability.
</div>
{"".join(cards)}
</body></html>"""

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        html_file = Path(tmp) / "chat.html"
        html_file.write_text(full_html, encoding="utf-8")
        subprocess.run(
            [
                CHROME,
                "--headless=new",
                "--disable-gpu",
                "--no-pdf-header-footer",
                f"--print-to-pdf={cfg['pdf']}",
                f"file://{html_file}",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
    print(f"[OK] {cfg['pdf'].name} ({cfg['pdf'].stat().st_size:,} bytes; {user_cnt} user / {asst_cnt} assistant msgs)")


def main() -> int:
    # Remove any old conversation PDFs before regenerating cleanly
    if OUT_DIR.exists():
        for old in OUT_DIR.glob("ai-conversation-*.pdf"):
            old.unlink()
    for cfg in CONVERSATIONS:
        render_chat_pdf(cfg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
