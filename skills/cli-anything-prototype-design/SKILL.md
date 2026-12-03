---
name: cli-anything-prototype-design
description: Drive the Axure-like prototype editor from the terminal. Use when an agent must create pages and folders, place or batch-upsert Element Plus widgets across several pages in one process, scaffold admin pages and modals (nav icons / goto / breadcrumb / user, stats notes, table rowActions and variants, form states, empty-loading-error blocks, hidden confirmation dialogs), set component-level style defaults (defaultStyles), theme tokens and project-level custom CSS, sync master chrome across pages, wire click actions by page or widget name or toggle several widgets at once (hidden overlays, modal groups), measure html-widget height, diff two prototype versions, print an outline, validate geometry and real rendered overflow, or export offline HTML, per-page PNG .zip bundles and single/multi-page PNG snapshots without opening the GUI. 中文触发：建页面、放控件、批量写入、表格主题化、组件默认样式、项目级 CSS、多目标动作与弹层、原型校验、版本差异、页面大纲、导出离线 HTML、导出 PNG/多页截图。Standalone project JSON; never writes the app database.
---

# cli-anything-prototype-design

一句话：读写与编辑器同形的项目 JSON，导出走编辑器自己的 `buildExportHtml`，不重写渲染器。

## 什么时候用

- 从零搭后台原型：多页目录、侧栏 + 顶栏、母版同步、指标卡、带行操作的表格、表单态、空/加载/错误状态。
- 批量改已有项目 JSON：`widget batch` 一次写入几百个控件（每条 op 可带 `page`，6 页一次进程写完），`--prune` 清理改结构后的旧控件。
- 给按钮/卡片/表格行加点击跳转、弹层显隐，让导出的 HTML 真的可点（`--action goto:页面名` 也行）。
- 做“像设计稿”的数据表：`props.variant=bordered|plain|zebra` 免去退回 `html` 控件手写表格（`rowActions`/`cell.link` 仍然可点）。
- 让图标进按钮/输入框：`--set icon=Search`，不用再叠一个 `icon` 控件。
- 一次定好控件默认外观：`project styles --for button --style borderRadius=8`（写 `defaultStyles`），或 `project theme --set buttonRadius=10 --set controlHeight=36`。
- 交付离线 HTML，或每页一张 PNG 的 `.zip`（镜像页面目录树；迭代时 `--only` 只重截改动页），单页迭代用 `render --page PAGE -o shot.png`（1 个进程，约 1 秒）。
- 迭代时比较两版原型：`project diff old.json new.json`（控件级增删改）、`project outline`（页面树 + 控件清单）。
- 在交付前做机器可读校验（越界、表格裁切、单元格折行、悬空 action、文本溢出、重叠，以及无头浏览器实测的 `--render` 溢出）。

不要用它：改编辑器自己的 SQLite（`data/prototype.db` / Mac 应用库）、操作 GUI、或把它当 HTML 渲染器（渲染只有 `src/utils/exportHtml.js` 一份）。

## 组件优先，HTML 仅作局部兜底

1. 开始绘制前运行 `widget types --with-defaults`，按页面区块匹配原生组件。流程图优先用 `card` + `text` / `tag` 做节点，`arrow` / `connector` 做连线，`table` 做规则表，`button` + `action` 做跳转。
2. 先使用组件属性、样式、主题、脚手架和 `widget batch` 组合出所需结构。正文、标题、表格、按钮等常规内容须保持为可单独编辑和校验的原生组件。控件数量、编写速度、布局需要细调均不构成使用 HTML 的理由。
3. 确认现有组件及组合无法实现某项具体结构或行为后，才可用 `html` 承载最小必要片段。不要用大块 `html` 承载整页、整张流程图、整组流程节点或数据表。导出离线 HTML 不受此约束，限制的是项目中的 `type: "html"` 控件。
4. 交付前用 `project outline` 或 `widget list` 核对控件类型。若有 `html` 兜底，在交付说明中逐项标明页面、控件 ID、原生组件无法满足的具体原因，再运行 `validate --overlap --render`。

## 安装与入口

```bash
cd agent-harness
pip install -e .
```

- 需要 **Node.js** 和本仓库源码（`src/utils/exportHtml.js`）；若不是以可编辑方式从本仓库安装，用 `PROTOTYPE_DESIGN_ROOT=/path/to/prototype_design` 指定仓库根。
- `export png` 还需要本机 Chrome / Chromium / Edge（自动探测；`--browser PATH` 或 `PROTOTYPE_DESIGN_CHROME` 指定）。
- `pip install -e .` 可能把脚本装到不在 `PATH` 的目录，**优先用模块入口**：

```bash
python3 -m cli_anything.prototype_design --help
python3 -m cli_anything.prototype_design --version
```

只有确认 `cli-anything-prototype-design` 在 `PATH` 时再用短命令。

## 心智模型

**文档结构**（与编辑器保存的 JSON 完全同形）：

```json
{ "name": "管理端", "tree": [ ... ], "pages": [ ... ], "currentPageId": "page_x", "theme": { "primary": "#2563eb", "radius": 10, "buttonRadius": 8, "controlHeight": 36 }, "defaultStyles": { "button": { "borderRadius": 8 } } }
```

- `page`：`id`（`page_*`）、`name`、`width`、`height`、`widgets`。
- `tree` 节点：`id`（`node_*`）、`type`（`page`/`folder`）、`label`、`children`；page 节点另有 `pageId`。
- `widget`：`id`、`type`、`name`、`x`、`y`、`width`、`height`、`zIndex`、`props`、`style`，可选 `action`。
- `theme`（可选）：design tokens，导出为 `:root{--fb-*}`（见「主题」）。
- `defaultStyles`（可选）：`{控件类型: style}`，`widget add/upsert` 合并到组件默认值之上、单次 `--style` 之下（见「组件级默认样式」）。GUI 保存时原样保留这两个字段。
- 默认页面 **1440×900**，最小 320×240。

**id 规则**

- 页面引用接受 **page id** 或 **唯一页名**，优先匹配 ID，重名时按提示改用候选 ID。`tree *` 的节点引用仍使用 **node id**，`widget *` 的控件引用使用 **widget id**。
- widget id 可以是任意稳定字符串（`--id save_btn`、`upsert` 的 id）；自动化脚本必须给稳定 id，重跑才幂等。
- 所有 `widget` / `scaffold stats|table|form` 默认操作**当前页**，加 `--page PAGE_ID` 指定其它页。`scaffold admin` 会新建一页并切过去。

**写盘与历史**

- 一次性命令成功后**自动写回**项目文件；`--dry-run` 只阻止项目写回，不影响 `export`/`serve` 生成文件。
- `project save` 只在 REPL 或需要手动落盘时用。
- **会话记住当前项目**：`project new` 与 `project open` 会把路径写进 `~/.cli-anything/prototype-design/sessions/current.json`，所以下一条命令不带 `--project` 也接着用同一个文件（以前 `project new` 写完就忘，第一次跑脚本必踩）。
- 撤销历史按项目路径存在 `~/.cli-anything/prototype-design/sessions/`（可用 `CLI_ANYTHING_SESSION_DIR` 改），最多 60 步；`undo` / `redo` 跨进程可用。
- 每个结果都带 `projectPath`（实际写盘路径）。若项目来自导出的 HTML，另有 `sourcePath`：**HTML 只作为读取来源，写回同目录的 `.json`**（重名自动 `-2`、`-3`），绝不覆盖 HTML。

## 工作循环

1. `project new` / `project open` → 拿 `projectPath`；之后可以不传 `--project`（会话已记住）。
2. `project outline` / `tree list` / `page list` 摸清 page id 与 node id（不要手抄相似 id）。
3. `scaffold admin` 搭骨架，再用 `scaffold stats|table|form` 或一个 `widget batch`（每条 op 带 `page`）填满所有页。
4. 加交互：`--action goto:...` / `toggle:...`（目标可写页面/控件名称）；需要第二页时 `page duplicate` 或 `page add`。多页共用侧栏/顶栏用 `scaffold admin --nav-goto ...` + `project sync-chrome --from <母版页>`，别每页重建。
5. `validate --overlap --render` → `export html` / `export png --only PAGE_ID`；单页迭代用 `render --page PAGE -o shot.png`，检查每个结果的 `projectPath`。

## 快速开始

