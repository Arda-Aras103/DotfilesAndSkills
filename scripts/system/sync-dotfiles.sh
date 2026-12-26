#!/usr/bin/env bash
# Syncs ~/antigravity dotfiles, configs, skills, hooks, and scripts into DotfilesAndSkills,
# runs secret/JSON hygiene checks, and optionally commits & pushes.
#
# Usage:
#   ./scripts/sync-dotfiles.sh                     # Sync into /tmp/DotfilesAndSkills (inspect only)
#   ./scripts/sync-dotfiles.sh /path/to/repo       # Sync into an existing or new repo path
#   ./scripts/sync-dotfiles.sh --push              # Sync, commit, and push to origin/main
set -euo pipefail

REPO_URL="${DOTFILES_REPO_URL:-https://github.com/Arda-Aras103/DotfilesAndSkills.git}"
WORKSPACE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
DO_PUSH=0
TARGET_DIR="/tmp/DotfilesAndSkills"

TARGET_SET=0
for arg in "$@"; do
  case "$arg" in
    --push) DO_PUSH=1 ;;
    -h|--help)
      sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    -*)
      echo "Error: Unknown option: $arg" >&2
      exit 2
      ;;
    *)
      if [[ "$TARGET_SET" -eq 1 ]]; then
        echo "Error: Multiple target directories specified: $arg" >&2
        exit 2
      fi
      TARGET_DIR="$arg"
      TARGET_SET=1
      ;;
  esac
done

if [[ ! -d "$TARGET_DIR/.git" ]]; then
  if [[ -e "$TARGET_DIR" ]]; then
    if [[ "$TARGET_DIR" == "/tmp/DotfilesAndSkills" ]]; then
      rm -rf "$TARGET_DIR"
    else
      echo "Error: Target path exists and is not a git repo (refusing rm -rf): $TARGET_DIR" >&2
      exit 1
    fi
  fi
  git clone "$REPO_URL" "$TARGET_DIR"
else
  git -C "$TARGET_DIR" pull --ff-only
fi

python3 - "$WORKSPACE_DIR" "$TARGET_DIR" <<'PY'
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ws = Path(sys.argv[1])
repo = Path(sys.argv[2])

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

# 3. skills/
skills_dst = repo / "skills"
if skills_dst.exists():
    shutil.rmtree(skills_dst)
shutil.copytree(
    ws / ".agents" / "skills",
    skills_dst,
    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
)

# 4. hooks/
hooks_dst = repo / "hooks"
if hooks_dst.exists():
    shutil.rmtree(hooks_dst)
hooks_dst.mkdir()

hooks_json = (ws / ".agents" / "hooks.json").read_text()
(hooks_dst / "hooks.json").write_text(
    hooks_json.replace("../scripts/hooks/", "./")
)

hook_files = {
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
for f in sorted(hook_files):
    shutil.copy2(ws / "scripts" / "hooks" / f, hooks_dst / f)

# 5. scripts/ (curated, categorized, excluding personal/test/hook/archive scripts)
scripts_dst = repo / "scripts"
if scripts_dst.exists():
    shutil.rmtree(scripts_dst)
scripts_dst.mkdir()

exclude_scripts = hook_files | {
    "build_motivation_letter.py",
    "update_cv.py",
    "hide-opportunity.py",
}
for cat in ("agent", "career", "media", "notes", "system", "rice"):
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

# 6. Hygiene & validation checks (before git add -A)
secret_pat = re.compile(
    r"(?i)(sk-[a-z0-9_-]{20,}|gh[pousr]_[a-z0-9_]{20,}|github_pat_[a-z0-9_]{20,}|"
    r"AIza[0-9A-Za-z_-]{30,}|AKIA[0-9A-Z]{16}|xox[baprs]-[0-9a-zA-Z-]{10,}|"
    r"BEGIN(?: [A-Z0-9]+)* PRIVATE KEY)"
)
secret_hits = []
json_errors = []
forbidden = ("login-photo.jpg", "hidden-opportunities.txt", "keys.env", "__pycache__", ".pyc")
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
    if rel.endswith(".json"):
        try:
            json.loads(text)
        except Exception as exc:
            json_errors.append(f"{rel}: {exc}")

if secret_hits or json_errors or forbidden_hits:
    print("[ERROR] Hygiene check failed!", file=sys.stderr)
    if secret_hits:
        print("  Secret hits:", secret_hits, file=sys.stderr)
    if json_errors:
        print("  JSON errors:", json_errors, file=sys.stderr)
    if forbidden_hits:
        print("  Forbidden files:", forbidden_hits, file=sys.stderr)
    sys.exit(1)

subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
tracked = subprocess.check_output(
    ["git", "-C", str(repo), "ls-files"], text=True
).splitlines()
print(f"[OK] Synced {len(tracked)} files cleanly (0 secrets, 0 JSON errors).")
PY

echo ""
git -C "$TARGET_DIR" status --short

if git -C "$TARGET_DIR" diff --cached --quiet; then
  echo "No changes to commit."
  exit 0
fi

if [[ "$DO_PUSH" -eq 1 ]]; then
  git -C "$TARGET_DIR" commit -m "Sync dotfiles, configs, skills, hooks, and scripts ($(date +%Y-%m-%d))"
  GIT_ASKPASS= git -C "$TARGET_DIR" push origin main
  echo "Pushed cleanly to origin/main."
else
  echo ""
  echo "Review above, then commit & push with:"
  echo "  git -C \"$TARGET_DIR\" commit -m \"Sync dotfiles ($(date +%Y-%m-%d))\" && GIT_ASKPASS= git -C \"$TARGET_DIR\" push origin main"
fi
