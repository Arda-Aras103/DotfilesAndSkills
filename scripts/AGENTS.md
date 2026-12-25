# Scripts & Automation Rules (`scripts/`)

All workspace helpers, hooks, triage tools, and `systemd --user` targets live here, organized by domain:
- `hooks/` — Agent safety/validation/context/friction hooks + `hook_common.py`
- `agent/` — Agent diagnostics, automations, LLM offload (`opencode_worker.py`, `decision_triage.py`, `today_cockpit.py`)
- `career/` — Job/opportunity board, uBlock hider server, CV updater
- `media/` — Game mode, Steam export, video transcription/upload, YouTube digest, `clip`
- `notes/` — Obsidian vault doctor, GDocs importer, English vocab/chunks, draw.io helpers
- `system/` — Backups, dotfiles sync, home cleanup, Drive sync, git checks
- `rice/` — KDE/desktop theming scripts | `archive/` — Retired one-offs | `tests/` — Unit tests

- **Determinism = Script:** Keep repeatable parsing, backups, validation, and sync logic deterministic (no hidden LLM calls in background timers or `systemd` units). Use `decision_triage.py` / `gemini-api` strictly for public, non-PII pre-filtering.
- **Safe Defaults:** Destructive or state-changing scripts (cleanup, sync, install, rice, Drive uploads) must be idempotent and support `--dry-run` (or paired `revert`/`uninstall` scripts, e.g., `scripts/rice/revert-all.sh`).
- **Dependencies:** Prefer Python stdlib (or `uv`) and POSIX/Bash with `set -euo pipefail`. Keep scripts self-contained and compatible with Fedora Linux (no Docker assumption).
- **Secrets & PII:** Never hardcode tokens, paths containing secrets, or PII; scrub inputs before calling external APIs and keep hooks fast (`timeout` in `.agents/hooks.json` is 3–5s).
- **Tests & Verification:** Place unit tests in `scripts/tests/test_<name>.py` and run targeted `pytest` after edits (e.g., `pytest scripts/tests/test_<name>.py`). Never modify `.agents/hooks.json` targets without running `pytest scripts/tests/test_hooks_suite.py`.
