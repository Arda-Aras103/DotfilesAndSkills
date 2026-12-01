---
name: vocabulary
description: Formats English vocabulary words, word lists, or CSVs into a standardized compact Markdown dictionary entry and appends them to notes/40-english/vocabulary.md with offline HTML rebuild and batched GitHub Pages sync. Triggers include kelime ekle, vocabulary, kelimeler.md, ingilizce kelime, sozluge ekle.
user-invocable: true
metadata:
  type: workflow
  version: "1.6"
---

# Vocabulary Dictionary Builder

Formats English words, lists, or CSVs (`Word,Translation`) into compact dictionary entries in `notes/40-english/vocabulary.md`, rebuilds `apps/vocab.html`, and batches GitHub Pages pushes every **50–100 new words**.

## When

User provides English words, lists, or CSVs to format and append to their vocabulary dictionary.

## Workflow

1. Read `references/template.md` and check existing headwords in `notes/40-english/vocabulary.md`; skip duplicates (report skipped words) and fix input typos cleanly.
2. Enrich each new word with IPA (`/UK/` and `/US/` if distinct), part(s) of speech, Turkish meanings with short inline examples, a common phrase/collocation, and a natural context sentence + Turkish translation.
3. Append entries matching `references/template.md`, then run:
   - `python3 scripts/build_vocab.py --normalize` (dedupes, sorts A–Z, rebuilds `apps/vocab.html`)
   - `python3 .agents/skills/vocabulary/scripts/validate_dict.py notes/40-english/vocabulary.md`
4. **Batched GitHub Pages Sync (50+ word threshold):** Compare `grep -c "^## "` between `notes/40-english/vocabulary.md` and `projects/english-vocab/vocabulary.md`. Report added, skipped, total unique words, and pending delta (e.g. `GitHub farkı: +18 / 50`). Only push when delta `>= 50` (or explicitly asked): copy to `projects/english-vocab/vocabulary.md`, commit, and provide `git -C projects/english-vocab push`.

## Output

Concise summary: added count, skipped duplicates, total unique count, validation status, and pending GitHub sync delta.

## Constraints

- Keep exact template headings (`Okunuş`, `### Anlamlar`, `### Kalıplar`, `### Örnek`) so `validate_dict.py` passes.
- Never duplicate existing headwords without noting/merging; do not push on small additions below threshold unless requested.
