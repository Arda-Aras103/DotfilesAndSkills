#!/usr/bin/env bash
set -euo pipefail

# Prevent concurrent double-tap race conditions when pressing Meta+Shift+T
exec 9>/tmp/rei-tokyo-toggle.lock
flock -n 9 || exit 0

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

CURRENT=$(python3 -c '
import configparser, os
c = configparser.ConfigParser(interpolation=None, strict=False)
c.read(os.path.expanduser("~/.config/kdeglobals"))
print(c.get("General", "ColorScheme", fallback=""))
')

if [[ "$CURRENT" == "ReiAyanami" ]]; then
  exec bash "$SCRIPT_DIR/rei-ayanami-revert.sh"
else
  exec bash "$SCRIPT_DIR/rei-ayanami-rice.sh"
fi