```bash
CLI="python3 -m cli_anything.prototype_design"

# 1) 新建项目（默认带「首页」；--blank 建空项目）。
#    project new/open 会记住路径：后面的命令可以省略 --project。
$CLI --json project new -o app.json --name 管理端

# 2) 管理页骨架：深色侧栏 + 顶栏 + content 区域（返回 content 坐标）
$CLI --json --project app.json scaffold admin \
  --name 项目集 --nav 项目集,服务器,JDK,Maven --active 项目集

# 3) 区块放进 content：注意 --count 必须与 --label/--value 数量一致（默认 4）
$CLI --json --project app.json scaffold stats --x 256 --y 184 --count 2 \
  --label 全部项目 --value 4 --label 运行中 --value 2

$CLI --json --project app.json scaffold table --x 256 --y 416 --title 项目列表 \
  --columns "项目名称,类型,服务器,操作" \
  --row "fast-web|Vite|生产 A|" --row "api|Spring Boot|生产 A|" \
  --column-width 190 --column-width 110 --column-width 150 --column-width 120

# 4) 再加一页，并让按钮跳过去（也可以直接写 goto:新增服务器，页面名称会解析成 id）
$CLI --json --project app.json page add 新增服务器
$CLI --json --project app.json widget add button --id open-new --x 256 --y 96 \
  --width 120 --height 36 --set text=新增服务器 --set icon=Plus --action goto:新增服务器

# 5) 校验 + 导出（单页迭代用 render，比打 zip 快）
$CLI --json --project app.json validate --overlap
$CLI --json --project app.json render --page 新增服务器 -o new-server.png --scale 2
$CLI --json --project app.json export html app.html --overwrite
$CLI --json --project app.json export png app.zip --overwrite
```

`scaffold admin` 返回 `content`（顶栏下方、侧栏右侧的空白区）；后续区块用它给的坐标，别自己猜。`goto:` 可以写页面 id 或页面名称（名称在写入时解析成 id；重名会报错并列出候选）。

## 命令参考

### project

| 命令 | 说明 |
|---|---|
| `project new -o PATH [--name N] [--blank] [--overwrite]` | 新建 JSON。`--blank` 不建默认「首页」，先得到空项目。**会记住当前项目**（跨进程） |
| `project open PATH` | 打开 JSON，或本工具/编辑器导出的 HTML（写回同目录 `.json`）。返回 `path` / `projectPath`；HTML 来源另有 `sourcePath` / `note`。也会记住当前项目 |
| `project save` | 手动写盘（一次性命令成功后本来就会自动保存） |
| `project info` | 返回 `project`（`name/pageCount/currentPageId/currentPageName/pages`）与 `path` |
| `project outline [--no-widgets]` | 页面树 + 控件清单（`path/types/widgetCount/widgets[]`，每条带几何与 `action`）；不传 `--no-widgets` 时逐条列控件 |
| `project diff A.json B.json [--brief]` | 两版原型的**控件级**差异：`counts`、`pages.added/removed/changed`、`widgets.added/removed/changed`、`theme`、`defaultStyles`；`--brief` 只给改动字段名 |
| `project theme --set primary=#2563eb --set radius=10 [--show]` | 写项目主题令牌（`theme` 字段）；导出注入 `:root{--fb-*}`，控件 `--style` 可直接写 `var(--fb-primary)`。新增组件级令牌见「主题」 |
| `project styles --for TYPE --style k=v [--replace] [--clear] [--show]` | 按控件类型预置样式（`defaultStyles`），`add/upsert` 时自动合并；`--clear` 删该类型（不带 `--for` 删全部） |
| `project css --set CSS\|--file PATH\|--show\|--clear` | 项目级自定义 CSS（`customCss`）：导出 HTML / `render` / `export png` / 预览 iframe 生效；编辑器画布不注入，避免改坏编辑器 UI。`--file -` 读 stdin |
| `project sync-chrome --from PAGE_ID [--to all\|PAGE_ID(可重复)] [--prefix PREFIX(可重复)] [--id WIDGET_ID(可重复)]` | 母版同步：把源页 `nav_`/`topbar_` 前缀控件复制到其它页（先删同前缀再插入新 id 副本）。自定义侧栏（例如 `custom_` 前缀或 4 个 `html` 控件）用 `--prefix custom_` 或 `--id a,b` 纳入 |

### page

| 命令 | 说明 |
|---|---|
| `page add [NAME] [--parent FOLDER_NODE_ID] [--width W] [--height H]` | 新页（默认「新页面」）并设为当前页；`--parent` 必须是 folder 的 node id，传错会报错 |
| `page list` | 每页 `id/name/width/height/widgetCount/current` |
| `page get PAGE_ID` | 返回页面**连同全部 widgets** |
| `page rename PAGE_ID NAME` | 同步 tree 节点 label |
| `page switch PAGE_ID` | 改 `currentPageId`，影响后续不带 `--page` 的命令 |
| `page duplicate PAGE_ID [--name N] [--no-switch]` | 整页复制（默认名「原名 副本」）：重建控件 id、重映射 toggle 目标、插到原节点之后；默认切到副本 |
| `page delete PAGE_ID [--allow-empty]` | 删页并移除 tree 节点；最后一页默认拒绝 |
| `page resize PAGE_ID [--width] [--height]` | 改画布尺寸，返回 `outOfBounds`（超出新画布的控件 id） |
| `page clear PAGE_ID` | 清空该页全部控件（重建前用，免逐条 remove） |
| `page replace PAGE_ID --file PATH\|-` | 原子重建：清空整页 → 应用同一份 batch ops；任一 op 失败整页回滚 |
| `page delete PAGE_ID` | 同时清理指向该页的 `goto` 与被删控件的 `toggle`，返回 `danglingActions` |

### tree

| 命令 | 说明 |
|---|---|
| `tree list` | 扁平列出节点：`id/type/label/depth/path/pageId/childCount`，page 另有尺寸与控件数 |
| `tree add-folder [LABEL] [--parent FOLDER_NODE_ID]` | 新建文件夹（默认「新建文件夹」） |
| `tree rename NODE_ID LABEL` | 同步页面名称（page 节点） |
| `tree move NODE_ID TARGET_ID [--position inner\|before\|after]` | `inner` 只能进文件夹；不能移进自己或子孙 |
| `tree delete NODE_ID [--allow-empty]` | 删节点；文件夹下的页面一并删除；最后一页默认拒绝 |

项目默认至少保留一页：删到空项目要 `--allow-empty`（或 `project new --blank`）。空项目在 Vue 编辑器里打不开，导出 HTML 也只有「暂无页面」，`export png` 会直接报错。

### widget

所有子命令都支持 `--page PAGE_ID`（省略 = 当前页；也可以写**页面名称**）。

| 命令 | 说明 |
|---|---|
| `widget types [--with-defaults]` | 34 种控件；每个带 `box` 盒模型；`--with-defaults` 再加 `defaultProps/defaultSize/defaultStyle` |
| `widget icons [--search T]` | 293 个 Element Plus 图标名，`--search` 不区分大小写 |
| `widget styles` | style 契约：`blocked` / `unitless` / 数字补 px 规则 |
| `widget add TYPE [--x X] [--y Y] [--width W] [--height H] [--id ID] [--name NAME] [--centered] [--hidden\|--shown] [--set k=v] [--style k=v] [--action SPEC] [--auto-height] [--grow-page]` | 放置控件；默认尺寸来自组件库，位置自动夹进画布。`--auto-height` 支持 `text`（盒模型估算）与 `html`（无头浏览器实测内容高度）；**控件比画布高/宽时该轴保留请求坐标**（越界交给 `validate`）。`--grow-page` 改为把页面撑到控件右下角，返回 `pageGrown:{width,height}`。`--name` 让图层列表可读 |
| `widget set ID [--name] [--set k=v] [--style k=v] [--action SPEC\|none] [--hidden\|--shown]` | 浅合并 props/style；`--action none` 清除动作 |
| `widget upsert TYPE ID [--x X] [--y Y] [--width] [--height] [--name] [--hidden\|--shown] [--set] [--style] [--action] [--replace] [--auto-height] [--grow-page]` | 按稳定 id 幂等；**不传 `--x/--y` 保留旧坐标**；`--replace` 先重置为组件默认（含 `defaultStyles`）再写入；超长控件与 `--grow-page` 规则同 `add` |
| `widget clear ID [--props] [--style] [--action]` | 清空补丁；默认清 props+style |
| `widget order ID (--front\|--back\|--forward\|--backward\|--z N)` | 显式层级；返回 `widget` 与完整 `stack` |
| `widget move ID --x X --y Y` | 移动并夹进画布 |
| `widget resize ID --width W --height H` | 调整尺寸（最小 1）并夹进画布 |
| `widget find [--text T] [--type T]` | 在 `name`/`type`/props JSON 里找，大小写不敏感 |
| `widget list [--brief]` | 当前页控件摘要（含 `action`）；`--brief` 只给 `id/type/name/x/y/width/height/action` |
| `widget remove ID` | 删除 |
| `widget batch [--file PATH] [--continue-on-error] [--quiet] [--prune PREFIX[,PREFIX]]` | 一次应用多操作，只读写一次；`--prune` 清掉本批未 upsert 的旧控件，`--quiet` 精简 results（见下） |

