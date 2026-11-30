---
name: cli-anything-prototype-design
description: Build and export Axure-like prototype JSON via CLI. Use when an agent must create pages, place Element Plus widgets, or export offline HTML without opening the editor GUI.
---

# cli-anything-prototype-design

Install from this repo:

```bash
cd agent-harness
pip install -e .
```

Requires Node.js and the prototype_design source tree (`src/utils/exportHtml.js`). Set `PROTOTYPE_DESIGN_ROOT` if the package is not installed from that tree.

## Commands

```bash
cli-anything-prototype-design --json project new -o app.json --name 登录稿
cli-anything-prototype-design --json --project app.json page add 列表
cli-anything-prototype-design --json --project app.json tree add-folder 后台
cli-anything-prototype-design --json --project app.json widget types
cli-anything-prototype-design --json --project app.json widget add button --x 24 --y 40 --set text=保存
cli-anything-prototype-design --json --project app.json widget set <id> --set text=提交
cli-anything-prototype-design --json --project app.json export html app.html
cli-anything-prototype-design --json --project app.json undo
cli-anything-prototype-design --json --project app.json status
```

No subcommand starts the REPL. `--dry-run` skips saving. Existing files are not overwritten unless `--overwrite`.

## Document

Project JSON is exactly `name`, `tree`, `pages`, `currentPageId`. Undo lives in `~/.cli-anything/prototype-design/sessions/`.

Export calls the editor's `buildExportHtml`. Do not invent HTML in the agent.

## Agent notes

- Always pass `--json`.
- On error, stderr is `{"ok": false, "error": "..."}` when `--json` is set.
- `widget add` types come from the editor library; unknown types fail.
- `--set key=value` updates props. JSON values are parsed (`--set checked=true`).
