---
name: cli-anything-prototype-design
description: Drive the Axure-like prototype editor from the terminal. Use when an agent must create pages and folders, place or batch-upsert Element Plus widgets, scaffold admin pages, wire click actions (goto/toggle), validate geometry, duplicate pages, or export offline HTML and per-page PNG .zip bundles without opening the GUI. 中文触发：建页面、放控件、批量写入、页面复制、原型校验、导出离线 HTML、导出 PNG 压缩包。Standalone project JSON; never writes the app database.
---

# cli-anything-prototype-design

一句话：读写与编辑器同形的项目 JSON，导出走编辑器自己的 `buildExportHtml`，不重写渲染器。

## 什么时候用

- 从零搭后台原型：多页目录、侧栏 + 顶栏、指标卡、筛选 + 表格 + 分页、表单。
- 批量改已有项目 JSON：`widget batch` 一次写入几百个控件。
- 给按钮/卡片加点击跳转、弹层显隐，让导出的 HTML 真的可点。
- 交付离线 HTML，或每页一张 PNG 的 `.zip`（镜像页面目录树）。
- 在交付前做机器可读校验（越界、表格裁切、文本溢出、重叠）。

不要用它：改编辑器自己的 SQLite（`data/prototype.db` / Mac 应用库）、操作 GUI、或把它当 HTML 渲染器（渲染只有 `src/utils/exportHtml.js` 一份）。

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
{ "name": "管理端", "tree": [ ... ], "pages": [ ... ], "currentPageId": "page_x" }
```

- `page`：`id`（`page_*`）、`name`、`width`、`height`、`widgets`。
- `tree` 节点：`id`（`node_*`）、`type`（`page`/`folder`）、`label`、`children`；page 节点另有 `pageId`。
- `widget`：`id`、`type`、`name`、`x`、`y`、`width`、`height`、`zIndex`、`props`、`style`，可选 `action`。
- 默认页面 **1440×900**，最小 320×240。

**id 规则**

- `page *` 吃 **page id**；`tree *` 吃 **node id**；`widget *` 吃 **widget id**。这些 id 前缀不同但都很长，不可互换，传错会报错并提示。
- widget id 可以是任意稳定字符串（`--id save_btn`、`upsert` 的 id）；自动化脚本必须给稳定 id，重跑才幂等。
- 所有 `widget` / `scaffold stats|table|form` 默认操作**当前页**，加 `--page PAGE_ID` 指定其它页。`scaffold admin` 会新建一页并切过去。

**写盘与历史**

- 一次性命令成功后**自动写回**项目文件；`--dry-run` 只阻止项目写回，不影响 `export`/`serve` 生成文件。
- `project save` 只在 REPL 或需要手动落盘时用。
- 撤销历史按项目路径存在 `~/.cli-anything/prototype-design/sessions/`（可用 `CLI_ANYTHING_SESSION_DIR` 改），最多 60 步；`undo` / `redo` 跨进程可用。
- 每个结果都带 `projectPath`（实际写盘路径）。若项目来自导出的 HTML，另有 `sourcePath`：**HTML 只作为读取来源，写回同目录的 `.json`**（重名自动 `-2`、`-3`），绝不覆盖 HTML。

## 工作循环

1. `project new` / `project open` → 拿 `projectPath`。
2. `tree list` / `page list` 摸清 page id 与 node id（不要手抄相似 id）。
3. `scaffold admin` 搭骨架，再用 `scaffold stats|table|form` 或 `widget batch` 填内容。
4. 加交互：`--action goto:...` / `toggle:...`；需要第二页时 `page duplicate` 或 `page add`。
5. `validate --overlap` → `export html` / `export png`，检查每个结果的 `projectPath`。

## 快速开始

```bash
CLI="python3 -m cli_anything.prototype_design"

# 1) 新建项目（默认带「首页」；--blank 建空项目）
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

# 4) 再加一页，并让按钮跳过去（page add 的返回值里有 page.id）
$CLI --json --project app.json page add 新增服务器
$CLI --json --project app.json widget add button --id open-new --x 256 --y 96 \
  --width 120 --height 36 --set text=新增服务器 --action goto:<新页面 PAGE_ID>

