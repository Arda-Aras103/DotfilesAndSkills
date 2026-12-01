# Fedora Sysadmin — Diagnostic Playbook

## Mode 1 — Layer-by-Layer Diagnostics
- **Wi-Fi / Hardware (`rtw89` / `eduroam`):** NetworkManager 802.1X PEAP/MSCHAPv2 config, `/etc/modprobe.d/rtw89.conf` (`disable_ps_mode`, ASPM flags).
- **DNS / Routing:** `resolvectl status`, `systemd-resolved` DNSOverTLS, `ip route` / `ip neigh`.
- **Shell / Services / D-Bus:** `atuin` `PROMPT_COMMAND` & SQLite locks, `systemctl --user`, `busctl` / `journalctl`.
- **Session / Display Manager & Wayland Ordering:**
  - 90s Plasma Wayland/NVIDIA logouts (`sddm-wayland-plasma` `sddm-helper exited with 2`): prefer Fedora native `plasmalogin.service` or `sddm-x11`; diagnose via `scripts/diagnose-session-crash.sh`, `journalctl --user -b 0`, `loginctl list-sessions`.
  - Wayland user-service races (e.g., `espanso.service` `NoCompositor`): systemd drop-in `After=graphical-session.target plasma-kwin_wayland.service` + `PartOf=graphical-session.target`.
- **PowerDevil / Backlight & Virtual Keyboard:**
  - Post-lock brightness drops: inspect `/sys/class/backlight/*` (`brightness` vs `actual_brightness`), set `DimDisplayWhenIdle=false` in `powerdevilrc`, and add `Environment=POWERDEVIL_NO_DDCUTIL=1` drop-in when `/dev/i2c-*` `EACCES` breaks DDC/CI.
  - System-wide virtual keyboard toggle: `scripts/vkbd-off.sh` / `scripts/vkbd-on.sh` (`kwinrc` + greeter `InputMethod=`).

## Mode 2 — Dotfile & Secret Audit
- Run bundled read-only script: `./.agents/skills/fedora-sysadmin/scripts/audit_dotfiles.sh <target_dir>`
  - Checks: secret/token patterns (`file:line` only, masked), broken symlinks (`find -L ~ -maxdepth 3 -type l`), `bash -n` syntax, duplicate `.bashrc` aliases.
- Verify `$PATH` edits avoid duplicates/unquoted expansions and `scripts/*.sh` include `set -euo pipefail`.
- Report findings by severity (`Kritik / Uyarı / İyileştirme`) with minimal diffs.
