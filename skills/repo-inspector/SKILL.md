---
name: repo-inspector
description: GitHub and Git codebase onboarding and pre-release readiness inspector for Rust, Go, Python, and WebExtension repositories. Analyzes entry points, dependencies, tests, .gitignore hygiene, CI workflows, security, and English README quality. Triggers include repo incele, repo haritasi, codebase onboard, open source giris, GSoC repo, LFX repo, release kontrol, githuba yuklemeden once, repo hazirla, release hazirla, pre-flight check, release polisher.
user-invocable: true
metadata:
  type: workflow
  version: "1.5"
---

# Repo Inspector

Two-mode Git repository analyzer for onboarding unfamiliar codebases and auditing projects before public GitHub release (also handles technical portfolio-readiness audits handed off from `application-tracker` Mode 3).

## When & Modes

- **Mode 1 — Codebase Onboarding:** GitHub/Git URL or local repo asking architecture, entry points, build/test commands, or first-contribution paths (GSoC, LFX, hackathons).
- **Mode 2 — Pre-Release Polisher:** Preparing a repo for GitHub publishing (`release kontrol`, `pre-flight check`, portfolio repo readiness).

## Workflow

Read `references/checklists.md` for full checklists and output schemas.

### Mode 1 — Codebase Onboarding
1. Identify repo archetype and manifests (`Cargo.toml`, `go.mod`, `pyproject.toml`, `package.json`, `Makefile`).
2. Run `python3 scripts/agent_doctor.py code-graph <target_dir>` locally (or inspect manifests remotely) to map entry points, symbols, import edges, and test suites.
3. Extract verified install/run/test commands, map a 3-step data flow, and pick 2–3 starter files. Append to `reports/repos.md` only if asked.

### Mode 2 — Pre-Release Polisher
1. Audit Git/file hygiene, deep logic & security (Elephant-Goldfish fresh pass), YAGNI bloat, build/tests, CI/metadata, and English `README.md` per `references/checklists.md`.
2. If systemic shallow-module refactors are found, delegate the refactor survey to `improve-codebase-architecture`.
3. Return findings with exact copy-paste fix commands.

## Output

Match user language using the Mode 1 card or Mode 2 `# Pre-Flight Release Raporu` format in `references/checklists.md`.

## Constraints

- Read-only by default; never modify source code, force-push, or run destructive git commands automatically.
- Never invent file paths, commands, or test results (`Veri bulunamadı`). Flag hardcoded local paths before pushing.