# 5) 校验 + 导出
$CLI --json --project app.json validate --overlap
$CLI --json --project app.json export html app.html --overwrite
$CLI --json --project app.json export png app.zip --overwrite
```

`scaffold admin` 返回 `content`（顶栏下方、侧栏右侧的空白区）；后续区块用它给的坐标，别自己猜。示例里的 `<新页面 PAGE_ID>` 换成 `page add` 返回值里的 `page.id`。

## 命令参考

### project

| 命令 | 说明 |
|---|---|
| `project new -o PATH [--name N] [--blank] [--overwrite]` | 新建 JSON。`--blank` 不建默认「首页」，先得到空项目 |
| `project open PATH` | 打开 JSON，或本工具/编辑器导出的 HTML（写回同目录 `.json`）。返回 `path` / `projectPath`；HTML 来源另有 `sourcePath` / `note` |
| `project save` | 手动写盘（一次性命令成功后本来就会自动保存） |
| `project info` | 返回 `project`（`name/pageCount/currentPageId/currentPageName/pages`）与 `path` |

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

所有子命令都支持 `--page PAGE_ID`（省略 = 当前页）。

| 命令 | 说明 |
|---|---|
| `widget types [--with-defaults]` | 34 种控件；每个带 `box` 盒模型；`--with-defaults` 再加 `defaultProps/defaultSize/defaultStyle` |
| `widget icons [--search T]` | 293 个 Element Plus 图标名，`--search` 不区分大小写 |
| `widget styles` | style 契约：`blocked` / `unitless` / 数字补 px 规则 |
| `widget add TYPE [--x X] [--y Y] [--width W] [--height H] [--id ID] [--centered] [--set k=v] [--style k=v] [--action SPEC]` | 放置控件；默认尺寸来自组件库，位置自动夹进画布 |
| `widget set ID [--name] [--set k=v] [--style k=v] [--action SPEC\|none]` | 浅合并 props/style；`--action none` 清除动作 |
| `widget upsert TYPE ID [--x X] [--y Y] [--width] [--height] [--set] [--style] [--action] [--replace]` | 按稳定 id 幂等；`--replace` 先重置为组件默认再写入 |
| `widget clear ID [--props] [--style] [--action]` | 清空补丁；默认清 props+style |
| `widget order ID (--front\|--back\|--forward\|--backward\|--z N)` | 显式层级；返回 `widget` 与完整 `stack` |
| `widget move ID --x X --y Y` | 移动并夹进画布 |
| `widget resize ID --width W --height H` | 调整尺寸（最小 1）并夹进画布 |
| `widget find [--text T] [--type T]` | 在 `name`/`type`/props JSON 里找，大小写不敏感 |
| `widget list` | 当前页控件摘要（含 `action`） |
| `widget remove ID` | 删除 |
| `widget batch [--file PATH] [--continue-on-error]` | 一次应用多操作，只读写一次（见下） |

**注意 `upsert` 的 x/y 默认是 0**：重跑脚本时忘了传坐标会把控件移到左上角。批量 `upsert` 的 op 同理。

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

校验整个项目（没有 `--page` 参数）。

```bash
$CLI --json --project app.json validate --overlap                    # 基础检查 + 内容重叠
$CLI --json --project app.json validate --overlap --ignore-containers  # 容器控件完全不参与重叠
$CLI --json --project app.json validate --overlap --no-container-aware # 容器包住子控件也算重叠
```

返回 `{ok, issueCount, issues, ignoredOverlaps?}`；`issues[]` 含 `page/pageId/code/widgetId/widgetType/widgetName/message`。

| code | 含义 |
|---|---|
| `out_of_bounds` | 控件超出画布 |
| `table_clipped` | `autoHeight=false` 且高度小于表头 + 行 |
| `table_overflows_page` | 表格撑高后超出画布底部 |
| `empty_text` | text/button/link/tag 的 `text` 为空 |
| `text_overflow` | 文本按盒模型估算会超出控件高度（CJK 1em、拉丁 ≈0.55em，含 8px 内边距） |
| `duplicate_id` | 同页控件 id 重复 |
| `overlapping` | 两个内容控件交叠；card/container/dialog/messagebox 包住子控件**不算** |

`--overlap` 是 O(n²)；500 控件约 12 万对。`text_overflow` 是估算，自定义字体/字距下可能偏保守，按提示放大盒子即可。

### scaffold

| 命令 | 行为/默认 | 返回 |
|---|---|---|
| `scaffold admin [--name 首页] [--nav 项目集,服务器,JDK,Maven] [--active 首项] [--brand 项目名] [--subtitle "BUILD · DEPLOY · MANAGE"] [--sidebar 224] [--topbar 72]` | 新建一页 | `page/pageName/sidebar/topbar/content/activeNav` |
| `scaffold stats --x 256 --y 184 [--width 1136] [--count 4] [--label 重复] [--value 重复]` | 指标卡高 100 | `page/widgets/count/cardWidth` |
| `scaffold table --x 256 --y 416 [--width 1136] [--title 数据列表] [--subtitle ""] --columns "a,b,c" [--row "x|y|z"] [--column-width px] [--row-height 44] [--no-filters] [--no-pagination]` | 筛选区 88px；列宽走 px 模式 | `page/widgets/tableHeight/blockHeight` |
| `scaffold form --x 256 --y 252 [--width 1136] [--title 基本信息] [--columns 3] [--field "标签\|kind\|值\|选项1,选项2"]` | 1–4 列 | `page/widgets/blockHeight/columns` |

`scaffold stats|table|form` 支持 `--page PAGE_ID`（默认当前页）；`scaffold admin` 总是新建一页。

- `stats` 的 `--label`/`--value` 数量必须等于 `--count`（默认 4），否则直接报错；多给的会被截断。
- `form` 的 `kind` 是控件类型（`input/textarea/select/number/date/switch…`）；`select` 需要第 4 段选项。
- `table` 的 `--row` 用 `|` 分列；`--column-width` 给几列就写几个。

### export / serve

| 命令 | 说明 |
|---|---|
| `export html PATH [--overwrite] [--no-outline] [--no-title] [--no-fit] [--presentation]` | 单文件离线 HTML（内嵌 `#prototype-project`，可被编辑器/CLI 再打开）。`--presentation` = 无目录树 + 无页标题 + 不缩放 |
| `export png PATH.zip [--overwrite] [--browser PATH] [--scale 1] [--timeout 60] [--no-outline] [--no-title] [--no-fit] [--presentation]` | 每页截图 + 打包 zip；后四个只影响 zip 根的整站 `index.html` |
| `serve [--port 3848] [--host 127.0.0.1] [--no-outline] [--no-title] [--no-fit] [--presentation]` | 导出到临时目录并起本地 HTTP（前台阻塞，Ctrl+C 结束）；返回 `url/directory`。浏览器拦截 `file://` 时用它 |