`upsert` 未传 `x`/`y` 时**保留旧坐标**（新控件才落到 0,0）。`add`/`upsert`/`move`/`resize` 的返回带 `clamped` 与 `final:{x,y}`：被画布夹回时不再是静默改动。

`add` 不传 `--height` 时会读主题的 `theme.buttonHeight` / `theme.controlHeight`（见「主题」），没设才用组件默认尺寸。

`--hidden` 就是写 `style.display='none'`（`--shown` 移除），`toggle` 翻转的正是这个内联值，所以“初始隐藏 + 点击打开”不需要额外字段。批量 op 用 `hidden: true`。

**空项目先建页**：`project new --blank` 之后直接写控件会报 `当前没有页面：先执行 page add 新页面 NAME 建一页…`，不是静默失败。

### layout

所有命令支持 `--page PAGE_ID`，省略 `--id` 时操作**整页控件**；`--id` 可重复。

| 命令 | 说明 |
|---|---|
| `layout align --mode left\|center\|right\|top\|middle\|bottom [--reference selection\|page] [--id ...]` | 对齐到选中控件包围盒（默认）或整页 |
| `layout distribute [--axis horizontal\|vertical] [--gap N] [--id ...]` | 省略 `--gap`：首尾不动、均分；给 `--gap`：从第一个开始按固定间距排 |
| `layout grid [--columns N] [--gap N] [--area x,y,w,h] [--id ...]` | 等宽网格（会改写宽度），默认整页、2 列、24px 间距 |
| `layout duplicate [--count N] [--dx 0] [--dy 24] [--id ...]` | 克隆并逐份偏移，新 id |
| `layout stack [--axis horizontal\|vertical] [--gap N] [--id ...]` | 从第一个控件开始紧贴堆叠（与 distribute 不同） |

返回值统一带 `clamped`：被夹回画布边界的控件数量。

### validate

校验整个项目；`--page` 只校验指定页（其它页不报 issue，也不跑探针）。

```bash
$CLI --json --project app.json validate --overlap                     # 基础检查 + 内容重叠
$CLI --json --project app.json validate --overlap --render             # 再用无头浏览器探查真实溢出
$CLI --json --project app.json validate --overlap --render --page 项目集 --concurrency 4   # 只探指定页，4 路并发
$CLI --json --project app.json validate --overlap --allow-layer        # 允许“交互控件叠在卡片/表格上”的刻意层级
$CLI --json --project app.json validate --overlap --ignore-widget w_1  # 跳过指定控件的重叠检查（可重复）
$CLI --json --project app.json validate --fail-on warning              # warning 也视为失败（退出码 1）
```

返回 `{ok, issueCount, errorCount, warningCount, issues, ignoredOverlaps?, render?}`；每条 `issues[]` 带 `severity`（`error` / `warning`），`ok = errorCount == 0`。`issues[]` 含 `page/pageId/code/severity/widgetId/widgetType/widgetName/message`。`render` 含 `{ok, overflowCount, method, warning?, overflows, pages, concurrency, failures}`；单页探针超时/失败只进 `failures`（`{pageId, pageName, error}`），不改变其它页结果。

| code | severity | 含义 |
|---|---|---|
| `out_of_bounds` | error | 控件超出画布 |
| `table_clipped` | error | `autoHeight=false` 且高度小于表头 + 行 |
| `table_overflows_page` | error | 表格撑高后超出画布底部 |
| `table_row_overflow` | error | 单元格文字折行后需要的高度 > `rowHeight`（按 `columnWidths` 与 `cellPadding` 估算） |
| `render_overflow` | error | `--render` 时无头浏览器实测控件 `scrollHeight/scrollWidth` 溢出 |
| `dangling_action` | error | `goto` 目标页不存在，或 `toggle` 目标控件不存在 |
| `empty_text` | warning | text/button/link/tag 的 `text` 为空 |
| `text_overflow` | warning/error | 文本按盒模型估算超出控件高度（读该控件 `style.padding` / `style.lineHeight`）；差 ≤2px 为 warning，差更多为 error |
| `duplicate_id` | error | 同页控件 id 重复 |
| `overlapping` | warning | 两个内容控件交叠；card/container/dialog/messagebox 包住子控件**不算** |

- `--allow-layer`：zIndex 相差 ≥1，且交互控件（`button/link/input/select/tag`）叠在 `table/card/container/html` 上时豁免，计入 `ignoredOverlaps`。
- **装饰图标不算重叠**：`icon` 控件（≤ 48×48）完全落在另一个控件包围盒内时自动豁免（计 `ignoredOverlaps`）；其它刻意叠放用 `props.ignoreOverlap=true`。
- `--ignore-widget ID`：被列出的控件不参与重叠检查（其它检查照常）。
- `--render`：**逐页**用 `buildExportHtml(project, {probe:true, bare:true})` 生成页面，无头 Chrome 执行探针，把每个 `[data-widget-id]` 的真实 `scrollHeight/clientHeight` 差异写回 DOM；能抓到 `html` 容器内容溢出和单元格折行，这是静态估算看不到的。**`--page` 只探指定页**（可重复/逗号），页与页默认 **2 路并发**（`--concurrency N` 可调），`--timeout` 是**每页**超时；单页超时/失败记录在 `render.failures` 并继续其它页。表格会进一步指出**最宽的单元格在第几行第几列、超宽多少**；`ellipsis` 单元格主动跳过（裁切是预期行为）。需要本机 Chrome/Chromium/Edge，`--browser PATH` 可指定；2px 内的取整误差按静态检查同款容差忽略。
- `--fail-on error|warning`：**显式传入**才改退出码（`error` 只让 error 退出 1，`warning` 让 warning 也退出 1）；不传时像旧版一样总是退出 0，是否交付看返回的 `ok` / `errorCount`（脚本里建议判断 `ok`）。
- 重叠检测已按包围盒分桶，500 控件不再做 12 万次两两比较。
- `text_overflow` / `table_row_overflow` 是估算：默认盒模型是 4px 上下内边距 + 1.5 行高，控件自己写了 `--style padding=0 --style lineHeight=1.2` 时估算会跟着变（这就是紧凑标签不再误报的原因）；自定义字体/字距仍可能偏保守，按提示放大盒子即可。

### scaffold

| 命令 | 行为/默认 | 返回 |
|---|---|---|
| `scaffold admin [--name 首页] [--nav 项目集,服务器,JDK,Maven] [--active 首项] [--brand 项目名] [--subtitle "…"] [--sidebar 224] [--topbar 72] [--nav-goto "项目集=page_a,服务器=page_b"] [--nav-icon [NAME\|label=Icon]] [--breadcrumb TEXT] [--user NAME] [--version TEXT]` | 新建一页；侧栏/顶栏控件 id 前缀 `nav_`/`topbar_` | `page/pageName/sidebar/topbar/content/activeNav/navItems/chromeWidgetIds` |
| `scaffold stats --x 256 --y 184 [--width 1136] [--count 4] [--label 重复] [--value 重复] [--note 重复]` | 指标卡高 100，可带副文本 | `page/widgets/count/cardWidth` |
| `scaffold table --x 256 --y 416 [--width 1136] [--title 数据列表] [--subtitle ""] --columns "a,b,c" [--row "x\|y\|z"] [--row-json FILE\|JSON] [--row-actions "编辑=goto:page_x,删除"] [--column-width px] [--row-height 44] [--variant bordered\|plain\|zebra] [--no-filters] [--no-pagination]` | 筛选区 88px（搜索框自带 `Search` 图标）；列宽走 px 模式；行可含对象单元格；`--variant` 直接出无竖线的现代数据表 | `page/widgets/tableHeight/blockHeight/variant` |
| `scaffold form --x 256 --y 252 [--width 1136] [--title 基本信息] [--columns 3] [--field "标签\|kind\|值\|选项1,选项2[\|span=3\|state=error\|help=…\|error=…]"]` | 1–4 列，字段可跨列与带表单态 | `page/widgets/blockHeight/columns` |
| `scaffold state --kind empty\|loading\|error [--x --y --width --height] [--title T] [--description D] [--action-text 按钮]` | 居中状态块（空列表/加载中/失败） | `page/widgets/blockHeight` |
| `scaffold field --label L [--kind input] [--value V] [--options a,b] [--span N] [--state error] [--help H] [--error E] [--required] [--placeholder P] [--x --y --width]` | 单个「标签 + 控件 + 提示」；`--help` 不带值时打印命令帮助，命令帮助也可用 `-h` | `page/labelWidgetId/fieldWidgetId/tipWidgetId` |
| `scaffold modal [--title 确认操作] [--text …] [--confirm-text 确定] [--cancel-text 取消] [--width 480] [--height N]` | 确认弹层：遮罩 + 面板 + 标题/正文 + 两个按钮，**默认全部隐藏**；两个按钮已绑定多目标 `toggle` 关闭 | `page/overlayId/panelId/widgetIds/triggerAction/closeAction` |

