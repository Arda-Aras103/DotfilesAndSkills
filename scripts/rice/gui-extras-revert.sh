#!/usr/bin/env bash
set -euo pipefail

MPV_OPTS="$HOME/.config/mpv/script-opts"
if [[ -f "$MPV_OPTS/uosc.conf.rice.bak" ]]; then
  mv -f "$MPV_OPTS/uosc.conf.rice.bak" "$MPV_OPTS/uosc.conf"
  echo "Restored uosc.conf from backup."
else
  rm -f "$MPV_OPTS/uosc.conf"
  echo "Removed uosc.conf."
fi
