#!/usr/bin/env bash
# Syncs ~/antigravity into two separate GitHub repositories:
#   1. dotfiles     (https://github.com/Arda-Aras103/dotfiles.git)
#   2. agent-skills (https://github.com/Arda-Aras103/agent-skills.git)
# Runs shared secret, NDA/PII, and JSON hygiene checks before staging/pushing.
#
# Usage:
#   ./scripts/system/sync-dotfiles.sh                    # Dry-sync both into /tmp/{dotfiles,agent-skills}
#   ./scripts/system/sync-dotfiles.sh --dotfiles         # Sync only dotfiles
#   ./scripts/system/sync-dotfiles.sh --skills           # Sync only agent-skills
#   ./scripts/system/sync-dotfiles.sh --push             # Sync, commit, and push selected repo(s)
set -euo pipefail

DOTFILES_URL="${DOTFILES_REPO_URL:-https://github.com/Arda-Aras103/dotfiles.git}"
SKILLS_URL="${SKILLS_REPO_URL:-https://github.com/Arda-Aras103/agent-skills.git}"
WORKSPACE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

DO_PUSH=0
SYNC_DOTFILES=0
SYNC_SKILLS=0

for arg in "$@"; do
  case "$arg" in
    --push) DO_PUSH=1 ;;
    --dotfiles) SYNC_DOTFILES=1 ;;
    --skills) SYNC_SKILLS=1 ;;
    -h|--help)
      sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      echo "Error: Unknown option: $arg" >&2
      exit 2
      ;;
  esac
done

if [[ "$SYNC_DOTFILES" -eq 0 && "$SYNC_SKILLS" -eq 0 ]]; then
  SYNC_DOTFILES=1
  SYNC_SKILLS=1
fi

prepare_repo() {
  local url="$1"
  local dir="$2"
  if [[ ! -d "$dir/.git" ]]; then
    rm -rf "$dir"
    git clone "$url" "$dir"
  else
    git -C "$dir" remote set-url origin "$url"
    git -C "$dir" pull --ff-only
  fi
}

