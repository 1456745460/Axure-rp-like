---
id: agent-cli
type: module-design
status: draft
title: 原型工具 Agent CLI
parent: architecture
---

## Responsibility

给 coding agent（人也可以）一条不打开 GUI 的命令：`cli-anything-prototype-design`。读写与编辑器文档同形的独立 JSON，页面/目录/控件变更，以及调用 `src/utils/exportHtml.js` 的 `buildExportHtml` 写出离线 HTML。

## Boundary

- **允许：** 独立 JSON（`name`、`tree`、`pages`、`currentPageId`）；用 Node 读 `COMPONENT_LIBRARY`、跑 `buildExportHtml`；撤销历史放在 `~/.cli-anything/prototype-design/sessions/`。
- **禁止：** 写 `data/prototype.db` 或 Mac 应用库；在 Python 里重写 HTML/组件默认值；把撤销写进项目 JSON；未加 `--overwrite` 时覆盖已有文件。
- 一次性修改默认写回项目文件；`--dry-run` 不写。REPL 不自动保存。
- 找不到 Node 或仓库根时失败并说明，不降级。可用 `PROTOTYPE_DESIGN_ROOT` 覆盖仓库路径。
- 编辑器打开 JSON/HTML 在 Vue/Tauri 工具栏，不在本模块。`buildExportHtml` 会内嵌同一份文档，因此 CLI 导出的 HTML 也能被编辑器打开。

## Commands

```bash
cd agent-harness && pip install -e .
cli-anything-prototype-design --json project new -o app.json --name 登录稿
```