- 目标文件已存在时必须 `--overwrite`（`project new` 与 `export *` 同理），否则报错。
- `export html` 返回 `{output, bytes, method:"buildExportHtml", options}`。
- 窄视口默认整体缩放画布；`--no-fit` / `--presentation` 关闭，1440 画布需要 1440+ 的视口才能 1:1。

### 会话

| 命令 | 说明 |
|---|---|
| `undo` / `redo` | 撤销/重做上一条**已保存**的修改；没有历史会报错 |
| `status` | `open/projectPath/sourcePath/modified/canUndo/canRedo` + 项目摘要；没有打开项目时返回 `open:false` |
| `repl` | 交互模式；不带子命令也进入。命令同 CLI（不带模块前缀），`help`、`quit`；**不自动保存** |

## 输出约定

- 永远加 `--json`。成功：`{"ok": true, ...}`。
- `DocumentError`（业务错误）：stderr 输出 `{"ok": false, "error": "..."}`，退出码 **1**。
- Click 用法错误（未知选项、`--mode` 取值非法等）：stderr 是 `Error: ...` 文本，退出码 **2**——**不是** JSON。
- `--style` 有被忽略或未知的键时，结果里带 `warnings: ["style.width 由画布接管…"]`，命令仍成功。
- `widget batch --continue-on-error` 时顶层仍是 `ok: true`，**必须看 `failed`**（`applied`/`failed`/`results[]`；失败项有 `error`）。
- 常见结果字段：`projectPath`（写盘 JSON）、`sourcePath`（来源 HTML，仅 HTML 打开时）；导出另有 `output`。

