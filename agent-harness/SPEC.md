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

- **允许：** 独立 JSON（`name`、`tree`、`pages`、`currentPageId`，可选 `theme`、`defaultStyles`、`customCss`）；用 Node 读 `COMPONENT_LIBRARY`、`buildExportHtml`、`WIDGET_BOX_MODELS`、图标表；调用本机无头浏览器截图、`--dump-dom` 探针与 html 高度测量；会话状态（撤销历史 + `current.json` 当前项目指针）放在 `~/.cli-anything/prototype-design/sessions/`。
- **禁止：** 写 `data/prototype.db` 或 Mac 应用库；在 Python 里重写 HTML/组件默认值；把撤销写进项目 JSON；未加 `--overwrite` 时覆盖已有文件。
- 一次性修改默认写回项目文件；`--dry-run` 不写。REPL 不自动保存。
- **会话记住当前项目**：`project new` / `project open` 写 `sessions/current.json`，下一条命令不带 `--project` 时自动恢复；指针失效（文件被移走/损坏）时静默忽略并在 `status.rememberedProject` / `sessionWarning` 说明。`--strict-project` 仍可强制显式指定。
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

- 项目/页面：`project new|open|save|info|theme|styles|css|outline|diff|sync-chrome`、`page add|list|get|rename|switch|duplicate|delete|resize|clear|replace`、`tree list|add-folder|rename|move|delete`。`--parent` 必须是 folder 的 node id，传 page id 或不存在会报错。
- 页面引用支持 ID 或唯一名称，ID 优先，重名时列出候选。`tree` 命令仍使用目录节点 ID。
- `project new --blank` 建空项目；`page duplicate` 复制整页并重建控件 id（同步重映射 toggle 目标）；`page resize` 设置画布尺寸；`page clear` 清空控件；`page replace` 清整页后按同一份 batch ops 重建，失败整页回滚。`page delete` 清理指向被删页的 `goto` 与被删控件的 `toggle`，返回 `danglingActions`。
- `project styles --for TYPE --style k=v [--replace|--clear|--show]` 维护 `defaultStyles`；`project outline [--no-widgets]` 输出页面树 + 控件清单；`project diff A B [--brief]` 输出两版原型的控件级差异（`counts`/`pages`/`widgets`/`theme`/`defaultStyles`）。
- 控件：`widget add|set|upsert|find|move|resize|order|clear|remove|list|types|icons|styles`；`add` 可一次给定 `--width/--height/--id/--name/--hidden/--action/--auto-height`（`--auto-height` 支持 `text` 与 `html`）与 `--grow-page`（控件超出画布时把页面撑到控件右下角，而不是夹取坐标），`upsert` 按稳定 id 幂等写入（不传坐标保留旧值）并支持 `--replace` 与 `--grow-page`，`set` 同样支持 `--name/--hidden/--shown`；`list --brief` 只返回几何与动作，`types --with-defaults` 返回默认值、盒模型与图标来源。
- 批量：`widget batch` 从 JSON（默认 stdin）一次应用 `add/upsert/set/move/resize/remove/clear/order`，整个批次只读写文档一次；**每条 op 可带 `page`（id 或名称）**，所以多页可以一个进程写完；`add/upsert/set` 收 `name`/`hidden`，`add/upsert` 收 `below`/`rightOf` + `gap`（按已有控件的几何补坐标，省略时复制宽/高）与 `growPage`；`--continue-on-error` 收集失败而不中断，`--prune PREFIX` 清理本批未写到的旧控件，`--quiet` 精简 results（**每条 results 始终带 `id`**，quiet 只去掉 `widget` 载荷）。任何 op 的异常（含参数类型错）都包装成 `DocumentError`，消息形如 `ops[3]（upsert tbl_x）失败：…`，不漏 Python 栈。
- 布局：`layout align|distribute|grid|duplicate|stack`。
- 校验：`validate` 报告越界、表格裁切、单元格折行、空文案、重复 id、超出画布底部、文本盒模型溢出与 `dangling_action`；每条 issue 带 `severity`（error/warning），`ok = errorCount==0`。`--overlap` 追加内容控件重叠（分桶检测），`--allow-layer` 放行刻意层级、`--ignore-widget` 跳过指定控件；`--render` 再用无头浏览器探针实测 `scrollHeight/clientWidth` 溢出；`--page`（可重复/逗号，接受 id 或名称）只校验指定页，`--concurrency` 控制探针并发（默认 2），`--timeout` 为每页超时；单页探针失败或超时进入 `render.failures`，继续校验其它页而不是中断整次运行；`--fail-on warning` 让 warning 也退出 1。
- 交互：控件可带 `action`（`goto:PAGE|PAGE名`、`toggle:WIDGET|控件名` 或 `toggle:a,b` 多目标、`back`、`url:…`），写入时把名称解析成 id 并校验每个目标存在；多目标存 `targetIds`（单目标仍只写 `targetId`），页面复制与 sync-chrome 会重映射全部目标。`--hidden` 落为 `style.display='none'`，`toggle` 翻转该内联值。表格 `rowActions` 与 `cell.link` 在导出里复用同一套事件委托。
- 脚手架：`scaffold admin|stats|table|form|state|field|modal`；`modal` 生成默认隐藏的遮罩/面板/标题/正文/按钮，返回多目标 `triggerAction` 并给两个按钮绑定同一个关闭动作；`admin` 返回 `navItems` 并支持 `--nav-goto/--nav-icon/--breadcrumb/--user/--version`，`table` 支持 `--row-json/--row-actions/--variant`（筛选区搜索框自带 `icon=Search`），`form|field` 支持 `span/state/help/error`；文字盒按 `.w-text` 盒模型自动撑高。
- 项目级 CSS：`project css --set/--file/--show/--clear` 写 `customCss`；导出 HTML 注入 `<style id="project-custom-css">`，`render`/`export png`/`validate --render`/预览 iframe 都用同一份；编辑器画布不注入，避免项目 CSS 改坏编辑器 UI。
- 主题与组件默认样式：`project theme --set primary=#2563eb --set radius=10` 写 `theme`，导出注入 `:root{--fb-*}`，控件 `style` 可写 `var(--fb-primary)`；组件级令牌 `buttonRadius/controlRadius/buttonHeight/controlHeight` 映射到 `--fb-button-radius/--fb-control-radius/--fb-button-height/--fb-control-height`，后两个同时是 `add` 不传 `--height` 时的默认高度。`defaultStyles[type]` 按控件类型预置 style，`add/upsert` 合并顺序为：组件默认 → `defaultStyles` → 单次 `--style`。
- 母版同步：`project sync-chrome --from PAGE [--to all|PAGE] [--prefix PREFIX] [--id WIDGET_ID]`；默认只搬 `nav_`/`topbar_`，`--prefix` 追加自定义前缀，`--id` 精确点名控件（副本保留该 id 作为前缀，重跑幂等）；源页没有任何可同步控件时报错并提示怎么改。
- 导出、预览与撤销：`export html PATH [--landing PAGE_ID] [--no-outline --no-title --no-fit --presentation]`、`export png PATH.zip [--only PAGE_ID --scale --browser --timeout]`、`render --page PAGE（可重复）/--pages a,b -o PATH.png|DIR [--scale]`（不打包；多页或目录时输出 `<页面名>.png`，每页一个浏览器进程）、`serve [--detach --pid-file --log --presentation]`、`undo`、`redo`、`status`。
- `--dry-run` 同时接受全局位置与子命令后位置，均不写项目文件（`export`/`serve` 仍会生成产物）；`--project` 与 `--json` 也接受子命令后位置。
- `--strict-project` 拒绝在未显式传 `--project` 时执行写命令；所有结果附带 `projectPath`（实际写入的文件）。

