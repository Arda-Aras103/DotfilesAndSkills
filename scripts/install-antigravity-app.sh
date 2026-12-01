#!/usr/bin/env bash
set -euo pipefail

INSTALL_DIR="${HOME}/.local/opt/antigravity"
BIN_LINK="${HOME}/.local/bin/antigravity-app"
DESKTOP_FILE="${HOME}/.local/share/applications/antigravity.desktop"
SRC="${1:-${HOME}/Downloads/Antigravity-x64}"

if [[ "${1:-}" == "--uninstall" ]]; then
  rm -rf "${INSTALL_DIR}" "${BIN_LINK}" "${DESKTOP_FILE}"
  command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "${HOME}/.local/share/applications" || true
  echo "Antigravity App temizce kaldirildi."
  exit 0
fi

if [[ ! -e "${SRC}" ]]; then
  echo "Hata: Kaynak bulunamadi: ${SRC}" >&2
  echo "Kullanim: bash $0 [~/Downloads/Antigravity-x64]" >&2
  exit 1
fi

mkdir -p "${HOME}/.local/opt" "${HOME}/.local/bin" "${HOME}/.local/share/applications"
rm -rf "${INSTALL_DIR}"
mkdir -p "${INSTALL_DIR}"

if [[ -d "${SRC}" ]]; then
  cp -a "${SRC}/." "${INSTALL_DIR}/"
elif [[ "${SRC}" == *.tar.gz || "${SRC}" == *.tgz ]]; then
  tar -xzf "${SRC}" -C "${INSTALL_DIR}" --strip-components=1
elif [[ "${SRC}" == *.AppImage ]]; then
  cp -a "${SRC}" "${INSTALL_DIR}/antigravity.AppImage"
  chmod +x "${INSTALL_DIR}/antigravity.AppImage"
else
  echo "Hata: Desteklenmeyen kaynak turu: ${SRC}" >&2
  exit 1
fi

BIN_PATH=""
for candidate in \
  "${INSTALL_DIR}/antigravity" \
  "${INSTALL_DIR}/Antigravity" \
  "${INSTALL_DIR}/antigravity-app" \
  "${INSTALL_DIR}/antigravity.AppImage"; do
  if [[ -x "${candidate}" ]]; then
    BIN_PATH="${candidate}"
    break
  fi
done

if [[ -z "${BIN_PATH}" ]]; then
  echo "Hata: ${INSTALL_DIR} icinde calistirilabilir dosya bulunamadi:" >&2
  ls -la "${INSTALL_DIR}" >&2
  exit 1
fi

ICON_PATH="$(find "${INSTALL_DIR}" -maxdepth 4 -type f \( -name '*antigravity*.png' -o -name '*antigravity*.svg' -o -name 'icon.png' \) 2>/dev/null | head -n 1 || true)"
[[ -z "${ICON_PATH}" ]] && ICON_PATH="applications-development"

ln -sf "${BIN_PATH}" "${BIN_LINK}"

cat > "${DESKTOP_FILE}" <<EOF
[Desktop Entry]
Name=Antigravity
Comment=Google Antigravity Desktop App
Exec=${BIN_LINK} --ozone-platform-hint=auto %U
Icon=${ICON_PATH}
Terminal=false
Type=Application
Categories=Development;IDE;
StartupNotify=true
StartupWMClass=antigravity
EOF

command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "${HOME}/.local/share/applications" || true

echo "Kurulum tamamlandi:"
echo "  Dizin   : ${INSTALL_DIR}"
echo "  Komut   : ${BIN_LINK}"
echo "  Kisayol : ${DESKTOP_FILE}"
echo "  Ikon    : ${ICON_PATH}"
