# KDE Plasma 6 Wayland & Tokyo Night Reference

## 1. Canonical Tokyo Night Palette
| Token Role | Hex | `egui::Color32` RGB |
|---|---|---|
| Canvas / Background | `#1a1b26` | `(26, 27, 38)` |
| Surface / Panel / Code BG | `#16161e` | `(22, 22, 30)` |
| Card / Input / Button BG | `#24283b` | `(36, 40, 59)` |
| Active / Selected Surface | `#283457` (hover `#33467c`) | `(40, 52, 87)` / `(51, 70, 124)` |
| Borders (Subtle / Strong) | `#2f3549` / `#3b4261` | `(47, 53, 73)` / `(59, 66, 97)` |
| Text (Primary / Secondary / Muted) | `#c0caf5` / `#a9b1d6` / `#565f89` | `(192, 202, 245)` / `(169, 177, 214)` / `(86, 95, 137)` |
| Accent Blue / Hover Blue | `#7aa2f7` / `#89b4fa` | `(122, 162, 247)` |
| Cyan / Green / Amber / Red | `#7dcfff` / `#9ece6a` / `#e0af68` / `#f7768e` | `(125, 207, 255)` / `(158, 206, 106)` / `(224, 175, 104)` / `(247, 118, 142)` |

## 2. KDE Plasma 6 (Wayland), KXMLGUI, Plymouth & SDDM
- **Window Rules (`~/.config/kwinrulesrc`):** Plasma 6 uses `[General] Order=` (or legacy `rules=`/`count=`) and `decorationpolicy=none` + `decorationpolicyrule=2` (fallback `noborder=true`). Match by `Description` or stable section ID; never clobber existing rules.
- **Wayland Focus & Always-On-Top (`kquicklook`):** `wmclassmatch=1`, `fsplevel=0` (`fsplevelrule=2`), `acceptfocus=true` (`acceptfocusrule=2`), `above=true` (`aboverule=2`), `skiptaskbar=true` (`skiptaskbarrule=2`); reload via `busctl` / `dbus-send` `org.kde.KWin.reconfigure`.
- **KXMLGUI (`dolphinui.rc`):** Shortcut-only overrides MUST keep `version="1"` and omit `<MenuBar>`/`<ToolBar>` so Dolphin merges `<ActionProperties>` without wiping menus.
- **Panel Island & Schemes:** Floating 34px top panel (`luisbocanegra.panel.colorizer` `hideWidget=true`, `1x4` pager, 24h digital clock); apply schemes via `plasma-apply-colorscheme`.
- **Boot & Lock Themes:** Stage Plymouth under `configs/plymouth/<theme>/` with `scripts/plymouth-<theme>-{rice,revert}.sh` (revert restores `bgrt` via `plymouth-set-default-theme -R`). Lock/SDDM scripts support `--lock-only` when keeping `plasmalogin.service`, default greeter to `sddm-x11` on NVIDIA Wayland, and hide QML virtual-keyboard buttons.

## 3. Editors, Browsers & GTK/Flatpak
- **Zed (`~/.config/zed/settings.json`):** Strip JSONC comments (`//`, `/* */`) and trailing commas before `json.loads`; merge `One Dark`, `JetBrainsMono Nerd Font`, and `experimental.theme_overrides`.
- **Zen Browser:** Discover profiles across `~/.zen`, `~/.var/app/app.zen_browser.zen/.zen`, `~/.var/app/io.github.zen_browser.zen/.zen`. Wrap `user.js` & `chrome/{userChrome,userContent}.css` in `>>> rice-zen >>>` / `<<< rice-zen <<<`. Repackage `.xpi` via Python `zipfile` in `mktemp -d`, read `gecko.id`, back up once, clear `startupCache` when Zen is closed.
- **GTK3 / GTK4 & Flatpak:** `adw-gtk3-theme` + `org.gtk.Gtk3theme.adw-gtk3-dark`, `@define-color` overrides in `~/.config/{gtk-3.0,gtk-4.0}/gtk.css`, `kwriteconfig6 --file kdeglobals --group General --key gtkTheme adw-gtk3-dark`, and Flatpak `:ro` overrides via `flatpak override --user`.

## 4. Script Architecture & Backup Rules
- Wire every `scripts/<area>-{rice,revert}.sh` pair into `scripts/apply-all.sh` and `scripts/revert-all.sh`.
- Guard one-time backups: `[[ -f "$f" && ! -f "$f.rice.bak" ]]`.
- Set `CARGO_TARGET_DIR="${XDG_CACHE_HOME:-$HOME/.cache}/projects-rice-target"` so Cargo artifacts stay outside source trees.
- `*-revert.sh` cleans only host configs/packages—never delete tracked workspace sources (e.g., `configs/hypr/**`).
