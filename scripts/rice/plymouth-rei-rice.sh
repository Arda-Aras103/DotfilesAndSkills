#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
THEME_SRC="$REPO_ROOT/configs/plymouth/rei-ayanami"
THEME_DST="/usr/share/plymouth/themes/rei-ayanami"
STATE_FILE="/etc/plymouth/.rei-ayanami-state"

echo "[1/5] Checking Plymouth script plugin..."
if ! rpm -q plymouth-plugin-script >/dev/null 2>&1; then
  sudo dnf install -y plymouth-plugin-script
fi

PREV_THEME=""
if sudo test -f "$STATE_FILE"; then
  PREV_THEME="$(sudo awk -F= '/^PREV_THEME=/{print $2; exit}' "$STATE_FILE" 2>/dev/null || true)"
fi
if [[ -z "$PREV_THEME" ]]; then
  PREV_THEME="$(plymouth-set-default-theme 2>/dev/null || echo bgrt)"
  [[ "$PREV_THEME" == "rei-ayanami" ]] && PREV_THEME="bgrt"
fi

echo "[2/5] Fixing kernel cmdline (adding rhgb so graphical splash shows instead of [OK] text)..."
if command -v grubby >/dev/null 2>&1; then
  sudo grubby --update-kernel=ALL --args="rhgb quiet"
fi
if [[ -f /etc/default/grub ]] && ! grep -q 'rhgb' /etc/default/grub; then
  if [[ ! -f /etc/default/grub.rei.bak ]]; then
    sudo cp -f /etc/default/grub /etc/default/grub.rei.bak
  fi
  sudo sed -i 's|^GRUB_CMDLINE_LINUX="|GRUB_CMDLINE_LINUX="rhgb |' /etc/default/grub
fi

echo "[3/5] Installing rei-ayanami Plymouth theme into $THEME_DST..."
sudo install -d -m 755 "$THEME_DST" /etc/plymouth
sudo install -m 644 "$THEME_SRC/rei-ayanami.plymouth" "$THEME_DST/rei-ayanami.plymouth"
sudo install -m 644 "$THEME_SRC/rei-ayanami.script" "$THEME_DST/rei-ayanami.script"

TMP_ASSETS="$(mktemp -d)"
trap 'rm -rf "$TMP_ASSETS"' EXIT
python3 - "$TMP_ASSETS" <<'PY'
import pathlib, struct, sys, zlib

out = pathlib.Path(sys.argv[1])

def write_solid_png(path: pathlib.Path, r: int, g: int, b: int) -> None:
    row = b"\x00" + bytes((r, g, b)) * 2
    raw = row * 2
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
    path.write_bytes(png)

write_solid_png(out / "bar-bg.png", 10, 14, 22)       # #0a0e16
write_solid_png(out / "bar-fill.png", 136, 201, 242)  # #88c9f2 (Rei ice blue)
write_solid_png(out / "bar-border.png", 224, 62, 82)  # #e03e52 (Rei crimson)
PY
for img in bar-bg.png bar-fill.png bar-border.png; do
  sudo install -m 644 "$TMP_ASSETS/$img" "$THEME_DST/$img"
done

printf 'PREV_THEME=%s\n' "$PREV_THEME" | sudo tee "$STATE_FILE" >/dev/null
sudo chmod 644 "$STATE_FILE"

echo "[4/5] Setting Plymouth theme to rei-ayanami and rebuilding initramfs..."
sudo plymouth-set-default-theme rei-ayanami -R

echo "[5/5] Done! Rei Ayanami (EVA-00) Plymouth splash is active (rhgb enabled)."