`scaffold stats|table|form|state|field` 支持 `--page PAGE_ID`（默认当前页）；`scaffold admin` 总是新建一页。

- `stats` 的 `--label`/`--value` 数量必须等于 `--count`（默认 4）；`--note` 可给每个卡加副文本。
- `admin` 的 `--nav-goto` 把导航文字直接绑 `goto`（值可以是 page id 或**页面名称**），`--nav-icon` 一次出图标（不带值时所有项用 `Menu`，也可 `label=Icon` 逐个指定），不用再手抄 `navItems[].textWidgetId` + `move` 补图标。
- `form` 字段第 5 段起可追加 `span=N`（跨列）、`state=error|success|disabled|readonly`、`help=…`、`error=…`、`placeholder=…`、`required`；旧的四段写法仍可用。
- `table --row-json` 接收 JSON 数组（或 `@file.json`），单元格可以是 `{text,color,background,bold,align,link}`；`--row-actions` 写成 `文本=goto:page_x` 逗号分隔，最后一个写纯文本表示不可点。
- `table` 的 `--row` 仍用 `|` 分列；`--column-width` 给几列就写几个。

### 主题（design tokens）

```bash
$CLI --json --project app.json project theme \
  --set primary=#2563eb --set radius=10 --set font=13 \
  --set text=#111827 --set muted=#6b7280 \
  --set bg=#f5f7fb --set surface=#ffffff --set border=#e5e7eb
```

- 写进项目 JSON 的 `theme` 字段，导出时注入 `:root{--fb-primary:…;--fb-radius:10px;--fb-font:13px;…}`（数字型 token 自动补 `px`），画布也把同一批变量挂在页面上。
- 导出基础控件已用 `var(--fb-radius,4px)` / `var(--fb-primary,#2563eb)`，所以设一次主题 6 页一起变。
- **组件级令牌**（不用再逐个控件 `--style borderRadius=8`）：

| token | CSS 变量 | 作用 |
|---|---|---|
| `buttonRadius` | `--fb-button-radius` | 按钮圆角（默认回退 `--fb-radius`） |
| `controlRadius` | `--fb-control-radius` | input/textarea/select 圆角（默认回退 `--fb-radius`） |
| `buttonHeight` | `--fb-button-height` | `widget add button` 不传 `--height` 时的默认高度 |
| `controlHeight` | `--fb-control-height` | `widget add input/select/number/date/time` 不传 `--height` 时的默认高度 |

- 单个控件仍可用 `--style borderColor="var(--fb-primary)"` 之类覆盖，`--style` 的任意 CSS 值原样透传。
- `project theme --show` 只读返回当前 `theme`。

### 组件级默认样式（defaultStyles）

主题令牌只能覆盖圆角/颜色/高度这类共享值；按钮的阴影、字重、padding 这种“每个按钮都一样”的样式用 `defaultStyles`：

```bash
$CLI --json project styles --for button --style borderRadius=8 --style fontWeight=500 --style padding="0 16px"
$CLI --json project styles --for input  --style borderRadius=8 --style background=#ffffff
$CLI --json project styles --show
$CLI --json project styles --for button --clear      # 删掉 button 的默认样式
$CLI --json project styles --clear                   # 删掉全部
```

- 存进项目 JSON 的 `defaultStyles: {button: {...}, input: {...}}`；`widget add` / `upsert`（含 `--replace` 重置）与批量 op 都会自动合并。
- 合并顺序：组件默认样式 → `defaultStyles[type]` → 单次 `--style`；越后面的越优先。
- 画布几何键（`width/height/position/...`）同样被接管：写进去会进 `warnings` 并被忽略。
- 编辑器打开再保存不会丢 `theme` / `defaultStyles`。

### 项目级自定义 CSS（customCss）

表头字重、focus 环、表格行 hover 这类默认样式压不住时，写一次项目级 CSS，而不是每个控件叠样式或塞隐藏的 `html` 控件：

```bash
$CLI --json project css --set '.export-table th{font-weight:600}'
$CLI --json project css --file ./custom.css        # --file - 读 stdin
$CLI --json project css --show
$CLI --json project css --clear
```

- 存进项目 JSON 的 `customCss` 字符串；导出 HTML 注入 `<style id="project-custom-css">`，`render` / `export png` / 预览 iframe 都带上它，`validate --render` 也按同一份 CSS 测溢出。
- **编辑器画布不注入**：避免项目 CSS 改坏编辑器 UI；画布上看不到的差异以导出为准。GUI 打开/保存会原样保留该字段。
- `</style>` 会被转义，不会截断导出文档。

### export / serve

| 命令 | 说明 |
|---|---|
| `export html PATH [--overwrite] [--no-outline] [--no-title] [--no-fit] [--presentation] [--landing PAGE_ID]` | 单文件离线 HTML（内嵌 `#prototype-project`，可被编辑器/CLI 再打开）。`--presentation` = 无目录树 + 无页标题 + 不缩放；`--landing` 指定打开时落地的页（不改项目 `currentPageId`） |
| `export png PATH.zip [--overwrite] [--browser PATH] [--scale 1] [--timeout 60] [--only PAGE_ID] [--pages a,b] [--no-outline] [--no-title] [--no-fit] [--presentation]` | 每页截图 + 打包 zip；`--only`（可重复/逗号）只导指定页，迭代时不再全量重截；后四个只影响 zip 根的整站 `index.html` |
| `serve [--port 3848] [--host 127.0.0.1] [--detach [--pid-file PATH] [--log PATH]] [--no-outline] [--no-title] [--no-fit] [--presentation]` | 导出到临时目录并起本地 HTTP。默认前台阻塞；`--detach` 后台运行并立即返回 `url/pid/pidFile/log/directory` |
| `render --page PAGE（可重复）/ --pages a,b -o PATH.png\|DIR [--scale 2] [--overwrite] [--browser PATH] [--timeout 60]` | **快速截图**：不打包、不写单页 HTML。单页输出文件；多页或 `-o` 是目录时输出 `<页面名>.png`（重名 `-2`）。每页仍是一个浏览器进程（约 1s） |

- 目标文件已存在时必须 `--overwrite`（`project new` 与 `export *` 同理），否则报错。
- `export html` 返回 `{output, bytes, method:"buildExportHtml", options}`。
- `export png --only` 的 `index.html` 也只含选中页，`manifest.pages` 只列实际导出的页；未知 page id 直接报错。
- `render` 返回 `{output, bytes, format:"png", engine, scale, pageId, pageName, width, height}`；目标文件已存在需 `--overwrite`。
- 窄视口默认整体缩放画布；只减去 `main` 的真实左右内边距，所以 `--no-outline` 下 1440 视口就是 1:1（不再固定留 48px 白边）。`--no-fit` / `--presentation` 关闭缩放。

### 会话

| 命令 | 说明 |
|---|---|
| `undo` / `redo` | 撤销/重做上一条**已保存**的修改；没有历史会报错 |
| `status` | `open/projectPath/sourcePath/modified/canUndo/canRedo` + 项目摘要；没有打开项目时返回 `open:false`，并带 `rememberedProject`（上次打开但已不可用的路径为 `null`）与 `sessionWarning` |
| `repl` | 交互模式；不带子命令也进入。命令同 CLI（不带模块前缀），`help`、`quit`；**不自动保存** |

