#!/usr/bin/env bash
set -euo pipefail

SCRIPT_PATH="$(readlink -f "${BASH_SOURCE[0]}")"
DESKTOP_FILE="$HOME/.local/share/applications/screen-ocr.desktop"

cmd_install_shortcut() {
  mkdir -p "$(dirname "$DESKTOP_FILE")"
  cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=Screen OCR & QR
Exec=$SCRIPT_PATH capture
Icon=edit-find-replace
NoDisplay=true
StartupNotify=false
X-KDE-GlobalAccel-CommandShortcut=true
EOF
  kbuildsycoca6 --noincremental >/dev/null 2>&1 || true
  # flags=6: SetPresent|NoAutoloading; Qt::META|Qt::SHIFT|Qt::Key_T = 301989972
  busctl --user call org.kde.kglobalaccel /component/screen_ocr_desktop org.kde.kglobalaccel.Component cleanUp >/dev/null 2>&1 || true
  busctl --user call org.kde.kglobalaccel /kglobalaccel org.kde.KGlobalAccel doRegister as 4 "screen-ocr.desktop" "_launch" "Screen OCR & QR" "Screen OCR & QR" >/dev/null 2>&1 || true
  busctl --user call org.kde.kglobalaccel /kglobalaccel org.kde.KGlobalAccel setShortcut asaiu 4 "screen-ocr.desktop" "_launch" "Screen OCR & QR" "Screen OCR & QR" 1 301989972 6 >/dev/null 2>&1 || true
  kwriteconfig6 --file kglobalshortcutsrc --group "services" --group "screen-ocr.desktop" --key "_launch" "Meta+Shift+T"
  echo "Installed Meta+Shift+T shortcut -> $SCRIPT_PATH capture"
}

cmd_remove_shortcut() {
  busctl --user call org.kde.kglobalaccel /kglobalaccel org.kde.KGlobalAccel unregister ss "screen-ocr.desktop" "_launch" >/dev/null 2>&1 || true
  rm -f "$DESKTOP_FILE"
  kwriteconfig6 --file kglobalshortcutsrc --group "services" --group "screen-ocr.desktop" --key "_launch" --delete 2>/dev/null || true
  kbuildsycoca6 --noincremental >/dev/null 2>&1 || true
  echo "Removed Meta+Shift+T shortcut."
}

case "${1:-capture}" in
  install-shortcut) cmd_install_shortcut; exit 0 ;;
  remove-shortcut) cmd_remove_shortcut; exit 0 ;;
esac

exec python3 - "$@" <<'PY'
from __future__ import annotations

import argparse
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile


