#!/usr/bin/env bash
# Safely cleans caches, HF models, stray backups, redundant subtitles, and organizes
# home directories based on liste.txt findings without deleting any videos or games.
# Usage:
#   cleanup-home.sh [--dry-run|--apply|--revert] [--clean-chrome]
set -euo pipefail

MODE=""
CLEAN_CHROME=false

for arg in "$@"; do
  case "$arg" in
    --dry-run|--apply|--revert)
      if [[ -n "$MODE" && "$MODE" != "$arg" ]]; then
        echo "ERROR: Conflicting mode flags: $MODE and $arg" >&2
        exit 1
      fi
      MODE="$arg"
      ;;
    --clean-chrome)
      CLEAN_CHROME=true
      ;;
    -h|--help)
      echo "Usage: $0 [--dry-run|--apply|--revert] [--clean-chrome]"
      exit 0
      ;;
    *)
      echo "Usage: $0 [--dry-run|--apply|--revert] [--clean-chrome]" >&2
      exit 1
      ;;
  esac
done

MODE="${MODE:---dry-run}"

LOG_DIR="$HOME/.local/state"
MOVE_LOG="$LOG_DIR/cleanup-home-moves.tsv"
SYMLINK_LOG="$LOG_DIR/cleanup-home-symlinks.tsv"
BACKUP_STAGE="$LOG_DIR/cleanup-home-backups"
MPV_CONF="$HOME/.config/mpv/mpv.conf"
MPV_BAK="$HOME/.config/mpv/mpv.conf.cleanup.bak"
MPV_CREATED="$HOME/.config/mpv/mpv.conf.cleanup.created"

if [[ "$MODE" == "--revert" ]]; then
  if [[ -f "$MOVE_LOG" ]]; then
    remaining_moves="$(mktemp)"
    while IFS=$'\t' read -r src dst; do
      [[ -n "$src" && -n "$dst" ]] || continue
      if [[ ( -e "$dst" || -L "$dst" ) && ! -e "$src" && ! -L "$src" ]]; then
        mkdir -p "$(dirname "$src")"
        if mv -- "$dst" "$src"; then
          echo "REVERT MOVE: $dst -> $src"
        else
          printf '%s\t%s\n' "$src" "$dst" >> "$remaining_moves"
        fi
      else
        printf '%s\t%s\n' "$src" "$dst" >> "$remaining_moves"
      fi
    done < <(tac "$MOVE_LOG")
    if [[ ! -s "$remaining_moves" ]]; then
      rm -f -- "$MOVE_LOG" "$remaining_moves"
    else
      tac "$remaining_moves" > "${MOVE_LOG}.tmp"
      mv -- "${MOVE_LOG}.tmp" "$MOVE_LOG"
      rm -f -- "$remaining_moves"
    fi
  else
    echo "No move log found: $MOVE_LOG"
  fi

  if [[ -f "$SYMLINK_LOG" ]]; then
    tac "$SYMLINK_LOG" | while IFS=$'\t' read -r link_path old_target; do
      [[ -n "$link_path" && -n "$old_target" ]] || continue
      mkdir -p "$(dirname "$link_path")"
      ln -sfn -- "$old_target" "$link_path"
      echo "REVERT SYMLINK: $link_path -> $old_target"
    done
    rm -f -- "$SYMLINK_LOG"
  fi

  if [[ -f "$MPV_BAK" ]]; then
    mv -f -- "$MPV_BAK" "$MPV_CONF"
    echo "RESTORE: $MPV_CONF"
  elif [[ -f "$MPV_CREATED" ]]; then
    rm -f -- "$MPV_CONF" "$MPV_CREATED"
    echo "REMOVED CREATED: $MPV_CONF"
  fi

  rmdir --ignore-fail-on-non-empty \
    "$HOME/videos/Series/Critical-Role" \
    "$HOME/.local/state/rice-backups/bin" \
    "$HOME/.local/state/rice-backups/home-extra" \
    "$BACKUP_STAGE" 2>/dev/null || true

  echo "Revert complete. Note: deleted caches, Trash, HF models, redundant .srt files, and PNG->WebP conversions are one-way and not restored."
  exit 0
fi

if [[ "$MODE" == "--apply" ]]; then
  mkdir -p "$LOG_DIR"
  touch "$MOVE_LOG" "$SYMLINK_LOG"
fi

do_rm() {
  local target="$1"
  if [[ ! -e "$target" && ! -L "$target" ]]; then
    return 0
  fi
  if [[ "$MODE" == "--dry-run" ]]; then
    echo "DRY-RUN rm: $target"
  else
    rm -rf -- "$target"
    echo "REMOVED: $target"
  fi
}