## 坐标、尺寸与盒模型

- 画布默认 1440×900；`page resize` 最小 320×240。
- `add`/`move`/`resize` 会把控件夹进画布（不会报错）；`--centered` 让 `--x/--y` 成为中心点。
- 常用栅格：侧栏 224、顶栏 72、内容区从 `x=224/256, y=72` 开始，块间距 24–32。
- **文本盒模型**：`.w-text` 有 4px 上下内边距 + 1.5 行高，所以单行需要 `fontSize × 1.5 + 8` px（13px → ≈28px）。多行再乘行数。`widget types` 的 `box` 字段是同一份常量；`validate` 的 `text_overflow` 用它估算。`props.verticalAlign`（`top/middle/bottom`）控制盒内对齐。
- **表格高度**：`autoHeight`（默认开）把容器撑到 `headerHeight(34) + rows × rowHeight + 2`；关掉后高度不足会裁掉末行（`table_clipped`）。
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

| 类型 | props |
|---|---|
| `text` | `text`、`verticalAlign`（`top/middle/bottom`） |
| `button` | `text` |
| `link` | `text`、`href`（`#page-<id>` 在导出里切页） |
| `tag` | `text`、`variant`（`default/success/warning/danger/info`） |
| `icon` | `icon`（Element Plus 名，见 `widget icons`） |
| `image` | `src`（data URL 或 http） |
| `avatar` | `text` |
| `divider` | — |
| `arrow` | `startX startY endX endY strokeWidth` |
| `input` / `textarea` | `value`、`placeholder` |
| `number` | `value`、`min`、`max` |
| `slider` | `value`、`min`、`max` |
| `rate` | `value`（1–5 星） |
| `date` / `time` | `value`、`placeholder` |
| `select` | `placeholder`、`options`（数组） |
| `checkbox` / `switch` | `text`、`checked` |
| `radio` | `text`、`checked`、`name` |
| `card` | `title`、`content`（`''` 表示不渲染；两者都 `''` 时是空白盒子） |
| `table` | `columns`、`rows`、`columnWidths`、`columnWidthMode`（权重/`px`）、`columnAligns`、`headerHeight`、`rowHeight`、`autoHeight`、`cellAlign`、`headerAlign` |
| `tabs` | `tabs`（数组）、`active`、`content` |
| `alert` | `text`、`description`、`variant`、`icon` |
| `message` | `text`、`variant`、`icon` |
| `progress` | `percentage` |
| `pagination` | `total`、`pageSize`、`currentPage` |
| `breadcrumb` | `items`（数组） |
| `steps` | `items`（数组）、`active` |
| `container` | — |
| `html` | `html`（手写静态 HTML/CSS 片段，见下） |
| `dialog` / `messagebox` | `title`、`content`、`cancelText`、`confirmText` |
| `loading` | `text` |

表格单元格可以是字符串，也可以是 `{text,color,background,bold,align,link}` 对象；`columnAligns` 按列覆盖 `cellAlign`。GUI 里改对象单元格文字只改 `text`，颜色/链接保留。

- `props`/`style` 是**浅合并**：数组（`rows`、`options`、`columns`、`items`）整体替换，不是逐项合并。
- `columnWidths` 默认按**权重**归一化；`columnWidthMode: "px"` 时保留像素，余量补最后一列。
- 组件的标题/文案只在**缺省**时用占位值：`--set title=''` 或 `content=''` 明确表示不渲染，`alert`/`tag` 同规则。

### HTML 容器（兜底控件）

现有控件摆不出来的结构，用 `html` 控件手写 HTML：画布、预览、导出 HTML 三处渲染同一份内容（导出走 `buildExportHtml`，不是另写一套）。

