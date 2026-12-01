# Opportunity Verdict Sources, Scoring Rubric & Output Templates

## Verification Fallback Chain
1. Standard HTTP fetch or `defuddle parse "<URL>" --md`.
2. If JS/SPA shell returns empty, use the `browser` subagent or `./.agents/skills/media-web-archiver/scripts/archive.sh "<URL>"`.
3. Never rely solely on aggregators (`guncel-egitim.org`, `bursumcepte.com`, `ogrenciburs.org`, `ogrenciislerim.com`, social posts).

## Mode 1 — TR Lisans Scholarship Starter Domains & Trust Scale
- **Starter Domains:** TEV, HAFEV (`faydasicokvakfi.org`), ABL (`ablfoods.com.tr/burs/`), TEKINDER, Sütaş, Mehmet Esra Cansız Vakfı, İNCİVAK, MEV, NEYAD, MUKAD, university scholarship office.
- **Trust Scale (application channel):**
  - **High:** Own official domain + dedicated application portal.
  - **Medium:** Official site via email/post or unclear overlap rules.
  - **Low:** Social/aggregator only or free mailbox/chat apply — do not recommend.

## Mode 2 — Selective Hackathon Sources & 100-Point Fit Rubric
- **Sources:** Unstop, Kaggle, Cerebral Valley, TAIKAI, Devfolio, TensorHack, HackerEarth, Devpost, Luma (`luma.com/tech`, `luma.com/discover` — SPA; verify via `browser` subagent) — always follow through to the **official event page**; omit unverified events.
- **Hard Filters:** Keep only if registration **or** submission window is still open. Hard-skip non-remote events outside `profile.md` country (including foreign in-person-only conference side-event calendars on Luma; check whether the main conference offers an official free livestream) and pure leaderboard notebooks/CTFs unless requested.
- **Fit Score (`0–100`, zero points for prize size or popularity):**
  - Profile / technical match: `0–50`
  - Real software build potential (shipped tool/CLI/service/infra vs notebook): `0–20`
  - Remote or profile-country eligibility: `0–15`
  - Alignment with `profile.md` priority order (leftmost skill highest; do not stack): `0–10`
  - Practicality for current skill & time: `0–5`
- Sort descending and output only `Worth` or `Maybe` cards (never `Skip` cards). If none pass, output `No worthwhile opportunities found.`

## Output Templates (Match User Language; Keep Mode 2 Labels Verbatim)

- **Job / Internship / Program:**
  ```
  ✅/⚠️/❌ 1-2 sentences why (✅ Worth it / ⚠️ Shaky / ❌ Skip)
  ```
- **Scholarship:**
  ```
  ✅/⚠️/❌ [Name](official-url) — trust (High/Medium/Low) — amount/month x months — deadline
  Eligibility summary. Why this mark. Overlap note.
  ```
- **Hackathon Fit Card (blank-line separated, no table):**
  ```
  [Hackathon Name]
  Source: [Official event page](official-url)
  Why it fits me (2 sentences):
  What I could build (2 concrete project ideas):
  Deadline:
  Prize:
  Remote: Yes/No
  Eligibility:
  Difficulty (estimated): Easy / Medium / Hard
  Fit Score: X/100
  Your Decision (Worth/Maybe/Skip) (1 word and 1 sentence to why):
  ```
