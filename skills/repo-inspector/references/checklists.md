# Repo Inspector — Onboarding & Pre-Release Checklists

## Mode 1 — Codebase Onboarding Card
- `# [Repo Name](URL)`
- **Dil & Runtime / Paket Yöneticisi / Mimari Tip** (Monorepo, service, CLI, library)
- **Dizin Yapısı & Giriş Noktaları** (via `python3 scripts/agent_doctor.py code-graph <target_dir>` on local repos)
- **Geliştirici Komutları:** `Kurulum`, `Çalıştırma`, `Test` (verified from `Makefile`, manifests, `.github/workflows/`, `README.md`)
- **Katkı & Başlangıç Rehberi:** 3-step request/data flow, 2–3 starter files, caveats.

## Mode 2 — Pre-Release Polisher Checklist
- **Git & File Hygiene:** `.gitignore` covers `target/`, `dist/`, `bin/`, `__pycache__/`, `.env`, `.DS_Store`; zero leaked keys or hardcoded local paths; shell/install scripts are `chmod +x`.
- **Deep Logic & Security Pass (Elephant-Goldfish):** Inspect specs, entry points, privileged helpers, and network/shell boundaries fresh—hunting logic bugs, race conditions, unverified binary downloads, or permission leaks linters miss.
- **Scope & Bloat (`ponytail` YAGNI):** Flag dead code and unused abstractions. If systemic shallow wrappers or module-boundary redesign is needed, hand off to `improve-codebase-architecture`.
- **Build, Tests & Reproducibility:** Local tests/linters pass (`cargo test`, `go test ./...`, `pytest`); 1-step local run command (`docker compose up` or minimal dev command).
- **CI/CD, Metadata & English README:** Package `version`/`license`/`repository`, `LICENSE`, `.github/workflows/` release targets, clean English `README.md` (1-sentence value prop, architecture diagram, demo/GIF, Installation, Usage, License).

## Mode 2 Report Format
`# Pre-Flight Release Raporu: [Repo Adı]` → `Proje Tipi`, `Yayın Durumu: HAZIR | DÜZELTME GEREKİYOR | YAYINLANAMAZ`, checklists (`Git & Dosya Hijyeni`, `Derleme & Test`, `CI/CD & Metadata`, `Dokümantasyon`), and copy-paste `Gerekli Düzeltme Komutları`.