sync_and_verify() {
  local mode="$1"
  local url="$2"
  local target="/tmp/$mode"

  echo "=== Syncing $mode ($target) ==="
  prepare_repo "$url" "$target"

  python3 - "$mode" "$WORKSPACE_DIR" "$target" <<'PY'
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

mode = sys.argv[1]
ws = Path(sys.argv[2])
repo = Path(sys.argv[3])

HOOK_FILES = {
    "hook_common.py",
    "pretool_safety_guard.py",
    "posttool_validator.py",
    "preinvocation_feedback.py",
    "stop_verification_gate.py",
    "session_start_context.py",
    "friction_logger.py",
    "safety_guard.rs",
    "agy_hooks.rs",
}

EXCLUDE_SKILLS = {"aws-sbgl"}

if mode == "dotfiles":
    # Clean legacy skill/hook directories from renamed DotfilesAndSkills repo
    for legacy in ("skills", "hooks"):
        p = repo / legacy
        if p.exists():
            shutil.rmtree(p)

    # 1. .bashrc
    shutil.copy2(ws / "configs" / "bashrc", repo / ".bashrc")

    # 1b. Refresh KDE shortcuts snapshot into workspace/configs/kde/shortcuts/
    kde_shortcuts = ws / "configs" / "kde" / "shortcuts"
    kde_apps = kde_shortcuts / "applications"
    kglobal_src = Path.home() / ".config" / "kglobalshortcutsrc"
    if kglobal_src.is_file():
        kde_shortcuts.mkdir(parents=True, exist_ok=True)
        shutil.copy2(kglobal_src, kde_shortcuts / "kglobalshortcutsrc")

    local_apps = Path.home() / ".local" / "share" / "applications"
    local_net_desktops = sorted(local_apps.glob("net.local.*.desktop")) if local_apps.is_dir() else []
    if kde_apps.is_dir():
        for stale in kde_apps.glob("net.local.*.desktop"):
            stale.unlink()
    if local_net_desktops:
        kde_apps.mkdir(parents=True, exist_ok=True)
        for src in local_net_desktops:
            shutil.copy2(src, kde_apps / src.name)

    # 2. configs/ (excluding stale/personal/cache files)
    cfg_src = ws / "configs"
    cfg_dst = repo / "configs"
    if cfg_dst.exists():
        shutil.rmtree(cfg_dst)
    cfg_dst.mkdir()

    for item in sorted(cfg_src.iterdir()):
        if item.name in {"bash", "bashrc", "state"} or ".bak" in item.name or item.name.endswith(".bak"):
            continue
        dst = cfg_dst / item.name
        if item.is_dir():
            shutil.copytree(
                item,
                dst,
                ignore=shutil.ignore_patterns(
                    "__pycache__", "*.pyc", "*.bak", "*.bak-*", "login-photo.jpg", "hidden-opportunities.txt"
                ),
            )
        else:
            shutil.copy2(item, dst)

    (cfg_dst / "zen" / "hidden-opportunities.example.txt").write_text(
        "! Title: Zen Hidden Opportunities (Example)\n"
        "! Description: Cosmetic uBlock Origin filter list for hiding reviewed/skipped listings.\n"
        "! Expires: 1 hours\n"
        "!\n"
        "! Example rule:\n"
        '! example.com##a[href*="/jobs/example-role" i]:upward(article, li, [class*="card"])\n'
    )

    # 3. scripts/ (system/desktop/notes/media only; agent & career live in agent-skills or stay private)
    scripts_dst = repo / "scripts"
    if scripts_dst.exists():
        shutil.rmtree(scripts_dst)
    scripts_dst.mkdir()

    exclude_scripts = HOOK_FILES | {
        "build_motivation_letter.py",
        "update_cv.py",
        "hide-opportunity.py",
    }
    for cat in ("media", "notes", "system", "rice"):
        cat_src = ws / "scripts" / cat
        if not cat_src.is_dir():
            continue
        cat_dst = scripts_dst / cat
        cat_dst.mkdir(exist_ok=True)
        for p in sorted(cat_src.iterdir()):
            if not p.is_file():
                continue
            if p.name in exclude_scripts or p.name.startswith("test_"):
                continue
            shutil.copy2(p, cat_dst / p.name)
    if (ws / "scripts" / "AGENTS.md").is_file():
        shutil.copy2(ws / "scripts" / "AGENTS.md", scripts_dst / "AGENTS.md")

    # Update README reference if still pointing to DotfilesAndSkills
    readme = repo / "README.md"
    if readme.is_file():
        txt = readme.read_text()
        txt = txt.replace("DotfilesAndSkills", "dotfiles")
        readme.write_text(txt)

elif mode == "agent-skills":
    # 1. skills/ (curated public skills, excluding private/NDA skills)
    skills_dst = repo / "skills"
    if skills_dst.exists():
        shutil.rmtree(skills_dst)
    skills_dst.mkdir()
    synced_skills = []
    for item in sorted((ws / ".agents" / "skills").iterdir()):
        if not item.is_dir() or item.name in EXCLUDE_SKILLS:
            continue
        shutil.copytree(
            item,
            skills_dst / item.name,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        synced_skills.append(item.name)

    # 2. hooks/
    hooks_dst = repo / "hooks"
    if hooks_dst.exists():
        shutil.rmtree(hooks_dst)
    hooks_dst.mkdir()
    hooks_json = (ws / ".agents" / "hooks.json").read_text()
    (hooks_dst / "hooks.json").write_text(hooks_json.replace("../scripts/hooks/", "./"))
    for f in sorted(HOOK_FILES):
        src = ws / "scripts" / "hooks" / f
        if src.is_file():
            shutil.copy2(src, hooks_dst / f)

    # 3. scripts/agent/
    agent_dst = repo / "scripts" / "agent"
    if (repo / "scripts").exists():
        shutil.rmtree(repo / "scripts")
    agent_src = ws / "scripts" / "agent"
    if agent_src.is_dir():
        agent_dst.mkdir(parents=True, exist_ok=True)
        for p in sorted(agent_src.iterdir()):
            if p.is_file() and not p.name.startswith("test_"):
                shutil.copy2(p, agent_dst / p.name)

    # 4. README.md
    skill_bullets = "\n".join(f"- [`{s}`](./skills/{s}/SKILL.md)" for s in synced_skills)
    (repo / "README.md").write_text(
        "# agent-skills\n\n"
        "Curated AI agent skills, safety/verification hooks, and helper scripts for Antigravity / OpenCode / Codex.\n\n"
        "Dotfiles & Linux desktop configs live in [Arda-Aras103/dotfiles](https://github.com/Arda-Aras103/dotfiles).\n\n"
        "## Included Skills\n\n"
        f"{skill_bullets}\n\n"
        "## Hooks & Scripts\n\n"
        "- [`hooks/`](./hooks/) — Pre-tool safety guard, post-tool validator, stop verification gate, and session context hooks (`hooks.json` + Python/Rust implementations).\n"
        "- [`scripts/agent/`](./scripts/agent/) — Lightweight deterministic triage and audit scripts.\n"
    )

# Shared Hygiene & Security Gate
secret_pat = re.compile(
    r"(?i)(sk-[a-z0-9_-]{20,}|gh[pousr]_[a-z0-9_]{20,}|github_pat_[a-z0-9_]{20,}|"
    r"AIza[0-9A-Za-z_-]{30,}|AKIA[0-9A-Z]{16}|xox[baprs]-[0-9a-zA-Z-]{10,}|"
    r"BEGIN(?: [A-Z0-9]+)* PRIVATE KEY)"
)
nda_pat = re.compile(r"(?i)(pulse" + r"\.aws|aws-" + r"sbgl/references)")

secret_hits = []
nda_hits = []
json_errors = []
forbidden = ("aws-sbgl", "login-photo.jpg", "hidden-opportunities.txt", "keys.env", "__pycache__", ".pyc")

all_files = [
    p.relative_to(repo).as_posix()
    for p in sorted(repo.rglob("*"))
    if p.is_file() and ".git" not in p.relative_to(repo).parts
]
forbidden_hits = [r for r in all_files if any(f in r for f in forbidden)]

for rel in all_files:
    p = repo / rel
    if p.suffix in {".svg", ".png", ".jpg"}:
        continue
    text = p.read_text(errors="ignore")
    if secret_pat.search(text):
        secret_hits.append(rel)
    if nda_pat.search(text):
        nda_hits.append(rel)
    if rel.endswith(".json"):
        try:
            json.loads(text)
        except Exception as exc:
            json_errors.append(f"{rel}: {exc}")

if secret_hits or nda_hits or json_errors or forbidden_hits:
    print(f"[ERROR] Hygiene check failed for {mode}!", file=sys.stderr)
    if secret_hits:
        print("  Secret hits:", secret_hits, file=sys.stderr)
    if nda_hits:
        print("  NDA/internal hits:", nda_hits, file=sys.stderr)
    if json_errors:
        print("  JSON errors:", json_errors, file=sys.stderr)
    if forbidden_hits:
        print("  Forbidden files:", forbidden_hits, file=sys.stderr)
    sys.exit(1)

subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
tracked = subprocess.check_output(["git", "-C", str(repo), "ls-files"], text=True).splitlines()
print(f"[OK] {mode}: synced {len(tracked)} files cleanly (0 secrets, 0 NDA hits, 0 JSON errors).")
PY

  if command -v trivy >/dev/null 2>&1; then
    trivy fs --scanners secret --quiet "$target"
  fi

  git -C "$target" status --short | head -n 40

  if git -C "$target" diff --cached --quiet; then
    echo "[$mode] No changes to commit."
    return 0
  fi

  if [[ "$DO_PUSH" -eq 1 ]]; then
    git -C "$target" commit -m "Sync $mode ($(date +%Y-%m-%d))"
    GIT_ASKPASS= git -C "$target" push origin main
    echo "[$mode] Pushed cleanly to origin/main."
  else
    echo "[$mode] Dry-sync complete. Re-run with --push to commit & push."
  fi
}

if [[ "$SYNC_DOTFILES" -eq 1 ]]; then
  sync_and_verify "dotfiles" "$DOTFILES_URL"
fi
if [[ "$SYNC_SKILLS" -eq 1 ]]; then
  sync_and_verify "agent-skills" "$SKILLS_URL"
fi