do_move() {
  local src="$1"
  local dst="$2"
  [[ -e "$src" || -L "$src" ]] || return 0
  if [[ "$src" == "$dst" ]]; then
    return 0
  fi
  if [[ -e "$dst" || -L "$dst" ]]; then
    echo "SKIP (destination already exists): $src -> $dst"
    return 0
  fi
  if [[ "$MODE" == "--dry-run" ]]; then
    echo "DRY-RUN move: $src -> $dst"
  else
    mkdir -p "$(dirname "$dst")"
    mv -- "$src" "$dst"
    printf '%s\t%s\n' "$src" "$dst" >> "$MOVE_LOG"
    echo "MOVED: $src -> $dst"
  fi
}

cleanup_empty_dir() {
  local dir="$1"
  [[ -d "$dir" ]] || return 0
  if [[ -z "$(ls -A "$dir")" ]]; then
    if [[ "$MODE" == "--dry-run" ]]; then
      echo "DRY-RUN rmdir: $dir"
    else
      rmdir -- "$dir"
      echo "RMDIR: $dir"
    fi
  fi
}

echo "=== [1/6] Caches, HF Models, Trash & Disabled Baloo ($MODE) ==="
do_rm "$HOME/.cache/projects-rice-target"
do_rm "$HOME/.cache/huggingface/hub"
do_rm "$HOME/.local/share/baloo"

for trash_sub in "$HOME/.local/share/Trash/files" "$HOME/.local/share/Trash/info"; do
  if [[ -d "$trash_sub" ]]; then
    while IFS= read -r -d '' entry; do
      do_rm "$entry"
    done < <(find "$trash_sub" -mindepth 1 -maxdepth 1 -print0)
  fi
done

if command -v uv >/dev/null 2>&1; then
  if [[ "$MODE" == "--dry-run" ]]; then
    echo "DRY-RUN: uv cache prune"
  else
    uv cache prune || true
  fi
fi

do_rm "$HOME/.cache/pip"
do_rm "$HOME/.npm/_npx"
do_rm "$HOME/.npm/_cacache"

echo "=== [2/6] Broken Symlink Repair ==="
yt_dl_link="$HOME/.local/bin/yt-dl"
yt_dl_new_target="$HOME/antigravity/.agents/skills/media/scripts/download.sh"
if [[ -L "$yt_dl_link" && ! -e "$yt_dl_link" ]]; then
  old_target="$(readlink "$yt_dl_link")"
  if [[ -e "$yt_dl_new_target" ]]; then
    if [[ "$MODE" == "--dry-run" ]]; then
      echo "DRY-RUN symlink: $yt_dl_link -> $yt_dl_new_target (was: $old_target)"
    else
      printf '%s\t%s\n' "$yt_dl_link" "$old_target" >> "$SYMLINK_LOG"
      ln -sfn -- "$yt_dl_new_target" "$yt_dl_link"
      echo "REPOINTED SYMLINK: $yt_dl_link -> $yt_dl_new_target"
    fi
  else
    echo "WARN: New yt-dl target not found: $yt_dl_new_target"
    if [[ "$MODE" == "--dry-run" ]]; then
      echo "DRY-RUN rm broken symlink: $yt_dl_link (was: $old_target)"
    else
      printf '%s\t%s\n' "$yt_dl_link" "$old_target" >> "$SYMLINK_LOG"
      rm -f -- "$yt_dl_link"
      echo "REMOVED BROKEN SYMLINK: $yt_dl_link"
    fi
  fi
fi

echo "=== [3/6] Stray Temp/Backup Files, Hyprland & Stale Shortcuts ==="
shopt -s nullglob
for tmpf in "$HOME"/.bash_history-*.tmp; do
  do_rm "$tmpf"
done
shopt -u nullglob

do_rm "$HOME/.ssh/known_hosts.old"
if [[ -f "$HOME/liste.txt" || -L "$HOME/liste.txt" ]]; then
  do_rm "$HOME/liste.txt"
fi
do_rm "$HOME/.local/state/rice-backups.old"

for bak_name in .bashrc.bak .bashrc.rice.bak .bashrc.tui.bak; do
  src_bak="$HOME/$bak_name"
  if [[ -e "$src_bak" ]]; then
    dst_bak="$LOG_DIR/rice-backups/home/$bak_name"
    if [[ -e "$dst_bak" ]]; then
      dst_bak="$LOG_DIR/rice-backups/home-extra/$bak_name"
    fi
    do_move "$src_bak" "$dst_bak"
  fi
done

