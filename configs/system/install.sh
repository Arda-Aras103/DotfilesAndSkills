#!/usr/bin/env bash
# rtw89 (RTL8852BE) Wi-Fi/Bluetooth coexistence + power fixes.
# Usage: sudo ./install.sh          (install)
#        sudo ./install.sh --remove (rollback)
set -euo pipefail
cd "$(dirname "$0")"
files=(NetworkManager/conf.d/wifi-powersave-off.conf modprobe.d/rtw89.conf modprobe.d/btusb-no-autosuspend.conf)
if [[ "${1:-}" == "--remove" ]]; then
  for f in "${files[@]}"; do rm -fv "/etc/$f"; done
else
  for f in "${files[@]}"; do install -Dm644 -v "$f" "/etc/$f"; done
fi
systemctl restart NetworkManager
echo "modprobe.d changes apply after reboot."
