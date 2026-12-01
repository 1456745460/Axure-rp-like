---
id: agent-cli
type: module-design
status: draft
title: 原型工具 Agent CLI
parent: architecture
---

## Responsibility

给 coding agent（人也可以）一条不打开 GUI 的命令：`cli-anything-prototype-design`。读写与编辑器文档同形的独立 JSON（也能直接读本工具导出的 HTML），页面/目录/控件变更、交互动作、页面复制、design tokens、表格行操作与表单态，以及调用 `src/utils/exportHtml.js` 的 `buildExportHtml` 写出离线 HTML 或“页面目录 + PNG”压缩包；校验包含静态几何与无头浏览器实测溢出。

## Boundary

- **允许：** 独立 JSON（`name`、`tree`、`pages`、`currentPageId`，可选 `theme`）；用 Node 读 `COMPONENT_LIBRARY`、`buildExportHtml`、`WIDGET_BOX_MODELS`、图标表；调用本机无头浏览器截图与 `--dump-dom` 探针；撤销历史放在 `~/.cli-anything/prototype-design/sessions/`。
- **禁止：** 写 `data/prototype.db` 或 Mac 应用库；在 Python 里重写 HTML/组件默认值；把撤销写进项目 JSON；未加 `--overwrite` 时覆盖已有文件。
- 一次性修改默认写回项目文件；`--dry-run` 不写。REPL 不自动保存。
- 找不到 Node 或仓库根时失败并说明，不降级。可用 `PROTOTYPE_DESIGN_ROOT` 覆盖仓库路径。
- 找不到无头浏览器时 `export png` 失败并说明，不产出缺图压缩包。`--browser` / `PROTOTYPE_DESIGN_CHROME` 指定可执行文件。
- 编辑器打开 JSON/HTML 在 Vue/Tauri 工具栏，不在本模块。`buildExportHtml` 会内嵌同一份文档，因此 CLI 导出的 HTML 也能被 CLI 与编辑器再次打开。CLI 打开 HTML 时把 JSON 写回同目录的新 `.json`（重名加 `-2`），`sourcePath` 报告来源，绝不覆盖 HTML。
- 项目至少一页是默认约束：删最后一页报错，只有 `--allow-empty` / `project new --blank` 才产出空项目（GUI 打不开空项目，文档已注明）。

## Commands

```bash
cd agent-harness && pip install -e .
python3 -m cli_anything.prototype_design --json project new -o app.json --name 登录稿
```

模块入口优先于脚本名：`pip install -e .` 可能把 `cli-anything-prototype-design` 装到不在 `PATH` 的目录。

- 项目/页面：`project new|open|save|info|theme|sync-chrome`、`page add|list|get|rename|switch|duplicate|delete|resize|clear|replace`、`tree list|add-folder|rename|move|delete`。`--parent` 必须是 folder 的 node id，传 page id 或不存在会报错。
- `project new --blank` 建空项目；`page duplicate` 复制整页并重建控件 id（同步重映射 toggle 目标）；`page resize` 设置画布尺寸；`page clear` 清空控件；`page replace` 清整页后按同一份 batch ops 重建，失败整页回滚。`page delete` 清理指向被删页的 `goto` 与被删控件的 `toggle`，返回 `danglingActions`。
- 控件：`widget add|set|upsert|find|move|resize|order|clear|remove|list|types|icons|styles`；`add` 可一次给定 `--width/--height/--id/--action/--auto-height`，`upsert` 按稳定 id 幂等写入（不传坐标保留旧值）并支持 `--replace`，`list --brief` 只返回几何与动作，`types --with-defaults` 返回默认值、盒模型与图标来源。
- 批量：`widget batch` 从 JSON（默认 stdin）一次应用 `add/upsert/set/move/resize/remove/clear/order`，整个批次只读写文档一次；`--continue-on-error` 收集失败而不中断，`--prune PREFIX` 清理本批未写到的旧控件，`--quiet` 精简 results。
- 布局：`layout align|distribute|grid|duplicate|stack`。
- 校验：`validate` 报告越界、表格裁切、单元格折行、空文案、重复 id、超出画布底部、文本盒模型溢出与 `dangling_action`；每条 issue 带 `severity`（error/warning），`ok = errorCount==0`。`--overlap` 追加内容控件重叠（分桶检测），`--allow-layer` 放行刻意层级、`--ignore-widget` 跳过指定控件；`--render` 再用无头浏览器探针实测 `scrollHeight/clientWidth` 溢出；`--fail-on warning` 让 warning 也退出 1。
- 交互：控件可带 `action`（`goto:PAGE_ID`、`toggle:WIDGET_ID`、`back`、`url:…`），写入时校验目标存在；表格 `rowActions` 与 `cell.link` 在导出里复用同一套事件委托。
- 脚手架：`scaffold admin|stats|table|form|state|field`；`admin` 返回 `navItems` 并支持 `--nav-goto/--nav-icon/--breadcrumb/--user/--version`，`table` 支持 `--row-json/--row-actions`，`form|field` 支持 `span/state/help/error`；文字盒按 `.w-text` 盒模型自动撑高。
- 主题：`project theme --set primary=#2563eb --set radius=10` 写 `theme`，导出注入 `:root{--fb-*}`，控件 `style` 可写 `var(--fb-primary)`。
- 导出、预览与撤销：`export html PATH [--landing PAGE_ID] [--no-outline --no-title --no-fit --presentation]`、`export png PATH.zip [--only PAGE_ID --scale --browser --timeout]`、`serve [--detach --pid-file --log --presentation]`、`undo`、`redo`、`status`。
- `--dry-run` 同时接受全局位置与子命令后位置，均不写项目文件（`export`/`serve` 仍会生成产物）；`--project` 与 `--json` 也接受子命令后位置。
- `--strict-project` 拒绝在未显式传 `--project` 时执行写命令；所有结果附带 `projectPath`（实际写入的文件）。