## PNG bundle contract

`export png` 用无头 Chrome/Chromium/Edge 逐页截图，输出一个 zip：

- 目录镜像页面树：folder 节点 → 目录，page 节点 → 子目录（同名去重加 `-2`、`-3`）；每页目录里是 `index.html`（单页独立 HTML）与 `<页面名>.png`。
- zip 根目录另有整站 `index.html` 与 `manifest.json`（`pageId/pageName/directory/png/html/width/height`）。
- `--only PAGE_ID`（可重复/逗号）只导出选中页，zip 根的 `index.html` 与 `manifest.pages` 同步收窄，用于迭代时只重截改动页。
- 截图在 `bare` 模式渲染：无目录树、无页标题、画布无边框阴影，窗口尺寸等于页面尺寸，`--scale 1` 时 PNG 像素与画布 1:1。

`render --page PAGE -o out.png [--scale]` 是同一渲染路径的快速快照：不建 zip、不写单页 HTML，只起一个浏览器进程（约 1s），返回 `output/bytes/format/engine/scale/pageId/pageName/width/height`。`--page` 可重复或改用 `--pages a,b`；多页时 `-o` 是目录，输出 `<页面名>.png`（重名 `-2`），返回 `outputs/count/directory`；仍有每页一个浏览器进程。