if [[ -e "$HOME/.local/bin/kquicklook.rice.bak" ]]; then
  do_move "$HOME/.local/bin/kquicklook.rice.bak" "$LOG_DIR/rice-backups/bin/kquicklook.rice.bak"
fi

do_rm "$HOME/.local/share/hyprland"
do_rm "$HOME/.config/nwg-panel"
do_rm "$HOME/Backups/persona-hyprland-20261117-192611"
cleanup_empty_dir "$HOME/Backups"

do_rm "$HOME/.local/share/applications/Doki Doki Literature Club Plus!.desktop"

if [[ "$CLEAN_CHROME" == true ]]; then
  do_rm "$HOME/.config/google-chrome"
  do_rm "$HOME/.cache/google-chrome"
  shopt -s nullglob
  for chrome_app in "$HOME/.local/share/applications/"chrome-*-Default.desktop; do
    do_rm "$chrome_app"
  done
  shopt -u nullglob
elif [[ -e "$HOME/.config/google-chrome" || -e "$HOME/.cache/google-chrome" ]]; then
  echo "INFO: Google Chrome data preserved (pass --clean-chrome to remove Chrome config/cache/desktop shortcuts)."
fi

echo "=== [4/6] Media & Folder Organization (Videos & Games Preserved) ==="
if [[ -d "$HOME/videos/videos" ]]; then
  shopt -s nullglob
  for item in "$HOME/videos/videos/"*Critical\ Role*; do
    [[ -e "$item" ]] || continue
    do_move "$item" "$HOME/videos/Series/Critical-Role/$(basename "$item")"
  done
  shopt -u nullglob

  if [[ -f "$HOME/videos/videos/konasuba-film.mp4" ]]; then
    do_move "$HOME/videos/videos/konasuba-film.mp4" "$HOME/videos/Anime/konasuba-film.mp4"
  fi

  sub_archive="$HOME/videos/videos/.download-archive.txt"
  main_archive="$HOME/videos/.download-archive.txt"
  if [[ -f "$sub_archive" ]]; then
    if [[ "$MODE" == "--dry-run" ]]; then
      echo "DRY-RUN merge archive: $sub_archive -> $main_archive"
    else
      python3 - "$sub_archive" "$main_archive" <<'PY'
import pathlib, sys
sub_p = pathlib.Path(sys.argv[1])
main_p = pathlib.Path(sys.argv[2])
existing_lines = main_p.read_text(encoding="utf-8", errors="replace").splitlines() if main_p.exists() else []
seen = set(existing_lines)
added = []
for line in sub_p.read_text(encoding="utf-8", errors="replace").splitlines():
    if line and line not in seen:
        seen.add(line)
        added.append(line)
if added or not main_p.exists():
    combined = existing_lines + added
    main_p.write_text(("\n".join(combined) + "\n") if combined else "", encoding="utf-8")
PY
      echo "MERGED ARCHIVE: $sub_archive -> $main_archive"
    fi
    do_move "$sub_archive" "$BACKUP_STAGE/videos-download-archive.txt"
  fi
fi

if [[ -d "$HOME/videos/Tech-Dev/AWS" ]]; then
  shopt -s nullglob
  for item in "$HOME/videos/Tech-Dev/AWS/"SUPERCELL* "$HOME/videos/Tech-Dev/AWS/"T*rkiye*Vs*; do
    [[ -f "$item" ]] || continue
    do_move "$item" "$HOME/videos/Tech-Dev/$(basename "$item")"
  done
  for item in "$HOME/videos/Tech-Dev/AWS/"6-AWS*22.10.206.mp4; do
    [[ -f "$item" ]] || continue
    fixed_name="${item%22.10.206.mp4}22.10.2026.mp4"
    do_move "$item" "$fixed_name"
  done
  shopt -u nullglob
fi

dc_dir="$HOME/videos/Series/Digital-Circus"
if [[ -d "$dc_dir" ]]; then
  while IFS= read -r -d '' srt; do
    base="$(basename "$srt")"
    if [[ "$base" == *.en-en.srt || "$base" == *.tr-tr.srt ]]; then
      do_rm "$srt"
    elif [[ "$base" =~ \.en-[a-z]{2}\.srt$ ]]; then
      do_rm "$srt"
    elif [[ "$base" == *.en-orig.srt && -f "${srt%.en-orig.srt}.en.srt" ]]; then
      do_rm "$srt"
    elif [[ "$base" == *.tr-orig.srt && -f "${srt%.tr-orig.srt}.tr.srt" ]]; then
      do_rm "$srt"
    fi
  done < <(find "$dc_dir" -maxdepth 2 -type f -name '*.srt' -print0)
fi

