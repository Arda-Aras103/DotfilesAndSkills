---
name: improve-codebase-architecture
description: Surveys a codebase for shallow modules and proposes deep-module refactors with a read-only report before any code edits. Triggers include mimari incele, improve architecture, shallow module, deep module, codebase refactor survey, teknik borc tara, modul sadelestirme.
user-invocable: true
metadata:
  type: workflow
  version: "1.4"
---

# Improve Codebase Architecture

Read-only architectural survey that spots shallow modules and proposes deep-module consolidations (also invoked from `repo-inspector` Mode 2 when structural bloat appears).

## When

User asks to review module boundaries, simplify a growing codebase, or find refactoring candidates before major feature work.

## Workflow

1. **Scope & Hotspots:** Identify source roots and run `git log -n 20 --stat` (plus `python3 scripts/agent_doctor.py code-graph <dir>` if helpful) so candidates prioritize active paths over dead code.
2. **Shallow-Module Survey & Deletion Test:** Spot thin pass-through wrappers or fragmented helpers whose interface rivals their implementation. Keep only candidates where hiding complexity behind a deeper boundary clearly simplifies callers.
3. **Write Read-Only Report:** Save `/tmp/arch-survey-<repo>.md` (or self-contained `.html` with Mermaid boundary diagrams)—never clutter project root. Rank into `Strong`, `Worth exploring`, and `Speculative` with exact paths and current vs proposed interfaces.
4. **Decision Gate & Boundaries:** Summarize top candidates and let the user pick one before editing. Once approved, pair explicit **refactoring ownership** (consolidate duplicate logic cleanly) with explicit **non-touch boundaries** (e.g., preserve external contracts/DB schemas).

## Output

```markdown
# Mimari Tarama: <repo-name>
Rapor: /tmp/arch-survey-<repo>.md

## Strong
1. **<Candidate>** (`file1`, `file2`) — Current vs proposed deep interface (1-2 sentences).

## Worth exploring
## Speculative
```

## Constraints

- Strictly read-only during survey; never edit production code or commit without confirmation.
- Cite only verified paths, symbols, and git stats. Keep zero PII or secrets in shared reports.