## Rendering contract

结构化原型优先使用原生控件。HTML 容器只承载原生控件及其组合无法表达的局部结构，以保留控件级编辑、交互和校验。

`connector` 使用同页控件锚点或页面坐标作为端点，按固定页面坐标经过转折点。画布与离线导出共用几何，绑定端点跟随目标的位置和大小变化。校验报告悬空引用和超出画布的路径点，连线包围框不参加块级重叠检查。复制多个控件时，批内端点引用映射到对应副本。

CLI 不重写渲染，只调用 `buildExportHtml`；渲染常量集中在 `src/utils/exportHtml.js`、`src/utils/style.js` 与 `src/utils/editor.js`：

- **style 透传**：除 `position/left/top/right/bottom/width/height/zIndex` 外任意 CSS 键都写入导出与画布；数字补 `px`，`unitless` 集合（`fontWeight/opacity/lineHeight/...`）保持无单位。未知键仍写入，CLI 返回 `warnings`。黑名单键被忽略并告警。
- 组件默认外观前置，widget `style` 后置以覆盖默认值。导出时 CSS 值遵守 HTML 属性转义。箭头 SVG 用块级布局，避免行内基线改变探针测得的高度。
- `card.title/content`、`alert.text`、`message.text` 用 `??` 兜底，空字符串表示“不渲染”，不会回落成占位文案；GUI 画布同规则。
- `text` 的盒模型是 `4px` 上下内边距 + `1.5` 行高；`widget types --with-defaults` 的 `box` 字段与 `validate` 的 `text_overflow` 用同一组常量。`props.verticalAlign` 支持 top/middle/bottom。
- **盒模型可覆盖**：`validate` 的 `text_overflow` / `widget add --auto-height` 读该控件的 `style.padding`（含 `paddingTop/Bottom`、1–4 值简写）与 `style.lineHeight`（倍数或 px），无则回退上面那组常量；紧凑标签（`padding:0; lineHeight:1.2`）不再被误报溢出。
- `tag`/`alert`/`message` 支持 `variant`（default/success/warning/danger/info）语义色。
- 表格列宽按 `width - 左右 border/padding` 计算（border-box），边框不再让 colgroup 比内容盒宽 2px；表头真实高度 `max(headerHeight, 2×cellPaddingY + 1.5×fontSize)`，`autoHeight`（默认开）用它撑容器并补上 border/padding 的垂直占用。`validate` 的 `table_required_height` 与 `table_row_overflow` 用同一组公式（含 `style` 的边框/内边距），单元格折行按 `cellPadding` 扣左右内边距估算。
- **表格外观可主题化**：`props.variant` 取 `bordered`（默认，全描边）/`plain`（只留行分隔线）/`zebra`（斑马纹）；`headerBackground`（`''` = 透明）、`cellPadding`、`borderColor`、`rowDivider`（`false` 去掉行分隔线）落到控件盒子上的 `--tb-*` CSS 变量，导出与画布共用同一套规则。因此不需要为了表格样式退回 `html` 控件，`rowActions`/`cell.link` 保持可点。
- 表格单元格可以是字符串或 `{text,color,background,bold,align,link,tag,icon,ellipsis}` 对象；`cell.link` 在导出里渲染为真实 `<a>`（`#page-…` 站内切页，其它 URL 新标签）；`cell.tag` 渲染胶囊、`cell.icon` 前置图标、`cell.ellipsis` 单行省略并用 `title` 保留全文。`text` 控件同样支持 `props.ellipsis`。
- 表格 `rowActions` 在末尾追加一列小按钮，`action` 支持 `goto/toggle/url/back`，与控件 action 共用事件委托；操作列宽度按文案估宽（CJK 12px/字、下限 96、上限 240、且 ≤ 表宽 60%），不再按动作个数硬编码。
- `input/textarea/select` 的 `state`（error/success/disabled/readonly）、`help`、`error` 在画布与导出同一份渲染；提示文案绝对定位在控件下方，不参与盒模型。
- **图标进控件**：`button`（`icon` + `iconPosition`；`text` 为空且有 `icon` 时是纯图标按钮，`props.iconOnly` 显式只留图标）、`alert`/`message`（`icon` 先按 Element 图标名渲染 SVG，未命中按字形输出）、`input`（`icon` 前缀 / `suffixIcon` 后缀）、`select`（`icon` 前缀）、`tag`（`icon`）直接用 `renderIconSvg` 渲染，尺寸 `1em`，导出与画布共用 `INLINE_ICON_STYLE`。`validate` 把“≤ 48×48 的 `icon` 完全落在另一个控件包围盒内”当装饰豁免重叠，`props.ignoreOverlap=true` 是通用逃生口。
- `project.theme` 导出为 `:root{--fb-*}` CSS 变量（数字 token 补 `px`），基础控件与用户 `style` 共用这些变量；组件级令牌 `buttonRadius/controlRadius` 分别供 `.w-btn` 与 `.w-input/.w-textarea/.w-select` 使用（`--fb-button-radius`、`--fb-control-radius`，未设时回退 `--fb-radius`），`buttonHeight/controlHeight` 是 `add` 不传 `--height` 时的默认高度。画布把同一批变量挂在页面节点上。
- `defaultStyles[type]` 是项目级按类型默认 style；CLI 合并顺序为 组件默认 → `defaultStyles` → 单次 `--style`，`--replace` 重置时也带上 `defaultStyles`。编辑器保存时 `theme` / `defaultStyles` 原样保留（`serializeProjectDocument`）。
- `--render` 逐页用 `buildExportHtml(project, {probe:true, bare:true})` 注入探针，把每个 `[data-widget-id]` 的真实溢出写入 `body[data-render-overflow]`，无头 Chrome `--dump-dom` 读回；页与页之间默认 2 路并发（`--concurrency` 可调），`--page` 可只探改动页；单页超时/失败记录在 `render.failures`（`{pageId, pageName, error}`），不改变其它页结果；表格额外记录最宽单元格的 `{row,col,dx}`，消息直接指出第几行第几列，`ellipsis` 单元格跳过；2px 内的取整误差忽略。
- `columnWidths` 默认按权重归一化（与编辑器拖拽共用）；`columnWidthMode: 'px'` 时保留像素值，余量补最后一列。
- `html` 控件把 `props.html` 当静态片段渲染：`<script>`/`<noscript>`/`<iframe>`/`<object>`/`<embed>`/`<base>`/`<link>`/`<meta>`、`on*` 事件属性与 `javascript:`/`vbscript:`/`data:text/html` URL 在渲染前剥离，其余 HTML/CSS（含 `<style>`）原样注入；原文仍留在 `props.html` 供用户继续编辑。画布用 Shadow DOM 隔离样式；导出默认内联注入（作用整页），`props.scope=true` 时 `<style>` 的每个选择器自动加 `[data-html-scope="html-<widgetId>"]` 前缀（`body/:root/html` 改为作用域盒子自身，`@media/@supports/@container` 递归，`@keyframes` 原样），多个 html 控件互不污染。`validate` 把它当容器（`CONTAINER_TYPES`），不估算内部内容高度；`widget add/upsert html --auto-height` 用无头浏览器实测（`scrollHeight`）后写回 `height`。
- 交互以 `data-widget-id` / `data-action` / `data-action-target` 注入控件根元素，导出脚本用事件委托处理，并监听 `hashchange`，因此画布内 `href="#page-xxx"` 也会切页。
- 导出页在窄视口按 `--stage-zoom` 整体缩放（`--no-fit`/`--presentation` 关闭），`--no-outline` 去掉 260px 目录树，`--presentation` 同时去掉页标题。
