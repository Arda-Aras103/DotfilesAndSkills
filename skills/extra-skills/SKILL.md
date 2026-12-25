---
name: extra-skills
description: On-demand router for infrequent skills — KDE rice, reverse engineering, verify-app harness, code audit/deslop, Fedora sysadmin, and agent audit (tema, reverse, verify-app, deslop, kod incele, fedora, ajan denetimi).
user-invocable: false
metadata:
  type: router
  version: "2.1"
---

# On-Demand Skills Router

Skills below live outside `.agents/skills/` (in `.agents/on-demand/`) so they cost zero prompt tokens until needed. When a request matches one, immediately `read_file` its `SKILL.md` and follow it directly:

- **KDE Plasma 6 / Tokyo Night / Rei rice (`tema uygula/geri al`, `rice`, `plymouth`, `sddm`):** `.agents/on-demand/kde-tokyo-rice/SKILL.md`
- **Reverse engineering / binary & bundle inspection (`binary incele`, `decompile`, `elf`, `asar`, `apk`, `har`):** `.agents/on-demand/reverse-inspect/SKILL.md`
- **Project verification skill / test harness (`dogrulama skilli`, `verify-app`, `test harness olustur`):** `.agents/on-demand/create-verification-skill/SKILL.md`
- **Code audit / branch diff deslop / repo review (`deslop`, `kod/branch/mimari/repo/release incele`):** `.agents/on-demand/code-audit/SKILL.md`
- **Fedora Linux & KDE Wayland diagnostics (`fedora`, `eduroam`, `systemd`, `dotfiles`, `flatpak`, `mime`):** `.agents/on-demand/fedora-sysadmin/SKILL.md`
- **Agent retrospective, friction audit & skill workshop (`retrospective`, `ajan denetimi`, `skill yap/duzelt/degerlendir`):** `.agents/on-demand/agent-meta/SKILL.md`
