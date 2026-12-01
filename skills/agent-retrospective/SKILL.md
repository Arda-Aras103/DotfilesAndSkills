---
name: agent-retrospective
description: Audits local agent friction telemetry, recent transcript correction signals, rule byte caps, and skill symlinks to propose human-approved rule, hook, and skill improvements. Triggers include kendini gelistir, retrospective, ajan denetimi, surtunme raporu, kural budama, self improve, agent audit.
user-invocable: true
metadata:
  type: workflow
  version: "1.1"
---

# Agent Retrospective & Self-Improvement

Runs a closed-loop, human-approved audit of workspace rules, hooks, and skills using zero-token deterministic scripts.

## When

Periodic self-improvement reviews (weekly or on-demand) to turn recurring friction into minimal rule/skill/hook fixes and prune stale bloat. For a single-session lesson right after a correction, recommend `/learn` instead.

## Workflow

1. **Collect Evidence (Read-Only):** Run:
   - `python3 scripts/agent_retrospective.py --days 7`
   - `python3 scripts/agent_doctor.py audit-security`
   - `python3 scripts/agent_doctor.py audit-tokens --scan-recent-transcripts`
2. **Triage Signals:** Group real recurring issues (count >= 2 or clear user corrections) into three buckets:
   - **Fix (Rules / Hooks):** Prevent repeated tool failures or missing checks.
   - **Patch (Skills / Scripts):** Repair outdated paths, triggers, or deterministic scripts.
   - **Prune (Bloat):** Trim stale or oversized rules (`AGENTS.md` byte cap `24,000`) and skills (`100` lines / `2500` chars).
3. **Propose Before Editing:** Present at most 3–5 concrete, minimal diffs with evidence counts and exact target paths. Wait for explicit user confirmation.
4. **Apply & Verify:** After approval, apply only confirmed changes, then run `pytest scripts/test_hooks_suite.py scripts/test_agent_retrospective.py` and re-run `agent_doctor.py` audits.

## Output

Turkish proposal table (`Kategori | Bulgu ve Kanıt | Önerilen Değişiklik | Hedef Dosya`) followed by a clear approval prompt.

## Constraints

- Never auto-edit `.agents/rules/`, `.agents/hooks.json`, `.agents/skills/`, or `context/` without explicit user approval.
- Prefer deleting or tightening existing lines over appending new rules to avoid prompt drift.
- Keep logs, reports, and skills free of secrets and personal PII.