## 输出约定

- 永远加 `--json`。成功：`{"ok": true, ...}`。
- `DocumentError`（业务错误）：stderr 输出 `{"ok": false, "error": "..."}`，退出码 **1**。
- Click 用法错误（未知选项、`--mode` 取值非法等）：stderr 是 `Error: ...` 文本，退出码 **2**——**不是** JSON。
- `--style` 有被忽略或未知的键时，结果里带 `warnings: ["style.width 由画布接管…"]`，命令仍成功。
- `widget batch --continue-on-error` 时顶层仍是 `ok: true`，**必须看 `failed`**（`applied`/`failed`/`results[]`；失败项带 `id` 与 `error`）。成功的 `results[]` 也始终带 `id`（`--quiet` 只去掉 `widget` 载荷）。
- 批量失败消息统一是 `ops[3]（upsert tbl_x）失败：…`：带序号、op、控件 id 与原因；参数类型错（例如 `height` 传了字符串）也不会漏 Python 栈。
- `validate` 的 `ok` 只由 `errorCount` 决定；warning（空文案、≤2px 文本溢出、重叠）不阻断交付。`--fail-on warning` 可让 warning 也退出 1。
- `--render` / `--only` / `--prune` 等新选项不改旧结果字段；新增字段（`severity/errorCount/warningCount/pruned/clamped/final/navItems`）都是追加。
- 常见结果字段：`projectPath`（写盘 JSON）、`sourcePath`（来源 HTML，仅 HTML 打开时）；导出另有 `output`。

## 坐标、尺寸与盒模型

- 画布默认 1440×900；`page resize` 最小 320×240。
- `add`/`move`/`resize` 会把控件夹进画布（不会报错）；`--centered` 让 `--x/--y` 成为中心点。
- **超长控件不再被夹到左上角**：控件比画布高/宽时（例如 `html --auto-height` 实测 1500 高、页面 900），该轴保留请求坐标，越界交给 `validate` 报 `out_of_bounds`；需要画布跟着长时加 `--grow-page`（batch：`growPage: true`），页面撑到 `x+width` / `y+height` 并在结果里返回 `pageGrown`。
- 常用栅格：侧栏 224、顶栏 72、内容区从 `x=224/256, y=72` 开始，块间距 24–32。
- **文本盒模型**：`.w-text` 有 4px 上下内边距 + 1.5 行高，所以单行需要 `fontSize × 1.5 + 8` px（13px → ≈28px）。多行再乘行数。`widget types` 的 `box` 字段是同一份常量；`validate` 的 `text_overflow` 用它估算。**控件自己写了 `--style padding` / `--style lineHeight` 时，估算按该控件的真实盒模型算**（`padding:0; lineHeight:1.2` 的 12px 标签只需 ≈14px），紧凑排版不再误报。`props.verticalAlign`（`top/middle/bottom`）控制盒内对齐。
- **表格高度与宽度**：列宽按 `width - 左右边框/内边距` 计算（border-box），给 table 加 `--style border` 不会再触发 `render_overflow`。表头真实高度 = `max(headerHeight, 2 × cellPaddingY + 1.5 × fontSize)`，`autoHeight`（默认开）用它撑容器，容器高度再加边框/内边距；关掉后高度不足会裁掉末行（`table_clipped`）。`headerHeight=34 + cellPadding=12` 会自动抬到 44，不用手算。单元格折行按 `cellPadding`（默认 8）扣掉左右内边距后再估算。
- **层级**：导出按 `zIndex` 升序排序并重新编号；不要依赖“后添加的在上面”，用 `widget order`。

## style 契约

`--style` 是**任意 CSS**，不是白名单；camelCase / kebab-case 都行，数字补 `px`。

- 只有画布几何键被接管并忽略（会写进 `warnings`）：`position`、`left`、`top`、`right`、`bottom`、`width`、`height`、`zIndex`/`z-index`。位置/尺寸用 `--x/--y/--width/--height`，层级用 `widget order`。
- 数字保持无单位的键：`fontWeight`、`opacity`、`lineHeight`、`flex`、`flexGrow`、`flexShrink`、`order`、`zoom`、`aspectRatio`、`scale`、`columns`、`tabSize`、`fontSizeAdjust`。`lineHeight` 写 `1.5`，不要写 `20`。
- 其它数字一律补 `px`：`padding=0`、`borderRadius=8`、`letterSpacing=1`、`gap=12`。
- `--style` 永远覆盖组件默认外观；深色侧栏就是 `card` + `background=#111827 border=0 borderRadius=0 padding=0`。
- 未知属性也会写入并给 warning；若属性名拼错，浏览器会忽略这条声明（导出看不出效果），用 `widget styles` 对一遍。

示例：

```bash
--style padding=0 --style boxShadow="0 2px 8px rgba(0,0,0,.12)" --style lineHeight=1.6
--style fontFamily=Georgia --style letterSpacing=0.5 --style borderBottom="1px solid #e5e7eb"
```

## 控件属性

`--set` 的值能解析成 JSON 就按 JSON（`--set checked=true`、`--set rows=[["a"]]`），否则当字符串。

| 类型 | props | 典型用途 |
|---|---|---|
| `text` | `text`、`verticalAlign`（`top/middle/bottom`）、`ellipsis`（单行省略 + title 全文） | 标题、标签、说明、指标数值（靠 `style` 调字号/颜色/字重）；长路径用 `ellipsis` |
| `button` | `text`、`icon`、`iconOnly`、`iconPosition`（`left`/`right`） | 主/次操作、工具栏、弹层确认；`text` 留空且有 `icon` 时就是纯图标按钮，不再回落成「按钮」 |
| `link` | `text`、`href`（`#page-<id>` 在导出里切页） | 行内跳转、表格外的“查看更多” |
| `tag` | `text`、`variant`（`default/success/warning/danger/info`）、`icon` | 状态徽标：运行中、失败、已归档 |
| `icon` | `icon`（Element Plus 名，见 `widget icons`） | 导航图标、状态图标、空态插画 |
| `image` | `src`（data URL 或 http） | 截图、图表、logo 占位 |
| `avatar` | `text` | 用户/成员/服务标识 |
| `divider` | — | 分组分隔线（顶栏、品牌区） |
| `connector` | `start end points label strokeWidth` | 折线、分支标签及同页节点锚点 |
| `arrow` | `startX startY endX endY strokeWidth` | 独立直箭头 |
| `input` / `textarea` | `value`、`placeholder`、`state`（`default/error/success/disabled/readonly`）、`help`、`error`、`disabled`、`readonly`；`input` 另支持 `icon`（左侧前缀）与 `suffixIcon`（右侧） | 表单单行/多行文本；`state` 表达校验失败、只读、禁用；搜索框 = `input` + `icon=Search` |
| `number` | `value`、`min`、`max` | 端口、副本数、配额 |
| `slider` | `value`、`min`、`max` | 阈值、资源配额 |
| `rate` | `value`（1–5 星） | 评分 |
| `date` / `time` | `value`、`placeholder` | 时间范围筛选、发布时间 |
| `select` | `placeholder`、`options`（数组）、`value`、`state`、`help`、`error`、`icon`（左侧前缀） | 枚举选择；**`value` 为空才显示 placeholder** |
| `checkbox` / `switch` | `text`、`checked` | 启用/停用、多选 |
| `radio` | `text`、`checked`、`name` | 互斥策略选择 |
| `card` | `title`、`content`（`''` 表示不渲染；两者都 `''` 时是空白盒子） | 卡片容器、侧栏/顶栏背景块、面板 |
| `table` | `columns`、`rows`、`columnWidths`、`columnWidthMode`（权重/`px`）、`columnAligns`、`headerHeight`、`rowHeight`、`autoHeight`、`cellAlign`、`headerAlign`、`rowActions`、`rowActionsHeader`；外观：`variant`（`bordered`/`plain`/`zebra`）、`headerBackground`（`''`=透明）、`cellPadding`、`borderColor`、`rowDivider`（`false` 去掉行分隔线） | 数据列表；“操作”列用 `rowActions`，不要叠 link 控件 |
| `tabs` | `tabs`（数组）、`active`、`content` | 页签切换 |
| `alert` | `text`、`description`、`variant`、`icon`（Element 图标名或字形） | 页面级提示条（警告/成功）；`icon=Warning` 渲染 SVG，`⚠` 仍按字形输出 |
| `message` | `text`、`variant`、`icon`（Element 图标名或字形） | 行内操作结果 |
| `progress` | `percentage` | 构建/上传/用量进度 |
| `pagination` | `total`、`pageSize`、`currentPage` | 列表分页 |
| `breadcrumb` | `items`（数组） | 当前页路径（`scaffold admin --breadcrumb` 自动生成） |
| `steps` | `items`（数组）、`active` | 流程进度 |
| `container` | — | 逻辑分组（无背景无边框） |
| `html` | `html`（手写静态 HTML/CSS 片段，见下）、`scope`（`true` 时 `<style>` 自动加作用域前缀） | 任何摆不出来的结构：时间轴、代码块、甘特条 |
| `dialog` / `messagebox` | `title`、`content`、`cancelText`、`confirmText` | 遮罩弹层（配 `toggle:`） |
| `loading` | `text` | 加载态 |

