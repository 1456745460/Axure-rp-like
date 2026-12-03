# Prototype Design CLI SOP

Agent-native CLI for the Axure-like prototype editor in this repository.

## Backend

Do not reimplement the editor. Project files are the editor document JSON
(`name`, `tree`, `pages`, `currentPageId`, optional `theme`, `defaultStyles` and `customCss`). Widget
defaults and HTML export call Node:

```
node utils/bridge.mjs types|types-full|defaults <type>|icons|export
```

`export` reads `{"project": {...}, "options": {...}}` on stdin and prints
`buildExportHtml(project, options)`. Validation probes also go through the same
renderer (`options.probe`), so Python never estimates what only the browser knows.

Required: Node.js, repository `src/utils/exportHtml.js`. Override the repo root with
`PROTOTYPE_DESIGN_ROOT` if the package is not installed from this tree.

## State

- Project file: editor document only (plus optional `theme` design tokens, `defaultStyles`
  per-type style baseline and `customCss`; the editor preserves all three on save).
- Undo/redo (max 60) and the `current.json` pointer to the last created/opened project:
  `~/.cli-anything/prototype-design/sessions/`, never next to the project JSON.
- One-shot mutations auto-save unless `--dry-run`. REPL does not auto-save.

## Commands

`project` (`new/open/save/info/theme/styles/css/outline/diff/sync-chrome`), `page`
(`add/list/get/rename/switch/duplicate/delete/resize/clear/replace`), `tree`,
`widget` (`add/set/upsert/find/move/resize/order/clear/remove/list/batch/types/icons/styles`),
`layout`, `scaffold` (`admin/stats/table/form/state/field/modal`), `validate`
(`--overlap --render --allow-layer --ignore-widget --fail-on`), `export html|png`
(`--landing`, `--only`), `render` (one or more PNGs), `serve` (`--detach`), `undo`, `redo`,
`status`. No subcommand opens the REPL.

## Contracts

- `validate` issues carry `severity`; `ok = errorCount == 0`. Static checks cover
  geometry, table row overflow (honouring `props.cellPadding`) and dangling actions;
  `--render` adds real `scrollHeight/clientHeight` overflows from headless Chrome.
  `text_overflow` reads the widget's own `style.padding`/`style.lineHeight`.
  `--page` narrows both the static report and the probe; `--concurrency` (default 2)
  parallelises page probes and `--timeout` is per page; a page whose probe fails lands
  in `render.failures` instead of aborting the run.
- `upsert` keeps the old coordinates when `x`/`y` are omitted; `add`/`upsert`/`move`/`resize`
  report `clamped` + `final` when the canvas clamps them. A widget larger than the page
  keeps its requested coordinate on that axis (the box cannot slide), so `validate`
  reports `out_of_bounds`; `--grow-page` (batch: `growPage`) grows the canvas to the
  widget's bottom-right corner and reports `pageGrown`.
- `widget batch` ops may each carry `page` (id or name); any op failure becomes a
  `DocumentError` shaped `ops[3]（upsert tbl_x）失败：…` (never a Python traceback).
  `--prune PREFIX` removes widgets this batch did not touch; every successful result
  carries `id`, and `--quiet` only drops the `widget` payload.
- `project.theme` is exported as `:root{--fb-*}` CSS variables; widget `style` may use
  `var(--fb-primary)` and friends. Component tokens `buttonRadius/controlRadius/
  buttonHeight/controlHeight` cover button and control corners plus default heights;
  `defaultStyles[type]` pre-seeds per-type style (component default → defaultStyles → `--style`).
- Table appearance is themable: `props.variant` (`bordered`/`plain`/`zebra`) plus
  `headerBackground`, `cellPadding`, `borderColor`, `rowDivider` — no need to fall back to
  an `html` widget for a modern data table.
- `button`/`input`/`select`/`tag` accept `props.icon` (`input` also `suffixIcon`), so a
  search box does not need a stacked `icon` widget; a small `icon` fully inside another
  widget's box is treated as decoration by the overlap check (`props.ignoreOverlap` opts out).
- `table.rowActions` and `cell.link` are real links in the exported HTML and share the
  widget action delegation (`goto/toggle/url/back`); `goto:` also accepts a page name.
  Action-column width is estimated from the labels (CJK 12px/char, 96–240px, ≤60% of the
  table) instead of counting actions.
- Cell objects also accept `tag`, `icon` and `ellipsis`; `text` accepts `props.ellipsis`.
  `button` renders icon-only when `text` is empty and `icon` is set (`props.iconOnly`).
- Multi-target actions: `toggle:a,b` stores `targetIds` (single target keeps `targetId`);
  every target is validated, remapped on page duplicate/sync-chrome and toggled on click.
  `--hidden` writes `style.display='none'`, so a trigger with the same toggle opens a modal.
  `scaffold modal` builds the hidden overlay/panel/text/buttons and returns `triggerAction`.
- Table geometry honours the outer border/padding: `tableColumnWidths` uses the content box
  and the required height uses the real header (`max(headerHeight, 2×cellPaddingY +
  1.5×fontSize)`); Python `validate` shares the same formulas.
- `project css` stores project-level CSS in `customCss`; export HTML, `render`,
  `export png` and the preview iframe inject `<style id="project-custom-css">`, while the
  design canvas deliberately does not.
- Batch `add/upsert/set` accept `name`/`hidden`; `add/upsert` accept `below`/`rightOf` +
  `gap` to place a widget relative to an existing one.
- `html` widgets: `props.scope=true` prefixes every `<style>` selector with the widget's
  `data-html-scope`; `widget add/upsert html --auto-height` measures the real content in
  headless Chrome and writes the height back.
- `input/textarea/select` accept `state` (`default/error/success/disabled/readonly`),
  `help` and `error`; the hint renders below the box without changing its geometry.
