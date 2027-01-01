# Global Standalone Agent CLI Tooling

When coding or debugging in any directory, proactively use these installed `~/.local/bin/` CLIs without asking the user to run them:
- `ctx7 search "<query>"` (or `ctx7 library` + `ctx7 docs`) for up-to-date SDK/crate/framework docs before guessing APIs.
- `xh` for quick HTTP/API endpoint checks instead of verbose `curl`.
- `stern` for multi-pod Kubernetes logs and `kubie` for isolated K8s contexts/namespaces.
- `repomix --style xml --compress` (output to `/tmp/`) when a scoped repo snapshot is needed.
