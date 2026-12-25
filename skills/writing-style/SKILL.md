---
name: writing-style
description: Writes and rewrites Turkish and English emails, technical articles, messages, announcements, applications, and LinkedIn posts in a direct personal engineer voice (benim tarzimda yaz, mail yaz, metni duzelt, makale yaz, duyuru yaz, basvuru metni, linkedin post/yaz/paylas, build in public).
user-invocable: true
metadata:
  type: workflow
  version: "2.0"
---

# Personal Writing Style

Writes and polishes Turkish and English texts in a direct, understated engineer voice tailored to context.

## When & Modes

Route into one of five modes (or **Rewrite / Polish**):
- **Email (TR / EN):** Academic, professional, outreach, or follow-up.
- **Technical Article / Blog (TR / EN):** Engineering write-ups, build logs, or community posts.
- **Message / Announcement (TR / EN):** Short chat messages, community updates, or event announcements.
- **Application / Motivation (TR / EN):** Cover letters, SOPs, scholarship essays, or program answers.
- **LinkedIn Post (EN default):** Project/OSS launches, certificates (`Licenses & Certifications`), events/hackathons, debug write-ups, or career milestones (1-on-1 DM outreach → `career-hub`).

English fluency drills → `english`.

## Workflow

1. Read `references/style-profile.md` (and `references/linkedin-templates.md` for LinkedIn posts).
2. **Gather Facts:** Pull verified details from user input or `profile.md`/notes. Ask 1–2 brief questions only if essential facts are missing.
3. **Draft or Rewrite:** Match mode and language. For long application rewrites, outline structural fixes first (max 5 points).
4. **Voice Pass:** Cut filler intros, padded closings, hype, corporate stiffness, and excess punctuation (`!`, `—`, heavy bolding).
5. **Calibrate (On Request):** Distill new user samples or corrections into `references/style-profile.md` without PII.

## Output

One copy-paste-ready draft in a clean block (`Subject:` for emails; `Licenses & Certifications` / `@Mention` notes for LinkedIn). Minimal commentary.

## Constraints

- Ground every claim, metric, date, and credential in verified input; never invent details.
- Zero emojis by default, restrained punctuation, plain first-person (`Ben` / `I`).
- Never send emails or publish externally without explicit confirmation; keep skill files free of PII/secrets.