```bash
$CLI --json --project app.json widget add html --id timeline --x 256 --y 184 \
  --width 480 --height 220 \
  --set 'html=<div class="tl"><div class="tl-item"><b>10:00</b> 构建开始</div><div class="tl-item"><b>10:04</b> 部署完成</div></div><style>.tl{display:grid;gap:8px;padding:12px}.tl-item{padding:8px 10px;border-left:3px solid #409eff;background:#f5f9ff}</style>'
```

- 值里的 HTML 直接写成 `--set html='…'`；只有能解析成 JSON 的值才会按 JSON 处理，HTML 片段按字符串存。
- **生效**：普通结构标签、内联 `style`、`<style>`、`<img>`（含 data URL）、`<svg>`、`<table>`。
- **被剥离**：`<script>`、`<noscript>`、`<iframe>`/`<object>`/`<embed>`/`<base>`/`<link>`/`<meta>`、所有 `on*` 事件属性、`javascript:` / `vbscript:` / `data:text/html` 开头的 `href`/`src`。原文仍保存在 `props.html` 里，只是渲染与导出时被净化。
- **样式作用域**：编辑器画布用 Shadow DOM 隔离，写错选择器不会污染界面；导出 HTML 按原样内联注入，`<style>` 作用于整页。自定义类名请加前缀（如 `.tl-`），不要写 `body{}`、`.el-button{}`、`.w-card{}`。
- **尺寸与溢出**：和其它控件一样由 `x/y/width/height` 决定，默认 `overflow:hidden` 裁剪；需要内部滚动写 `--style overflow=auto`。
- 不支持 Vue 模板/插值，也不执行脚本；需要点击交互仍用 `--action goto/toggle/back/url` 绑在容器上。

## 交互动作

控件可带一个动作；导出会写 `data-action` 并用事件委托实现。

| `--action` | 导出后的行为 |
|---|---|
| `goto:PAGE_ID` | 切到该页（同步更新 hash） |
| `toggle:WIDGET_ID` | 显隐目标控件（常配「遮罩 + 弹窗」） |
| `back` | `history.back()` |
| `url:https://…` | 新标签打开 |
| `none` | 仅 `widget set`：删除动作 |

- 动作存在 widget 顶层的 `action`（导出也兼容 `props.action`）；`widget set --action none` 清除，`upsert` 不传则保留旧动作。
- 目标写入时校验：页面/控件不存在直接报错。`toggle` 的目标必须与触发控件在**同一页**可见。
- 也接受 JSON：`--action '{"type":"goto","targetId":"page_x"}'`；批量 op 的 `action` 只接受字符串（`goto:...`）。
- 导出脚本监听 `hashchange`，所以 `link` 控件的 `href="#page-<id>"` 也会切页。
- **单页产物注意**：zip 根目录的整站 `index.html` 才有多页；每个页面目录里的 `index.html` 只有该页，`goto` 到别的页会被忽略（不会把页面清空）。

## 批量写入

```bash
$CLI --json --project app.json widget batch --file ops.json        # 或从 stdin 读
$CLI --json --project app.json widget batch --page PAGE_ID --continue-on-error < ops.json
```

op 按顺序执行，**整批只读写项目一次**。支持：

| op | 必需字段 | 可选字段 |
|---|---|---|
| `add` | `type` | `id`、`x`、`y`、`width`、`height`、`centered`、`props`、`style`、`action` |
| `upsert` | `type`、`id` | `x`、`y`（默认 **0**）、`width`、`height`、`props`、`style`、`action`、`replace` |
| `set` | `id` | `name`、`props`、`style`、`action` |
| `move` | `id`、`x`、`y` | — |
| `resize` | `id`、`width`、`height` | — |
| `remove` | `id` | — |
| `clear` | `id` | `props`（默认 true）、`style`（默认 true）、`action`（默认 false） |
| `order` | `id` | `mode`（`front/back/forward/backward`）、`z`、`front: true` |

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

- 默认第一处失败就中断，**整批不写盘**（前面的 op 只在内存里）。
- `--continue-on-error` 跳过失败项继续，成功的 op 会落盘；结果里 `failed>0`，逐项看 `results[].error`。
- `upsert` 的 `replace: true` 先清回组件默认再写，用于重建时丢掉旧 props/style。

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
- 每页起一个浏览器进程，页多时偏慢；`--timeout` 是单页超时。
- 找不到浏览器直接报错，不会产出缺图 zip。
- 目录/文件名里的 `\ / : * ? " < > |` 会替换成 `_`；按 tree 顺序导出，未挂到 tree 的页面跟在根目录后面。
- 编辑器「导出 → 导出 PNG 压缩包」产出同样的结构（应用内用前端截图，不需要本机 Chrome）。

