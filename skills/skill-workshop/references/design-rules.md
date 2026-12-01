# Skill Workshop — Design & Quality Rubric

## Core Principles
- **One main job per skill:** Split incompatible workflows; check `.agents/rules/AGENTS.md` and sibling skills to avoid overlap and define clear handoffs.
- **Context budget ("Delete, don't explain"):** Keep every `SKILL.md` strictly `<100` lines and `<2500` chars. Offload static source lists, long templates, rubrics, and command playbooks into `references/*.md` (progressive disclosure).
- **Judgment = Agent, Determinism = Script (`scripts/`):** Keep prompts focused on judgment; offload mechanical parsing, expiry checks, schema validation, and batch updates to zero-token scripts under `scripts/`.
- **Sharp pointers & one trigger per branch:** Front-load active trigger phrasing in `description`; collapse redundant synonyms.
- **No anti-pattern priming & SSOT:** Never embed prohibited output examples inline; never repeat rules across sections.
- **4-part structure:** `When` (or `When & Modes`), `Workflow`, `Output`, `Constraints` (non-obvious boundaries only).
- **No invention:** Missing data → `Veri bulunamadı`, `belirsiz`, or `url bulunamadi`. Official pages are primary sources; aggregators are discovery starts only.
- **UI / Frontend skills:** Require explicit design tokens (palette, typography, spacing, states) and reject generic AI-slop defaults.

## YAML & Doctor Checklist
- `name`: lowercase-hyphen.
- `description`: **one single line**, no quotes (`"` / `'`), no `: `, no `<` / `>`.
- Evaluation score rubric (`Puan: X/100`): Trigger, Workflow, Source, Output, Constraint, Overlap.
- Post-edit verification:
  - `python3 scripts/agent_doctor.py audit-security` → 100/100 PASS
  - `python3 scripts/agent_doctor.py audit-tokens` → confirm `<100L / <2500C`
