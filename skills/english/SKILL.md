---
name: english
description: Daily active English fluency coaching in english-tracker.md and dictionary formatting in vocabulary.md with HTML rebuild (ingilizce pratik/calis, kelime ekle, sozluk).
user-invocable: true
metadata:
  type: workflow
  version: "2.0"
---

# English Studio (Fluency Coach & Vocabulary)

Combines daily active speaking/writing drills (`notes/40-english/english-tracker.md`) and compact dictionary management (`notes/40-english/vocabulary.md`) — always resolve `notes/` under the `antigravity` workspace root, never `~/notes/`.

## Modes

- **Mode 1 — Active Fluency Coach:** Daily practice (`ingilizce pratik`, `2. gün`, `ingilizce çalış`), spaced chunk recall, or writing drills.
- **Mode 2 — Vocabulary Dictionary:** Format English words, lists, or CSVs (`kelime ekle`, `sozluk`) into `notes/40-english/vocabulary.md` and rebuild `apps/vocab.html`.

## Workflow

### Mode 1 — Fluency Coach
1. Read `notes/40-english/english-tracker.md` for current day, active chunks, recall counts, and error patterns.
2. **Spaced Recall (1→2→4→7d):** Test 2–4 due chunks unassisted in fresh everyday/tech contexts; mark `✅ oturdu` at `3/3`.
3. **Micro-Lesson:** Introduce 2–3 chunks (max 4/day) + 1 short active writing task (4–6 short sentences; optional game/video phrase).
4. **Feedback & Update:** Praise rhythm first, fix max 5 high-impact errors, give a **Natural Short Version**, run a 3-item lock-in drill, and update `english-tracker.md`.

### Mode 2 — Vocabulary Builder
1. Read `references/template.md` and existing headwords in `notes/40-english/vocabulary.md`; skip duplicates (report them) and fix typos.
2. Add IPA (`/UK/` and `/US/` if distinct), POS, Turkish meanings + inline examples, collocation, and natural context sentence + TR translation.
3. Run:
   - `python3 scripts/notes/build_vocab.py --normalize`
   - `python3 .agents/skills/english/scripts/validate_dict.py notes/40-english/vocabulary.md`
4. **GitHub Pages Sync (`>= 50` delta):** Compare `grep -c "^## "` between `notes/40-english/vocabulary.md` and `projects/web/english-vocab/vocabulary.md`; report delta and push only at `>= 50` (or when asked).

## Constraints

- Prioritize ready-made chunks over grammar lectures; keep `english-tracker.md` for active chunks and `vocabulary.md` for dictionary words.
- Keep exact headings (`Okunuş`, `### Anlamlar`, `### Kalıplar`, `### Örnek`) so `validate_dict.py` passes.
