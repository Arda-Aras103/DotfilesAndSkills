---
name: skill-workshop
description: Designs, evaluates, creates, and patches workspace SKILL.md files from rough workflow ideas or When Output Constraints blocks. Triggers include skill yap, skill olustur, skill yaz, skill dosyasi olustur, bu chati skill yap, parcalara ayir, gerekli skillere ekle, skill degerlendir, skill duzelt, When Output Constraints.
user-invocable: false
metadata:
  type: workflow
  version: "2.5"
---

# Skill Workshop

Designs, evaluates, creates, and patches `.agents/skills/<name>/SKILL.md` files.

## When

Designing, creating, revising, splitting, or scoring (`skill değerlendir`) workspace skills. If the user asks to *run* an existing workflow, execute that skill instead.

## Workflow

Read `references/design-rules.md` for design principles, progressive-disclosure rules, and the 100-point rubric.

1. **Classify Request:**
   - **Create / Patch on Disk:** Edit `.agents/skills/<name>/SKILL.md` (and `references/*.md` for long tables/templates). Bump `metadata.version` and preserve live rules not targeted for change.
   - **Design in Chat:** Output one clean code block with no commentary inside.
   - **Evaluate:** Score `Puan: X/100` (Trigger, Workflow, Source, Output, Constraint, Overlap), name real issues, and give the smallest fix.
2. **Apply Lean Architecture:** Enforce one job per skill, clear cross-skill handoffs, progressive disclosure (`<100L / <2500C` in `SKILL.md`), and deterministic helper scripts under `scripts/`.
3. **Verify on Disk:**
   - Validate YAML frontmatter (`name` lowercase-hyphen; single-line `description` with no quotes, `: `, or `<>`).
   - Run `python3 scripts/agent_doctor.py audit-security` and `python3 scripts/agent_doctor.py audit-tokens`.
   - Read back saved files and keep replies concise (changes, version, paths).

## Constraints

- Never commit personal PII (legal name, school, graduation date, home city, or `/home/<user>` paths) inside reusable skill templates.
- Do not execute scans or apply/skip workflows when only asked to create or patch a skill.
- Follow **Judgment = Agent, Determinism = Script (`scripts/`)**.
