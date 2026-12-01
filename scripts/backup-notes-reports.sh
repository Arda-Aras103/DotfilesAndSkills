#!/usr/bin/env bash
# Zero-token deterministic snapshot backup for reports/, notes/, profile.md, context/, and .agents/
# Uses a separate GIT_DIR so it never conflicts with nested git repos under projects/.
set -euo pipefail

WORK_TREE="/home/ardaaras/antigravity/workspace"
GIT_DIR="/home/ardaaras/antigravity/.backups/notes-reports.git"

cd "$WORK_TREE"
mkdir -p "$(dirname "$GIT_DIR")"
if [ ! -d "$GIT_DIR" ]; then
  git init --bare "$GIT_DIR" >/dev/null
  git --git-dir="$GIT_DIR" config core.bare false
  git --git-dir="$GIT_DIR" config core.worktree "$WORK_TREE"
  git --git-dir="$GIT_DIR" config status.showUntrackedFiles no
fi

git --git-dir="$GIT_DIR" --work-tree="$WORK_TREE" add -A -- \
  reports/ \
  notes/ \
  profile.md \
  context/ \
  .agents/ \
  ':!notes/30-reports'

if git --git-dir="$GIT_DIR" --work-tree="$WORK_TREE" diff --cached --quiet; then
  echo "No changes to back up ($(date -Iseconds))."
  exit 0
fi

STAMP="$(date '+%Y-%m-%d %H:%M %Z')"
git --git-dir="$GIT_DIR" --work-tree="$WORK_TREE" commit -m "backup: snapshot $STAMP" >/dev/null
echo "Backup snapshot committed: $STAMP ($(git --git-dir="$GIT_DIR" rev-parse --short HEAD))"