## 常用配方

**多页导航**：建页拿 id → 按钮加 `goto`；弹窗用「遮罩 card + dialog」并给按钮 `toggle:<dialog id>`。

**复用整页**：`page duplicate PAGE_ID --name 新增服务器 --no-switch`，再改差异控件；比逐控件重建快，也是没有母版时的替代方案。

**重建一页**：`page clear PAGE_ID`，然后用一个 `widget batch` 重新 upsert（稳定 id + `replace` 清旧值）。

**深色侧栏**：`card` 铺满左侧（`x=0,y=0,width=224,height=<页面高>`），`style: background=#111827 border=0 borderRadius=0 padding=0`，导航文字用白色 `text`。

**摆不出来的结构**：`html` 容器兜底——时间轴、甘特条、带角标的徽标、复杂图文都写在 `--set html='…'` 里，配 `<style>` 自定义类名；比拿几十个 `text`/`card` 拼更快，也不受组件默认外观限制。

**让 1440 画布 1:1 交付**：`export html app.html --presentation`，或 `export png`（PNG 本身 1:1）。

## 常见坑

- `scaffold stats` 不传 `--count` 时默认 4，只给 2 组 label/value 会报“都需要 4 项”。
- `widget upsert` / 批量 `upsert` 不传 `x`/`y` 会把控件移到 `0,0`；`upsert` 也不会改变已有控件的 `type`（换类型要 remove 后 add）。
- `--project`、`--json`、`--dry-run` 可以放在子命令后；`--strict-project` 只能在前面。放错会得到位置提示（不是 `--parent`）。
- `--strict-project` 要求显式 `--project`；`project`/`repl`/`status` 例外。
- `page *` 吃 page id，`tree *` 吃 node id；`page add --parent` 要 folder 的 node id。
- 不给 `--project` 会操作上一次会话打开的项目——多项目时始终显式传。
- `page resize` 缩小画布不会自动移动控件，先看返回的 `outOfBounds`。
- 导出文件已存在必须 `--overwrite`；`export png` 需要至少一页。
- 打开导出的 HTML 后，修改写回同目录 `.json`（不是 HTML 本身）；`sourcePath` 是来源。
- `widget batch` 顶层 `ok:true` 不代表全部成功，检查 `failed`。
- 表格高度不够会静默裁行；保持 `autoHeight` 或自己算 `34 + rows×rowHeight + 2`。
- 文本盒子太矮会压到下方控件；按 `fontSize×1.5+8` 留高，`validate` 会报 `text_overflow`。
- 需要图标名时用 `widget icons --search`，不要 grep 源码。
- `html` 容器里的 `<script>` / `onclick` 不会执行（渲染前已剥离），要交互就用 `--action`。
- `html` 容器默认裁剪溢出内容；内容比控件高时调 `--height` 或 `--style overflow=auto`，`validate` 不会替你估算自绘内容的高度。

## 交付前自检

```bash
$CLI --json --project app.json validate --overlap   # 0 issue
$CLI --json --project app.json export html app.html --overwrite
$CLI --json --project app.json export png app.zip --overwrite
```

检查每个结果的 `projectPath` 是否是预期文件；`export png` 再确认 `pages` 数量与路径、manifest 里的尺寸。原型要可点，就在浏览器打开整站 `index.html` 实际点一遍。

## 环境变量

| 变量 | 用途 |
|---|---|
| `PROTOTYPE_DESIGN_ROOT` | 指定原型工具仓库根（含 `src/utils/exportHtml.js`） |
| `PROTOTYPE_DESIGN_CHROME` | 指定 `export png` 用的浏览器可执行文件 |
| `CLI_ANYTHING_SESSION_DIR` | 覆盖撤销历史目录（默认 `~/.cli-anything/prototype-design/sessions/`） |
