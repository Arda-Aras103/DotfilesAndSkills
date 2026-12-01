---
name: kde-tokyo-rice
description: KDE Plasma 6 Wayland Hyprland-style desktop ricing and Tokyo Night theme unification across KWin panels GTK Flatpak Kitty Zed Zen Browser TUI tools Rust egui apps and WebExtensions with paired rice and revert scripts. Triggers include rice, tokyo night, kde rice, plasma rice, kwin kural, baslik cubugu kaldir, no titlebar, panel colorizer, zen rice, zed rice, userChrome.css, kquicklook tema, tema uygula, tema geri al, plymouth tema, boot ekrani, lock screen, kilit ekrani, sddm tema.
user-invocable: true
metadata:
  type: workflow
  version: "1.5"
---

# KDE Plasma 6 Wayland & Tokyo Night Rice

Maintains a Hyprland-style **KDE Plasma 6 (Wayland)** desktop and unified **Tokyo Night** theme across system configs, terminal/editor tools, Rust `egui` apps, GTK/Flatpak, and Zen Browser extensions—always with paired, idempotent `*-rice.sh` and `*-revert.sh` scripts. *(For session crash, PowerDevil, or network/service diagnostics, use `fedora-sysadmin`.)*

## When

Adding themed configs, updating Plasma 6 / KWin rules, theming native apps or Zen WebExtensions, adjusting Plymouth/lock-screen themes, or fixing visual/ricing regressions.

## Workflow

Read `references/palette-and-rules.md` for canonical hex/RGB tokens and per-component implementation rules.

1. **Apply Canonical Tokens:** Use only the Tokyo Night palette in `references/palette-and-rules.md` across KWin, GTK, Zed, Zen, TUI, and `egui` targets.
2. **Edit Safely:** Merge config files non-destructively (strip JSONC in Zed, use `>>> rice-zen >>>` markers in Zen, preserve `version="1"` in `dolphinui.rc`, guard one-time `*.rice.bak` backups).
3. **Ship Paired Scripts:** Pair every `scripts/<area>-rice.sh` with `scripts/<area>-revert.sh` wired into `scripts/apply-all.sh` and `scripts/revert-all.sh`. Keep Cargo build dirs in `~/.cache/projects-rice-target`.

## Output

Concise summary in user's language with clickable `file://` links and single-line **Uygula** / **Geri Al** commands. Report skipped checks honestly.

## Constraints

- Preserve existing DOM IDs, CSS class names, message types, and tested text behavior when re-theming apps/extensions.
- Always back up existing user configs once before overwriting; `*-revert.sh` must never delete tracked workspace source directories.