表格单元格可以是字符串，也可以是 `{text,color,background,bold,align,link,tag,icon,ellipsis}` 对象；`columnAligns` 按列覆盖 `cellAlign`。GUI 里改对象单元格文字只改 `text`，颜色/链接保留。

- `cell.tag: true` 把颜色/底色收进一枚胶囊（td 不再整格铺色）；`cell.icon` 前置 Element 图标；`cell.ellipsis: true` 单行省略并用 `title` 保留全文（长路径首选）。
```json
{"text":"运行中","tag":true,"color":"#15803d","background":"#eaf8ef"}
```

- `cell.link` 真的可点：`"#page-PAGE_ID"` 导出成站内 `<a href>`（点击切页），其它 URL 打开新标签；不再是只加手型光标。
- `rowActions` 给表格**末尾追加一列**操作按钮：

```json
{"columns":["项目名称","类型","服务器"],"rows":[["fast-web","Vite","生产 A"]],
 "rowActions":[{"text":"编辑","action":"goto:page_edit"},
                {"text":"构建","action":"url:https://ci.example.com"},
                {"text":"删除"}]}
```

表头默认「操作」（`rowActionsHeader` 可改），每个动作渲染成小号文字按钮，`goto/toggle/url/back` 与控件 action 走同一套事件委托；没有 `action` 的动作是灰字不可点。**操作列宽度按文案估算**（CJK 12px/字、其它约 6.7px，下限 96、上限 240，且不超过表宽 60%），两个 4 字中文动作也不用缩成 2 个字；`toggle` 同样支持 `toggle:a,b`。

### 表单态

`input` / `textarea` / `select` 的 `props.state` 直接描述评审要看的五种状态，画布与导出同一份渲染：

| state | 效果 |
|---|---|
| `default` | 普通输入框 |
| `error` | 红框（`#f56c6c`）+ `props.error` 文案（没有 error 则用 help） |
| `success` | 绿框（`#67c23a`） |
| `disabled` | 灰底 + `disabled` 属性 |
| `readonly` | 灰底 + `readonly` 属性 |

`props.help` / `props.error` 渲染在控件框**下方** 11px 小字，不占盒模型高度；放字段时下方留 18px，别让提示压到下一个控件。`props.required` 由 `scaffold form|field` 转成 label 的 `*`。

- `props`/`style` 是**浅合并**：数组（`rows`、`options`、`columns`、`items`）整体替换，不是逐项合并。
- `columnWidths` 默认按**权重**归一化；`columnWidthMode: "px"` 时保留像素，余量补最后一列。
- 组件的标题/文案只在**缺省**时用占位值：`--set title=''` 或 `content=''` 明确表示不渲染，`alert`/`tag` 同规则。

### 流程图折线连接器

先创建节点并为其设置稳定 ID，再在同一页创建连接器。`start` / `end` 可用 `{x,y}` 页面坐标，也可用 `{widgetId,side,offset?,gap?}` 绑定节点。`side` 为 `top/right/bottom/left`，`offset` 为沿边比例（默认 `0.5`），`gap` 为边缘向外间距（默认 `0`）。`points` 是按顺序排列的页面坐标转折点。移动或缩放节点时，连接端跟随，手工转折点保持原坐标。`label` 是选填分支文案。

```bash
$CLI --json --project app.json widget add connector --page 全流程总览 --id review_return \
  --set 'start={"widgetId":"review","side":"right"}' \
  --set 'end={"widgetId":"submit","side":"right"}' \
  --set 'points=[{"x":1260,"y":540},{"x":1260,"y":310}]' \
  --set 'label=修改后重提' --style color=#8C4712
```

### HTML 容器（兜底控件）

HTML 兜底只承载当前组件库无法表达的局部静态片段。画布、预览、导出 HTML 三处渲染同一份内容。

```bash
$CLI --json --project app.json widget add html --id timeline --x 256 --y 184 \
  --width 480 --height 220 \
  --set 'html=<div class="tl"><div class="tl-item"><b>10:00</b> 构建开始</div><div class="tl-item"><b>10:04</b> 部署完成</div></div><style>.tl{display:grid;gap:8px;padding:12px}.tl-item{padding:8px 10px;border-left:3px solid #409eff;background:#f5f9ff}</style>'
```

- 值里的 HTML 直接写成 `--set html='…'`；只有能解析成 JSON 的值才会按 JSON 处理，HTML 片段按字符串存。
- **生效**：普通结构标签、内联 `style`、`<style>`、`<img>`（含 data URL）、`<svg>`、`<table>`。
- **被剥离**：`<script>`、`<noscript>`、`<iframe>`/`<object>`/`<embed>`/`<base>`/`<link>`/`<meta>`、所有 `on*` 事件属性、`javascript:` / `vbscript:` / `data:text/html` 开头的 `href`/`src`。原文仍保存在 `props.html` 里，只是渲染与导出时被净化。
- **样式作用域**：编辑器画布用 Shadow DOM 隔离，写错选择器不会污染界面；导出 HTML 默认按原样内联注入，`<style>` 作用于整页。需要导出也隔离时加 `--set scope=true`：`<style>` 里每个选择器自动加上本控件的 `[data-html-scope]` 前缀（`body`/`:root`/`html` 改成作用域盒子自身，`@media` 递归，`@keyframes` 不动），多个 `html` 控件不再互相污染。
- **尺寸与溢出**：和其它控件一样由 `x/y/width/height` 决定，默认 `overflow:hidden` 裁剪；内容比控件高时用 `--auto-height` 让无头浏览器实测内容高度并自动撑高（见下），或 `--style overflow=auto` 内部滚动。
- 不支持 Vue 模板/插值，也不执行脚本；需要点击交互仍用 `--action goto/toggle/back/url` 绑在容器上。

```bash
# 自动高度：渲染真实内容、读 scrollHeight，再写回控件 height（找不到浏览器时给 warning，不改高度）
$CLI --json widget add html --id timeline --x 256 --y 184 --width 480 --height 40 --auto-height \
  --set 'html=<div class="tl">…</div>'

# 导出也隔离样式：两个 html 控件各写 .tl 互不影响
$CLI --json widget upsert html side_a --x 0 --y 0 --width 220 --height 900 \
  --set scope=true --set 'html=<div class="side">导航</div><style>.side{padding:16px}</style>'
```

## 交互动作

控件可带一个动作；导出会写 `data-action` 并用事件委托实现。

| `--action` | 导出后的行为 |
|---|---|
| `goto:PAGE_ID` 或 `goto:页面名称` | 切到该页（同步更新 hash）；写入时名称会解析成 id |
| `toggle:WIDGET_ID` / `toggle:控件名称` / `toggle:a,b,c` | 显隐目标控件；逗号分隔可一次显隐多个（遮罩 + 面板 + 文字 + 按钮） |
| `back` | `history.back()` |
| `url:https://…` | 新标签打开 |
| `none` | 仅 `widget set`：删除动作 |