def notify(title: str, body: str, icon: str = "edit-copy", enabled: bool = True) -> None:
    if not enabled or not shutil.which("notify-send"):
        return
    preview = body.replace("\n", " ").strip()
    if len(preview) > 140:
        preview = preview[:137] + "..."
    subprocess.run(
        ["notify-send", "-a", "Screen OCR", "-i", icon, "-t", "3500", title, preview],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def copy_clipboard(text: str) -> str:
    """Prefer KDE Klipper D-Bus so clipboard persists even when kglobalaccel ends the transient cgroup."""
    if os.environ.get("SCREEN_OCR_SKIP_KLIPPER", "0") != "1" and shutil.which("busctl"):
        res = subprocess.run(
            [
                "busctl", "--user", "call",
                "org.kde.klipper", "/klipper",
                "org.kde.klipper.klipper", "setClipboardContents",
                "s", text,
            ],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if res.returncode == 0:
            return "klipper"

    if shutil.which("wl-copy"):
        subprocess.run(["wl-copy"], input=text, text=True, check=False)
        return "wl-copy"

    return "none"


def decode_qr(image: pathlib.Path) -> str:
    if not shutil.which("zbarimg"):
        return ""
    res = subprocess.run(
        ["zbarimg", "--quiet", "--raw", str(image)],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode == 0:
        return res.stdout.strip()
    return ""


def preprocess_for_ocr(image: pathlib.Path, work_dir: pathlib.Path) -> pathlib.Path:
    """Auto-invert dark-mode captures and upscale tiny regions for crisp tesseract accuracy."""
    if not shutil.which("magick"):
        return image
    probe = subprocess.run(
        ["magick", "identify", "-format", "%w %h %[fx:mean]", f"{image}[0]"],
        capture_output=True,
        text=True,
        check=False,
    )
    if probe.returncode != 0 or not probe.stdout.strip():
        return image
    try:
        parts = probe.stdout.strip().split()
        w, mean_lum = int(parts[0]), float(parts[2])
    except Exception:
        return image

    ops: list[str] = ["-colorspace", "Gray"]
    if mean_lum < 0.45:
        ops.append("-negate")
    if w < 900:
        ops += ["-filter", "Lanczos", "-resize", "200%"]
    ops += ["-bordercolor", "white", "-border", "16"]

    out = work_dir / "ocr_prep.png"
    res = subprocess.run(
        ["magick", f"{image}[0]", *ops, str(out)],
        capture_output=True,
        check=False,
    )
    return out if res.returncode == 0 and out.is_file() else image


def run_ocr(image: pathlib.Path, lang: str, work_dir: pathlib.Path) -> str:
    if not shutil.which("tesseract"):
        print("[screen-ocr] ERROR: tesseract not found", file=sys.stderr)
        sys.exit(1)
    prep = preprocess_for_ocr(image, work_dir)
    res = subprocess.run(
        ["tesseract", str(prep), "stdout", "-l", lang, "--psm", "6"],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        return ""
    lines = [ln.rstrip() for ln in res.stdout.splitlines()]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines)


def capture_region(dest: pathlib.Path) -> bool:
    if not shutil.which("spectacle"):
        print("[screen-ocr] ERROR: spectacle not found", file=sys.stderr)
        sys.exit(1)
    res = subprocess.run(
        ["spectacle", "-b", "-n", "-r", "-o", str(dest)],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return res.returncode == 0 and dest.is_file() and dest.stat().st_size > 0


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="screen-ocr",
        description="Capture a screen region (or read an image), decode QR/barcodes or run OCR, and copy to clipboard.",
    )
    parser.add_argument(
        "mode",
        nargs="?",
        default="capture",
        choices=("capture", "file"),
        help="Capture interactively with spectacle (default) or read an existing image file",
    )
    parser.add_argument("path", nargs="?", help="Image path when mode is 'file'")
    parser.add_argument("-l", "--lang", default="tur+eng", help="Tesseract language(s) (default: tur+eng)")
    parser.add_argument("--qr-only", action="store_true", help="Only attempt QR/barcode decoding")
    parser.add_argument("--ocr-only", action="store_true", help="Skip QR decoding and only run OCR")
    parser.add_argument("--no-copy", action="store_true", help="Do not copy result to clipboard")
    parser.add_argument("--no-notify", action="store_true", help="Suppress desktop notification")
    args = parser.parse_args(sys.argv[1:])

    with tempfile.TemporaryDirectory(prefix="screen-ocr-") as tmp:
        work_dir = pathlib.Path(tmp)
        if args.mode == "file":
            if not args.path:
                parser.error("mode 'file' requires an image path")
            img = pathlib.Path(args.path).expanduser().resolve()
            if not img.is_file():
                print(f"[screen-ocr] ERROR: File not found: {img}", file=sys.stderr)
                sys.exit(1)
        else:
            img = work_dir / "capture.png"
            if not capture_region(img):
                sys.exit(0)

        kind = ""
        text = ""
        if not args.ocr_only:
            qr = decode_qr(img)
            if qr:
                kind = "QR"
                text = qr

        if not text and not args.qr_only:
            ocr = run_ocr(img, args.lang, work_dir)
            if ocr:
                kind = "OCR"
                text = ocr

        if not text:
            notify("Screen OCR", "Metin veya QR kod bulunamadı.", icon="dialog-warning", enabled=not args.no_notify)
            sys.exit(0)

        if not args.no_copy:
            copy_clipboard(text)

        title = "QR Kopyalandı" if kind == "QR" else "OCR Kopyalandı"
        notify(title, text, enabled=not args.no_notify)
        print(text)


if __name__ == "__main__":
    main()
PY
