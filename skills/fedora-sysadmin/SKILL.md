---
name: fedora-sysadmin
description: Fedora Linux and KDE Plasma Wayland system diagnostics, network and rtw89 Wi-Fi fixes, systemd and D-Bus troubleshooting, GNU Stow symlink audits, and shell dotfile secret checks. Triggers include fedora ayar, wifi yavas, eduroam baglan, modprobe ayar, systemd servis, atuin fix, plasma ayar, d-bus kontrol, dotfile audit, stow kontrol, bashrc kontrol, broken symlink, secret check, parlaklik dusuyor, sanal klavye, oturum kapaniyor, sddm hata, powerdevil, espanso fix.
user-invocable: true
metadata:
  type: workflow
  version: "2.4"
---

# Fedora Sysadmin & Dotfile Doctor

Diagnostics and fixes for Fedora Linux, networking, systemd/D-Bus, KDE Plasma Wayland crashes/PowerDevil, and dotfile/secret audits. *(For visual theming, KWin rice, or SDDM/Plymouth themes, use `kde-tokyo-rice`.)*

## When & Modes

- **Mode 1 — System & Network Diagnostics:** `eduroam`, `rtw89`, `systemd-resolved`, `systemd` user/system services (`espanso`), `atuin`, D-Bus, Plasma Wayland/SDDM logouts, PowerDevil brightness drops, or virtual-keyboard suppression.
- **Mode 2 — Dotfile, Shell & Secret Audit:** Auditing `.bashrc`, `.profile`, `.gitconfig`, GNU Stow symlinks, `$PATH`, alias collisions, or secret leaks.

## Workflow

Read `references/diagnostics.md` for layer-specific diagnostic commands and playbooks.

### Mode 1 — System & Network Diagnostics
1. Pinpoint the failing layer using `references/diagnostics.md`.
2. Provide copy-paste single-line diagnostic/fix commands (`cat << 'EOF' | sudo tee ...` for root files), always paired with an exact **Geri Alma (Rollback)** command.

### Mode 2 — Dotfile & Secret Audit
1. Run `./.agents/skills/fedora-sysadmin/scripts/audit_dotfiles.sh <target_dir>`.
2. Check `$PATH` hygiene and `set -euo pipefail` in `scripts/*.sh`; report by severity (`Kritik / Uyarı / İyileştirme`) with minimal diffs.

## Output

Concise root-cause summary + copy-paste single-line **Teşhis / Düzeltme** and **Geri Alma (Rollback)** commands.

## Constraints

- Never recommend `chmod 777` or permanently disabling SELinux/firewalld without explicit warning.
- Never print raw private keys, tokens, or passwords; always mask values.
- Read-only by default; never overwrite user dotfiles or `/etc/` files without rollback steps.