- 动作存在 widget 顶层的 `action`（导出也兼容 `props.action`）；`widget set --action none` 清除，`upsert` 不传则保留旧动作。
- **多目标 toggle**：`toggle:a,b` 存成 `{type:"toggle", targetId:"a", targetIds:["a","b"]}`（单目标只写 `targetId`，旧项目不变）；导出为 `data-action-target="a,b"`，点击逐个翻转。
- **初始隐藏**：给控件 `--hidden`（即 `style.display:none`），触发按钮写同一个多目标 `toggle` 就能“点开弹层”。`scaffold modal` 会把遮罩/面板/文字/按钮全部藏好并返回现成的 `triggerAction`：
```bash
$CLI --json --project app.json scaffold modal --title "删除项目" --text "删除后不可恢复。"
# { "triggerAction": "toggle:w_overlay,w_panel,w_title,w_body,w_confirm,w_cancel", ... }
$CLI --json --project app.json widget add button --id open_dialog --x 280 --y 88 --width 100 --height 36 \
  --set text=删除 --style 'background=#dc2626' --style 'border=1px solid #dc2626' \
  --action "toggle:w_overlay,w_panel,w_title,w_body,w_confirm,w_cancel"
```
- 目标写入时校验：页面/控件不存在直接报错；`goto:首页` 这种**页面名称**会解析成 page id 后存盘（名称重复时报“不唯一”并列出候选 id）。`toggle` 的目标必须与触发控件在**同一页**可见。
- 也接受 JSON：`--action '{"type":"goto","targetId":"page_x"}'`、`{"type":"toggle","targetIds":["a","b"]}`；批量 op 的 `action` 只接受字符串（`goto:...` / `toggle:a,b`）。
- 导出脚本监听 `hashchange`，所以 `link` 控件的 `href="#page-<id>"` 也会切页。
- **单页产物注意**：zip 根目录的整站 `index.html` 才有多页；每个页面目录里的 `index.html` 只有该页，`goto` 到别的页会被忽略（不会把页面清空）。

## 批量写入

```bash
$CLI --json --project app.json widget batch --file ops.json        # 或从 stdin 读
$CLI --json --project app.json widget batch --page PAGE_ID --continue-on-error < ops.json
$CLI --json --project app.json widget batch --file ops.json --quiet  # results 只留 {index,op,id,ok}
$CLI --json --project app.json widget batch --file ops.json --prune pn_env_,pn_old_  # 清掉本批没写到的旧控件
```

op 按顺序执行，**整批只读写项目一次**。每条 op 可以用 `page`（或 `pageId`）指定目标页（接受页面 id 或名称），所以 6 页可以一个批次写完，不必每页起一次进程：

```json
{"ops":[
  {"op":"upsert","type":"text","id":"home_title","page":"首页","x":24,"y":24,"props":{"text":"首页"}},
  {"op":"upsert","type":"text","id":"proj_title","page":"page_xxx","x":24,"y":24,"props":{"text":"项目集"}},
  {"op":"upsert","type":"button","id":"go","page":"服务器","x":24,"y":80,"props":{"text":"去首页","icon":"Home"},"action":"goto:首页"}
]}
```

支持：

| op | 必需字段 | 可选字段 |
|---|---|---|
| `add` | `type` | `id`、`name`、`page`、`x`、`y`、`width`、`height`、`centered`、`hidden`、`props`、`style`、`action`、`growPage`、`below`/`rightOf`+`gap` |
| `upsert` | `type`、`id` | `name`、`page`、`x`、`y`（不传则**保留旧坐标**）、`width`、`height`、`hidden`、`props`、`style`、`action`、`replace`、`autoHeight`、`growPage`、`below`/`rightOf`+`gap` |
| `set` | `id` | `page`、`name`、`props`、`style`、`action`、`hidden` |
| `move` | `id`、`x`、`y` | `page` |
| `resize` | `id`、`width`、`height` | `page` |
| `remove` | `id` | `page` |
| `clear` | `id` | `page`、`props`（默认 true）、`style`（默认 true）、`action`（默认 false） |
| `order` | `id` | `page`、`mode`（`front/back/forward/backward`）、`z`、`front: true` |

**相对定位**：`below` / `rightOf` 指向同页已有控件的 id 或唯一名称，自动补坐标——`below` 覆盖 y，`rightOf` 覆盖 x；省略时还会复制锚点的宽度（below）或高度（rightOf）。顶层表单从上往下堆时不用再手算 78 / 84 的行距：

```json
{"op":"add","type":"input","id":"name","x":304,"y":274,"width":224,"height":38,"name":"项目名称"},
{"op":"add","type":"input","id":"dir","below":"name","gap":78,"width":468,"height":38},
{"op":"add","type":"input","id":"port","rightOf":"dir","gap":16,"height":38}
```

`--prune` 在本批全部执行完后，删掉**当前页**里 id 匹配任一前缀、但本批没 add/upsert 过的控件（返回 `pruned: [id]`）。用于“把 8 个 text 换成一个 table”这类改结构：脚本只写新控件，旧 id 自动清掉，不必手写 8 条 remove。

`--quiet` 把 `results[]` 精简为 `{index, op, id, ok}`（失败时带 `error`），几百个 op 时不再返回几十 KB props/style。

```json
{"ops":[
  {"op":"upsert","type":"card","id":"bg","x":0,"y":0,"width":224,"height":900,
   "props":{"title":"","content":""},
   "style":{"background":"#111827","border":"0","borderRadius":0,"padding":0}},
  {"op":"upsert","type":"text","id":"nav1","x":24,"y":152,"width":160,"height":29,
   "props":{"text":"项目集"},"style":{"color":"#ffffff","fontSize":14}},
  {"op":"upsert","type":"table","id":"tbl","x":256,"y":200,"width":800,"height":124,
   "props":{"columns":["名称","状态"],"columnAligns":["left","center"],
            "rows":[["fast-web",{"text":"正常","color":"#059669","background":"#ecfdf5"}]]}},
  {"op":"order","id":"bg","mode":"back"},
  {"op":"upsert","type":"text","id":"old","x":0,"y":0,"props":{"text":"重建"},
   "replace":true}
]}
```

失败语义：

- 默认第一处失败就中断，**整批不写盘**（前面的 op 只在内存里）；报错固定是 `ops[i]（op id）失败：…`，带序号、op 与控件 id。
- `--continue-on-error` 跳过失败项继续，成功的 op 会落盘；结果里 `failed>0`，逐项看 `results[].error`（每条带 `id`）。
- 参数类型错（`height: "abc"`、`width: [1]`）也是 `DocumentError`：`height 必须是数字，收到：…`，不会漏 Python 栈。
- `upsert` 的 `replace: true` 先清回组件默认（含 `defaultStyles`）再写，用于重建时丢掉旧 props/style。

## PNG 压缩包

`export png` 逐页截图并打包，目录镜像页面树（folder → 目录、page → 子目录，同级重名加 `-2`）：

```text
app.zip
├── index.html               # 整站多页 HTML（可点跳转）
├── manifest.json            # project / scale / pages[]（pageId、pageName、directory、png、html、width、height）
├── 项目集/
│   ├── 项目列表/
│   │   ├── index.html       # 单页 HTML（bare：无目录树/页标题/画布边框）
│   │   └── 项目列表.png      # 与画布 1:1
│   └── ...
└── 服务器/
    └── 服务器管理/
        ├── index.html
        └── 服务器管理.png
```

- 截图由无头 Chrome/Chromium/Edge 完成，`--scale 1` 时 PNG 像素 = 画布像素；`--scale 2` 出 @2x。
- 每页起一个浏览器进程，页多时偏慢；迭代时用 `export png preview.zip --only PAGE_ID`（可重复/逗号）只重截改动页，交付时再全量。
- **只截一页用 `render`**：`render --page PAGE_ID -o shot.png [--scale 2]` 不生成 zip、不写单页 HTML，一个浏览器进程（约 1s）；比 `export png --only` 快得多。
- `--only` 时 zip 根的 `index.html` 与 `manifest.pages` 也只含选中页；未知 page id 直接报错。
- 找不到浏览器直接报错，不会产出缺图 zip。
- 目录/文件名里的 `\ / : * ? " < > |` 会替换成 `_`；按 tree 顺序导出，未挂到 tree 的页面跟在根目录后面。
- 编辑器「导出 → 导出 PNG 压缩包」产出同样的结构（应用内用前端截图，不需要本机 Chrome）。

## 常用配方

**多页导航**：建页拿 id → 按钮加 `goto`；弹窗用「遮罩 card + dialog」并给按钮 `toggle:<dialog id>`。

**多页母版（侧栏/顶栏只改一次）**：第一页用 `scaffold admin --nav-goto "项目集=page_a,服务器=page_b" --nav-icon --breadcrumb 项目集 --user 王冰冰` 建好；其余页也用 `scaffold admin` 建空壳（或 `page duplicate` 后 `page clear`），然后 `project sync-chrome --from <母版 PAGE_ID> --to all`，一次性把 `nav_`/`topbar_` 控件复制到所有页。之后改样式只需再跑一次 sync-chrome。

