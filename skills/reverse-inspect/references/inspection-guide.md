# Reverse Inspect — Target Analysis Guide

## Per-Target Inspection Checklist
- **Native Binary (`ELF` / `PE` / `Mach-O`):** Headers, architecture, dynamic libs, and symbols (`file`, `readelf -d`, `nm -D`, `strings`, or `rea`).
- **Electron / Desktop Bundle (`.asar` / AppImage / `.deb`):** List/extract contents, inspect `package.json`, main/preload entry points, and IPC channels (`ipcMain` / `ipcRenderer`).
- **Web / JS Bundle & Network (`.har` / Sourcemaps):** API endpoints, auth headers, and module dependency graphs.
- **Mobile / Bytecode (`.apk` / `.wasm`):** Manifest, permissions, and decompiled classes via `rea` / `jadx`.
- **Custom Asset Blobs (`.dat` / `.bin` / containers):** Scan for embedded signatures (`RIFF`/`WAVE`, `PNG`, `OGG`, `PK`, `SQLite`) via `binwalk` or a short Python offset-carving script; check unused assets and temp-file side effects.
- **Hidden Debug Modes & USB/HID Protocols:** Search strings, resources, CLI flags, and config/registry keys in PE/ELF binaries for leftover dev menus; for USB/HID peripherals, map init handshakes, control opcodes, and readbacks via `lsusb -v`, `usbmon`/Wireshark, or `hidraw`.

## Report Template
`# Tersine Mühendislik Raporu: [Hedef]`
- **Dosya Tipi, Koruma & Analiz Motoru:** Format, stripped/obfuscated status, engine used.
- **1. Giriş Noktaları & Mimari Harita:** Entrypoint/Main, key symbols/modules, external libs.
- **2. Kanıt Tabanlı Bulgular:** `[Bulgu]` → `Kanıt (Sembol / Offset / String / Path)`.
- **3. Yeniden Uygulama Notları:** 2–3 step clean reimplementation outline (when relevant).
