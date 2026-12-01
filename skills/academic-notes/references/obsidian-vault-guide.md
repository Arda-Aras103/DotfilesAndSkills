# Obsidian Vault Guide (Plugin-Free) & NotebookLM Sync

## 1. Vault Conventions (`notes/`)
- **Canonical Link Format:** Always use standard relative Markdown links (`[Topic](./topic.md)`) for internal vault links. Only use Obsidian `[[wikilinks]]` if the user explicitly requests them (escape pipes inside tables as `[[Note\|Alias]]`; links resolve by filename, not `aliases`).
- **Callouts:** `> [!note|tip|warning|important|info|example|bug|danger|question|abstract|todo]` (append `-` to collapse by default, `+` to expand).
- **Embeds & Highlights:** `![[image.png|500]]`, `![[document.pdf#page=3]]`, `==highlight==`, comments `%%hidden%%`, Mermaid diagrams (quote labels containing `()`/`[]`; no HTML tags), KaTeX math (`$...$` / `$$...$$`).
- **Tags:** Must contain at least one non-numeric char (`#1984book` valid, `#1984` invalid); nested `#topic/subtopic`.

## 2. Native Obsidian Bases (`.base` YAML in `notes/views/`)
- Top-level keys: `filters` (`and`/`or`/`not` or single expression), `formulas`, `properties`, `summaries`, `views` (`table` | `cards` | `list` | `map` | `kanban`).
- **Critical `properties:` Gotcha:** Always prefix frontmatter keys with `note.` under top-level `properties:` (e.g., `note.course: { displayName: "Ders" }`)—Obsidian ignores bare keys there and shows the raw name. Bare keys (`course`) work in `filters`, `order`, `groupBy`, `sort`.
- **File properties:** `file.name`, `file.basename`, `file.path`, `file.folder`, `file.mtime`, `file.tags`, `file.links`, `file.inFolder("10-courses")`, `file.hasTag("tag")`. Avoid `file.backlinks` (slow/stale).
- **Duration Gotcha:** Subtracting dates returns a `Duration` (never `.round()` directly—access `.days` first: `(date(due) - today()).days.round(0)`).

## 3. JSON Canvas (`.canvas`, Spec 1.0)
- Root JSON: `{"nodes": [], "edges": []}`. Write directly with a JSON serializer (escape `\"` and use `\n`, never literal `\\n`).
- Node required fields: `id` (unique 16-char lowercase hex), `type` (`text` | `file` | `link` | `group`), `x`, `y`, `width`, `height` (+ `text`, `file`+optional `subpath`, `url`, or `label`; optional `color` `"1"`–`"6"` or hex). Space nodes 50–100px apart.
- Edge required fields: `id`, `fromNode`, `toNode` (must reference existing node IDs; optional `fromSide`/`toSide`: `top|right|bottom|left`, `fromEnd`/`toEnd`: `none|arrow`, `label`, `color`).
- Validate JSON parseability, unique IDs, and edge referential integrity after editing.

## 4. NotebookLM Bridge (Google Docs In-Place Sync)
- Target Drive folder: `NotebookLM Kaynakları` (ID: `1w2QkIyuhpLU1_VIFz3PNLnYQNLmTrMQs`).
- List existing docs first: `gdrive readonly ls 1w2QkIyuhpLU1_VIFz3PNLnYQNLmTrMQs --json`.
- Update in place if `<Title>` exists (preserves NotebookLM Drive Sync):
  `gdocs mutate import-md <local.md> --update <DOC_ID> --auto-fit-tables`
- Create once if missing:
  `gdocs mutate import-md <local.md> --title "<Title>" --folder 1w2QkIyuhpLU1_VIFz3PNLnYQNLmTrMQs --auto-fit-tables`
- Return both the clickable Google Doc `Link:` and the local `file://` link.