## PNG bundle contract

`export png` 用无头 Chrome/Chromium/Edge 逐页截图，输出一个 zip：

- 目录镜像页面树：folder 节点 → 目录，page 节点 → 子目录（同名去重加 `-2`、`-3`）；每页目录里是 `index.html`（单页独立 HTML）与 `<页面名>.png`。
- zip 根目录另有整站 `index.html` 与 `manifest.json`（`pageId/pageName/directory/png/html/width/height`）。
- `--only PAGE_ID`（可重复/逗号）只导出选中页，zip 根的 `index.html` 与 `manifest.pages` 同步收窄，用于迭代时只重截改动页。
- 截图在 `bare` 模式渲染：无目录树、无页标题、画布无边框阴影，窗口尺寸等于页面尺寸，`--scale 1` 时 PNG 像素与画布 1:1。

## Rendering contract

CLI 不重写渲染，只调用 `buildExportHtml`；渲染常量集中在 `src/utils/exportHtml.js`、`src/utils/style.js` 与 `src/utils/editor.js`：

- **style 透传**：除 `position/left/top/right/bottom/width/height/zIndex` 外任意 CSS 键都写入导出与画布；数字补 `px`，`unitless` 集合（`fontWeight/opacity/lineHeight/...`）保持无单位。未知键仍写入，CLI 返回 `warnings`。黑名单键被忽略并告警。
- 组件默认外观前置，widget `style` 后置——`--style` 永远覆盖默认值。
- `card.title/content`、`alert.text`、`message.text` 用 `??` 兜底，空字符串表示“不渲染”，不会回落成占位文案；GUI 画布同规则。
- `text` 的盒模型是 `4px` 上下内边距 + `1.5` 行高；`widget types --with-defaults` 的 `box` 字段与 `validate` 的 `text_overflow` 用同一组常量。`props.verticalAlign` 支持 top/middle/bottom。
- `tag`/`alert`/`message` 支持 `variant`（default/success/warning/danger/info）语义色。
- 表格 `autoHeight`（默认开）按 `headerHeight + rows × rowHeight + 2` 撑高容器，避免末行被静默裁切；`validate` 另按 `columnWidths` 估算单元格折行（`table_row_overflow`）。
- 表格单元格可以是字符串或 `{text,color,background,bold,align,link}` 对象；`cell.link` 在导出里渲染为真实 `<a>`（`#page-…` 站内切页，其它 URL 新标签）。
- 表格 `rowActions` 在末尾追加一列小按钮，`action` 支持 `goto/toggle/url/back`，与控件 action 共用事件委托。
- `input/textarea/select` 的 `state`（error/success/disabled/readonly）、`help`、`error` 在画布与导出同一份渲染；提示文案绝对定位在控件下方，不参与盒模型。
- `project.theme` 导出为 `:root{--fb-*}` CSS 变量（数字 token 补 `px`），基础控件与用户 `style` 共用这些变量。
- `--render` 逐页用 `buildExportHtml(project, {probe:true, bare:true})` 注入探针，把每个 `[data-widget-id]` 的真实溢出写入 `body[data-render-overflow]`，无头 Chrome `--dump-dom` 读回；2px 内的取整误差忽略。
- `columnWidths` 默认按权重归一化（与编辑器拖拽共用）；`columnWidthMode: 'px'` 时保留像素值，余量补最后一列。
- `html` 控件把 `props.html` 当静态片段渲染：`<script>`/`<noscript>`/`<iframe>`/`<object>`/`<embed>`/`<base>`/`<link>`/`<meta>`、`on*` 事件属性与 `javascript:`/`vbscript:`/`data:text/html` URL 在渲染前剥离，其余 HTML/CSS（含 `<style>`）原样注入；原文仍留在 `props.html` 供用户继续编辑。画布用 Shadow DOM 隔离样式，导出内联注入（作用整页）。`validate` 把它当容器（`CONTAINER_TYPES`），不估算内部内容高度。
- 交互以 `data-widget-id` / `data-action` / `data-action-target` 注入控件根元素，导出脚本用事件委托处理，并监听 `hashchange`，因此画布内 `href="#page-xxx"` 也会切页。
- 导出页在窄视口按 `--stage-zoom` 整体缩放（`--no-fit`/`--presentation` 关闭），`--no-outline` 去掉 260px 目录树，`--presentation` 同时去掉页标题。
