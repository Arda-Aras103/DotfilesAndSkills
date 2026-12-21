---
name: writing-style
description: Writes and rewrites Turkish and English emails, technical articles, messages, announcements, and applications in a direct personal engineer voice (benim tarzimda yaz, mail yaz, metni duzelt, makale yaz, duyuru yaz, basvuru metni).
user-invocable: true
metadata:
  type: workflow
  version: "1.0"
---

# Personal Writing Style

Writes and polishes Turkish and English texts in a direct, understated engineer voice tailored to context.

## When & Modes

Route every request into one of four modes (or **Rewrite / Polish** to adapt an existing draft):
- **Email (TR / EN):** Academic, professional, outreach, or follow-up emails.
- **Technical Article / Blog (TR / EN):** Engineering write-ups, build logs, or community posts.
- **Message / Announcement (TR / EN):** Short chat messages, community updates, or event announcements.
- **Application / Motivation (TR / EN):** Cover letters, SOPs, scholarship essays, or program answers.

For LinkedIn posts, hand off to `.agents/on-demand/linkedin-writer/SKILL.md`. For English fluency drills, hand off to `english`.

## Workflow

1. Read `references/style-profile.md` to load voice rules, greetings, and mode playbooks.
2. **Gather Grounding Facts:** Extract verified details from user input or workspace files (`profile.md`, notes, drafts). Ask 1–2 concise questions only if essential facts (recipient, goal, or key detail) are missing.
3. **Draft or Rewrite:** Match the target mode and language. For long application letters/essays being rewritten, outline key structural fixes first (max 5 points) before rewriting.
4. **Voice Pass:** Tighten phrasing to remove filler intros, padded closings, hype, corporate stiffness, and excess punctuation (`!`, `—`, heavy bolding).
5. **Calibrate (On Request):** When the user shares new writing samples or style corrections, distill the pattern into `references/style-profile.md` without storing PII.

## Output

Provide one copy-paste-ready draft in a clean block (include a concise `Subject:` line for emails). Keep surrounding commentary minimal.

## Constraints

- Ground every claim, metric, date, and credential in verified user input; never invent details.
- Default to zero emojis, restrained punctuation, and plain first-person (`Ben` / `I`) prose.
- Never send emails or publish messages externally without explicit user confirmation.
- Keep `SKILL.md` and `references/style-profile.md` free of personal PII and secrets.