if [[ -d "$HOME/videos" ]]; then
  while IFS= read -r -d '' d; do
    if [[ -z "$(find "$d" -not -type d -print -quit)" ]]; then
      if [[ "$MODE" == "--dry-run" ]]; then
        echo "DRY-RUN rmdir empty: $d"
      else
        rmdir -- "$d" && echo "RMDIR EMPTY: $d" || true
      fi
    fi
  done < <(find "$HOME/videos" -mindepth 1 -depth -type d -print0)
fi

cleanup_empty_dir "$HOME/Screenshots"

echo "=== [5/6] Pictures/mpv PNG -> WebP & mpv.conf ==="
mpv_pics="$HOME/Pictures/mpv"
if [[ -d "$mpv_pics" ]]; then
  CONVERTER=""
  if command -v cwebp >/dev/null 2>&1; then
    CONVERTER="cwebp"
  elif command -v ffmpeg >/dev/null 2>&1; then
    CONVERTER="ffmpeg"
  elif command -v magick >/dev/null 2>&1; then
    CONVERTER="magick"
  fi

  shopt -s nullglob
  pngs=("$mpv_pics/"*.png)
  shopt -u nullglob

  if [[ "${#pngs[@]}" -gt 0 ]]; then
    if [[ -z "$CONVERTER" ]]; then
      echo "WARN: No WebP converter (cwebp/ffmpeg/magick) found; skipping ${#pngs[@]} PNG(s) in $mpv_pics."
      echo "      Install: sudo dnf install -y libwebp-tools   |   Uninstall: sudo dnf autoremove -y libwebp-tools"
    else
      for png in "${pngs[@]}"; do
        webp="${png%.png}.webp"
        if [[ -s "$webp" ]]; then
          echo "SKIP (webp already exists): $png"
          continue
        fi
        if [[ "$MODE" == "--dry-run" ]]; then
          echo "DRY-RUN convert ($CONVERTER): $png -> $webp (and remove $png)"
        else
          ok=false
          case "$CONVERTER" in
            cwebp) cwebp -quiet -q 90 "$png" -o "$webp" && ok=true || ok=false ;;
            ffmpeg) ffmpeg -hide_banner -loglevel error -y -i "$png" -c:v libwebp -quality 90 "$webp" && ok=true || ok=false ;;
            magick) magick "$png" -quality 90 "$webp" && ok=true || ok=false ;;
          esac
          if [[ "$ok" == true && -s "$webp" ]]; then
            rm -f -- "$png"
            echo "CONVERTED: $png -> $webp"
          else
            rm -f -- "$webp"
            echo "WARN: Failed to convert $png; original PNG kept."
          fi
        fi
      done
    fi
  fi
fi

if [[ -f "$MPV_CONF" ]] && grep -Eq '^[[:space:]]*screenshot-format[[:space:]]*=' "$MPV_CONF"; then
  : # Already configured
else
  if [[ "$MODE" == "--dry-run" ]]; then
    echo "DRY-RUN update $MPV_CONF: append screenshot-format=webp and screenshot-webp-quality=90"
  else
    mkdir -p "$(dirname "$MPV_CONF")"
    if [[ -f "$MPV_CONF" ]]; then
      if [[ ! -e "$MPV_BAK" && ! -e "$MPV_CREATED" ]]; then
        cp -a -- "$MPV_CONF" "$MPV_BAK"
      fi
      if [[ -s "$MPV_CONF" && "$(tail -c1 "$MPV_CONF" | wc -l)" -eq 0 ]]; then
        printf '\n' >> "$MPV_CONF"
      fi
    else
      : > "$MPV_CREATED"
    fi
    cat >> "$MPV_CONF" <<'EOF'
# Added by cleanup-home.sh
screenshot-format=webp
screenshot-webp-quality=90
EOF
    echo "UPDATED: $MPV_CONF"
  fi
fi

echo "=== [6/6] Consolidate Markdown Notes (~/Documents -> ~/antigravity/notes) ==="
if [[ -d "$HOME/antigravity/notes" ]]; then
  for md_name in \
    "aspire_leaders_program_complete_course_materials_rubrics_summary.md" \
    "casio_a158wa_1df_zellik_zeti.md" \
    "yurt_ya_am_spor_ve_b_t_e_rehberi.md"; do
    if [[ -f "$HOME/Documents/$md_name" ]]; then
      do_move "$HOME/Documents/$md_name" "$HOME/antigravity/notes/$md_name"
    fi
  done
fi

if [[ "$MODE" == "--dry-run" ]]; then
  echo "Dry-run finished. To apply: $0 --apply"
else
  echo "Cleanup complete. To revert moves/symlinks/mpv.conf: $0 --revert"
fi
