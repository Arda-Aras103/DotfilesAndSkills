---
name: reverse-inspect
description: Evidence-based reverse engineering and binary or bundle inspection using REA (rea-agents CLI), Ghidra, goblin, and static analysis tools for ELF, PE, Mach-O, Electron asar, JS bundles, APKs, and HAR captures. Triggers include reverse engineer, binary incele, exe analiz, elf incele, asar ac, rea ile bak, decompile et, kapali kaynak incele.
user-invocable: true
metadata:
  type: workflow
  version: "1.5"
---

# Reverse Inspect (REA Workflow)

Evidence-based static analysis and reverse engineering of binaries, Electron/JS bundles, mobile packages, custom blobs, and network captures using **REA (`rea-agents`)** and standard Linux tools.

## When

Inspecting, decompiling, tracing, or reversing a closed-source binary (`.elf`, `.exe`, `.so`, `.dll`, Mach-O), Electron `.asar`, AppImage, JS bundle, `.apk`, `.wasm`, `.dat`/`.bin`, or `.har` capture.

## Workflow

Read `references/inspection-guide.md` for per-target inspection checklists and the report template.

1. **Identify Format & Inspect:** Follow the matching target checklist in `references/inspection-guide.md` (`file`, `readelf`, `nm`, `strings`, `binwalk`, etc.).
2. **Run REA CLI:** Invoke on demand via `npx`:
   ```bash
   npx -y rea-agents doctor
   npx -y rea-agents inspect "<target-path>"
   ```
3. **Preserve Evidence Provenance:** Back every architectural claim with a concrete symbol name, function address/offset, IPC channel string, or extracted file path. Mark unverified stripped logic `Kanıt bulunamadı (stripped)`.

## Output

Use the concise `# Tersine Mühendislik Raporu: [Hedef]` layout in `references/inspection-guide.md` in the user's language.

## Constraints

- Static analysis and controlled inspection only; never execute untrusted binaries directly on the host without explicit user instruction and sandboxing.
- Never invent symbol names, offsets, or API endpoints (`Veri bulunamadı`).