**侧栏母版同步**：侧栏由 `card`、`text` 和导航 `button` 等原生控件组成时，可统一使用 `side_` 前缀并运行 `project sync-chrome --from PAGE --prefix side_`。只同步几个固定控件时用 `--id side_bg,side_logo,side_nav`。源页一个都匹配不到时，命令会提示检查前缀或 ID。

**现代数据表（无竖线）**：`scaffold table ... --variant plain`，或 `widget set tbl --set variant=plain --set cellPadding=10`；`zebra` 加斑马纹，`rowDivider=false` 连行线也去掉，`borderColor`/`headerBackground` 微调颜色。`rowActions` 与 `cell.link` 仍然是真的可点——不用为了表格样式退回 `html` 控件。

**图标进控件**：搜索框 `--set icon=Search`，带清除的输入框再加 `--set suffixIcon=Close`，按钮 `--set icon=Save --set iconPosition=right`，标签 `--set icon=CircleCheck`。真需要叠一个小 `icon` 控件时，`validate` 会把“≤ 48×48 的 icon 落在另一个控件包围盒内”当装饰，不再报重叠。

**两版原型对比**：`project diff old.json new.json` 输出控件级增删改（`counts`/`widgets.changed[].changes`）；`--brief` 只给改动字段名。只想知道“现在有什么”用 `project outline`（页面树 + 每页控件与动作）。

**页面级状态**：`scaffold state --kind empty`（空列表）、`--kind loading`（加载中）、`--kind error --action-text 重试`（扫描失败）；不用拿一堆 text/card 拼。

**表格行操作**：`scaffold table ... --row-actions "编辑=goto:page_edit,构建,删除"`，或在 batch 里写 `props.rowActions`；不要再把 link 控件叠在行上（那是刻意叠加，`validate` 会报）。

**表格行类型上色**：`--row-json '[["fast-web",{"text":"运行中","color":"#059669","background":"#ecfdf5"}]]'`；对象单元格支持 `link`，导出后真的可点。

**复用整页**：`page duplicate PAGE_ID --name 新增服务器 --no-switch`，再改差异控件；比逐控件重建快，也是没有母版时的替代方案。

**重建一页**：`page clear PAGE_ID`，然后用一个 `widget batch` 重新 upsert（稳定 id + `replace` 清旧值）。

**深色侧栏**：`card` 铺满左侧（`x=0,y=0,width=224,height=<页面高>`），`style: background=#111827 border=0 borderRadius=0 padding=0`，导航文字用白色 `text`。

**摆不出来的结构**：`html` 容器兜底——时间轴、甘特条、带角标的徽标、复杂图文都写在 `--set html='…'` 里，配 `<style>` 自定义类名；比拿几十个 `text`/`card` 拼更快，也不受组件默认外观限制。

**让 1440 画布 1:1 交付**：`export html app.html --presentation`，或 `export png`（PNG 本身 1:1）。

## 常见坑

- `scaffold stats` 不传 `--count` 时默认 4，只给 2 组 label/value 会报“都需要 4 项”。
- `widget upsert` / 批量 `upsert` 不传 `x`/`y` 时**保留旧坐标**（新控件才落到 0,0）；换类型仍需 remove 后 add。
- 重建一页/一块时，旧控件不会自己消失：用 `widget batch --prune <前缀>` 清掉本批没 upsert 的旧 id，或 `page replace --page X --file ops.json` 整页原子重建。
- `--project`、`--json`、`--dry-run` 可以放在子命令后；`--page/--x/--y/--set/--style/--action/--id` 等是**子命令选项**，写到全局位置会得到“应写在子命令之后”的提示。`--strict-project` 只能在前面。
- `--strict-project` 要求显式 `--project`；`project`/`repl`/`status` 例外。
- `page *` 吃 page id，`tree *` 吃 node id；`page add --parent` 要 folder 的 node id。
- 不给 `--project` 会操作上一次会话打开的项目（`project new`/`open` 都会记住，跨进程有效）——多项目时始终显式传，或用 `--strict-project` 强制。
- `page resize` 缩小画布不会自动移动控件，先看返回的 `outOfBounds`。
- 导出文件已存在必须 `--overwrite`；`export png` 需要至少一页。
- 打开导出的 HTML 后，修改写回同目录 `.json`（不是 HTML 本身）；`sourcePath` 是来源。
- `widget batch` 顶层 `ok:true` 不代表全部成功，检查 `failed`；失败消息里的 `ops[i]` 直接对应你 JSON 里的下标。
- `project new --blank` 后直接写控件会报“当前没有页面”，先 `page add`（或不要 `--blank`）。
- 表格默认 `variant=bordered`（全描边）；想要只有行分隔线得显式 `--set variant=plain`，`zebra` 再加斑马纹。
- 文本盒子太矮会压到下方控件；按 `fontSize×1.5+8` 留高，`validate` 会报 `text_overflow`。自定义 `padding`/`lineHeight` 的控件按真实盒模型估算，不用再按默认盒模型凑高度。
- 删页会自动清理指向它的 `goto`/`toggle` 并在 `danglingActions` 里列出来；手改 JSON 删页时 `validate` 会报 `dangling_action`。
- 需要图标名时用 `widget icons --search`，不要 grep 源码。
- `html` 容器里的 `<script>` / `onclick` 不会执行（渲染前已剥离），要交互就用 `--action`。
- `html` 容器默认裁剪溢出内容；内容比控件高时用 `--auto-height`（无头浏览器实测，需要 Chrome）、调 `--height` 或 `--style overflow=auto`；`validate --render` 能直接测出来。多个 `html` 控件各写 `<style>` 时加 `--set scope=true`，导出也不会互相污染。
- `select` 的 placeholder 在 `props.value` 为空时显示；给了 `value` 就选中对应项。表格 `cell.link` 现在真的可点（`#page-…` 切页、URL 新标签）。
- 表格加 `--style border` / 大 `cellPadding` 不需要再垫背板：列宽按内容盒算、表头会自动抬高；只想要圆角时仍可加一层 card，但注意 card 的边框也会占掉 2px。
- `rowActions` 文案越长操作列越宽（上限 240、且不超过表宽 60%）；信息放不下的动作改用 `cell.link` 或详情页，不要把 6 个长按钮硬塞进 300px 表格。
- `--hidden` 写的是 `style.display='none'`，之后再用 `--style display=block` 会把隐藏覆盖掉；`toggle` 只翻转内联 `display`，别用 CSS 类做隐藏。
- `scaffold modal` 的遮罩、面板、文字、按钮是**同级控件**，触发按钮必须用返回的多目标 `toggle`；只 toggle 面板会留下浮空的文字和按钮。
- `project css` 只作用于导出/预览，编辑器画布不注入；要确认效果用 `render` 或打开导出的 HTML。
- `render` 多页仍是一页一个浏览器进程（无 CDP 依赖）；页数多时用 `--pages` 一次给全，省的是手工循环而不是进程数。

## 交付前自检

```bash
$CLI --json --project app.json validate --overlap --render   # 0 error（warning 可接受，或加 --fail-on warning）
$CLI --json --project app.json export html app.html --overwrite --landing <首页 PAGE_ID>
$CLI --json --project app.json export png app.zip --overwrite
$CLI --json --project app.json render --page <当前改的 PAGE_ID> -o preview.png --overwrite  # 迭代时 1 秒看一页
$CLI --json --project app.json export png preview.zip --overwrite --only <当前改的 PAGE_ID>  # 需要单页 HTML 时
$CLI --json --project app.json project diff <上一版>.json app.json  # 交付前确认只改了预期控件
```

检查每个结果的 `projectPath` 是否是预期文件；`export png` 再确认 `pages` 数量与路径、manifest 里的尺寸。原型要可点，就在浏览器打开整站 `index.html` 实际点一遍。

## 环境变量

| 变量 | 用途 |
|---|---|
| `PROTOTYPE_DESIGN_ROOT` | 指定原型工具仓库根（含 `src/utils/exportHtml.js`） |
| `PROTOTYPE_DESIGN_CHROME` | 指定 `export png` 与 `render` 用的浏览器可执行文件 |
| `CLI_ANYTHING_SESSION_DIR` | 覆盖会话目录（撤销历史 + `current.json` 当前项目指针，默认 `~/.cli-anything/prototype-design/sessions/`） |
