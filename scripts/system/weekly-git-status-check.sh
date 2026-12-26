#!/usr/bin/env bash
# Zero-token read-only weekly Git status check across projects/ (replaces weekly-git-backup-check LLM sidecar).
set -euo pipefail

PROJECTS_DIR="/home/ardaaras/antigravity/projects"
LOG_FILE="/home/ardaaras/antigravity/logs/weekly-git-status.log"
mkdir -p "$(dirname "$LOG_FILE")"

# Keep compact zero-token workspace file map fresh alongside the weekly timer.
python3 /home/ardaaras/antigravity/scripts/agent/update_repo_map.py >/dev/null 2>&1 || true

STAMP="$(date '+%Y-%m-%d %H:%M %Z')"
DIRTY_LINES=()

while IFS= read -r gitdir; do
  repo="$(dirname "$gitdir")"
  rel="${repo#"$PROJECTS_DIR"/}"
  status_out="$(git -C "$repo" status -sb 2>/dev/null || true)"
  header="$(printf '%s\n' "$status_out" | head -n 1)"
  changes="$(printf '%s\n' "$status_out" | tail -n +2 | wc -l | tr -d ' ')"

  reasons=()
  if [ "$changes" -gt 0 ]; then
    reasons+=("${changes} dosya degisikligi")
  fi
  if printf '%s' "$header" | grep -q 'ahead '; then
    ahead="$(printf '%s' "$header" | sed -n 's/.*ahead \([0-9]\+\).*/\1/p')"
    reasons+=("${ahead} pushlanmamis commit")
  fi

  if [ "${#reasons[@]}" -gt 0 ]; then
    joined="${reasons[0]}${reasons[1]:+, ${reasons[1]}}"
    DIRTY_LINES+=("- ${rel}: ${joined}")
  fi
done < <(find "$PROJECTS_DIR" -maxdepth 3 -name .git -type d 2>/dev/null | sort)

if [ "${#DIRTY_LINES[@]}" -eq 0 ]; then
  SUMMARY="Tüm Git repoları temiz ve güncel."
  printf '[%s] %s\n' "$STAMP" "$SUMMARY" >> "$LOG_FILE"
  echo "$SUMMARY"
else
  BODY="$(printf '%s\n' "${DIRTY_LINES[@]}")"
  printf '[%s] Dikkat gereken Git repoları:\n%s\n' "$STAMP" "$BODY" >> "$LOG_FILE"
  printf 'Dikkat gereken Git repoları:\n%s\n' "$BODY"
  if command -v notify-send >/dev/null 2>&1; then
    notify-send -u normal -a "Git Backup Check" -- "Git Repolarında Bekleyen Değişiklik" "$BODY" || true
  fi
fi
