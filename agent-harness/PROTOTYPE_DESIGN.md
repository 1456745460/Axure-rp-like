# Prototype Design CLI SOP

Agent-native CLI for the Axure-like prototype editor in this repository.

## Backend

Do not reimplement the editor. Project files are the editor document JSON (`name`, `tree`, `pages`, `currentPageId`). Widget defaults and HTML export call Node:

```
node utils/bridge.mjs types|defaults <type>|export
```

`export` reads the project JSON on stdin and prints `buildExportHtml(project)`.

Required: Node.js, repository `src/utils/exportHtml.js`. Override the repo root with `PROTOTYPE_DESIGN_ROOT` if the package is not installed from this tree.

## State

- Project file: editor document only.
- Undo/redo (max 60): `~/.cli-anything/prototype-design/sessions/`, never next to the project JSON.
- One-shot mutations auto-save unless `--dry-run`. REPL does not auto-save.

## Commands

`project`, `page`, `tree`, `widget`, `export html`, `undo`, `redo`, `status`. No subcommand opens the REPL.
