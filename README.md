# 在线原型设计（Axure-like）

基于 **Vite 3 + Vue 3 + Element Plus** 的原型设计工具，可在浏览器中开发，也可用 Tauri 打包成 Mac 应用。

![alt text](12982d08-db22-4058-921f-606a0ec1b694.png)

## 功能

- **左上**：页面 / 文件夹目录树（增删改查、重命名、切换页面）
- **左下**：可拖拽的 Element Plus 风格组件库
- **画布**：点阵背景，支持真实组件拖动影像、居中拖入、框选/多选、整组移动、缩放、边缘和中心对齐提示、双击就地编辑
- **表格**：直接编辑表头和单元格，每行右侧增删按钮；拖动列边线调整相邻列宽，拖动最右线调整表格总宽
- **组件**：包含分页、日期/时间选择、Alert、Dialog、Loading、Message 和 MessageBox 等 Element Plus 风格控件；另有「HTML 容器」兜底控件，手写 HTML/CSS 即可渲染自定义结构
- **箭头**：拖入后选中，拖动蓝色首尾圆点调整指向和长度，拖动橙色点或使用右侧滑块调整粗细，可修改颜色
- **图标**：组件库提供一个图标入口，拖入后在右侧搜索、更换 293 个 Element Plus 图标，可调整尺寸和颜色；箭头、图标均支持撤销、保存和离线 HTML 导出
- **图片**：拖入本地图片或粘贴剪贴板图片，自动保存为图片控件和 base64 数据
- **目录与面板**：页面/文件夹拖拽排序和移动，页面目录、组件库、属性面板均可折叠
- **预览**：无需保存或导出，即可在新标签页查看所有页面；跟随当前编辑器的画布修改自动更新，刷新浏览器也会读取最新本地草稿
- **保存**：每次操作结束后 500ms 自动保存到 Express + SQLite（sql.js / WASM）；本地草稿可恢复，失败后保留内容供重试，仍可手动保存
- **打开**：已保存项目，或从磁盘打开 JSON / 本工具导出的 HTML（打开后作为新项目自动入库）
- **导出**：项目 JSON（与 CLI 文档同形）、单文件 HTML（内嵌项目数据，可再打开），或每页 PNG 的 `.zip` 压缩包（包内镜像页面目录树，每页一个目录含单页 HTML 与同名 PNG）；多页 HTML 左侧为可折叠目录菜单树，预览页同样支持收起菜单，可离线打开

## 启动

```bash
npm install
npm run dev
```

- 前端：http://127.0.0.1:5173  
- 后端 API：http://127.0.0.1:3789  
- SQLite 文件：`data/prototype.db`

也可分别启动：

```bash
npm run server   # 仅 API
npm run client   # 仅 Vite
```

GitHub Actions 会在推送到 `main` 时打 **Mac Apple Silicon `.dmg`** 和 **Windows x64 NSIS `.exe`**，在对应跑次的 Artifacts 里下载；推送 `v1.0.0` 这类标签时会发 GitHub Release 并挂上这两个包。本机不打 Windows，也不做 Apple 公证。

macOS 本机可打包为独立应用（需 Rust、Xcode Command Line Tools 和项目依赖，**不需要**本机常驻 Node 服务）：

```bash
npm run tauri:dev      # 开发：原生窗口加载 Vite
npm run tauri:build    # 产出 .app / .dmg
bash scripts/install-macos-app.sh   # 构建并安装到 /Applications/Axure RP Like.app
```

双击应用打开原生编辑器窗口。项目保存在 `~/Library/Application Support/com.prototype.axure-rp-like/`。
预览在应用内新窗口打开；打开 JSON/HTML、导出 JSON/HTML/PNG 压缩包会弹出系统对话框。
浏览器开发仍用 `npm run dev`，数据在仓库 `data/prototype.db`，与 Mac 应用数据互不混用。

## 使用提示

1. 从左下组件库拖拽组件到画布
2. 选中组件后可在右侧改属性与样式
3. 右侧输入表头时使用逗号增删列，失焦后应用；画布内可直接输入表头与数据。拖动表格右上角「⠿」移动整个表格；标签页、下拉选项和步骤项目使用回车分行
4. 双击组件或选中后按 `Enter`，在画布上直接编辑；`Esc` 取消编辑或取消选择。表格无需双击
5. `Delete/Backspace` 删除，方向键移动 1px，`Shift + 方向键` 移动 10px
6. 在空白画布按住鼠标拖出选框，或 `Shift/Ctrl/Cmd + 单击` 多选；`Ctrl/Cmd + A` 全选当前页。`Ctrl/Cmd + C/X/V` 复制/剪切/粘贴所选控件或粘贴外部图片；粘贴组的中心位于最近的画布鼠标位置（边缘自动限制）；`Ctrl/Cmd + D` 快速复制，`Ctrl/Cmd + S` 保存
7. `Ctrl/Cmd + Z` 撤销，`Ctrl/Cmd + Shift + Z` 或 `Ctrl + Y` 重做；拖动/缩放/目录拖拽各作为一步，最多保留 60 步；打开或新建项目会清空历史
8. `Ctrl/Cmd + B/I/U` 切换选中控件的加粗、倾斜、下划线；输入框内保留浏览器原生文字编辑快捷键
9. 顶部显示自动保存状态，失败时可点「保存」重试；「预览」在浏览器中打开新标签页，在 Mac 应用中打开新窗口；「打开」可选已保存项目或 JSON/HTML 文件；「导出」可选 JSON、HTML 或 PNG 压缩包（应用内为保存对话框）

## Agent CLI

不打开编辑器也能建页、放控件、搭骨架、校验并导出 HTML。项目是独立 JSON，不写入两套 SQLite。

```bash
cd agent-harness
pip install -e .
CLI="python3 -m cli_anything.prototype_design"

$CLI --json project new -o app.json --name 管理端
# project new/open 会记住当前项目：后面的命令可以不传 --project
$CLI --json project theme --set primary=#2563eb --set radius=10 --set buttonRadius=8 --set controlHeight=36

# 组件级默认样式：按钮圆角/字重不用每个控件再写一遍
$CLI --json project styles --for button --style borderRadius=8 --style fontWeight=500

# 项目级 CSS：表头字重、focus 环等压不住的默认样式，一次写进导出
$CLI --json project css --set '.export-table th{font-weight:600}'

# 母版页：导航一次带图标 + 跳转（值可以是页面名称），返回值 navItems 不用手抄 id
$CLI --json scaffold admin --name 项目集 --nav 项目集,服务器,JDK \
  --nav-goto "项目集=page_a,服务器=page_b" --nav-icon --breadcrumb 项目集 --user 王冰冰

# 现代数据表：只留行分隔线，rowActions 仍然可点（不用退回 html 控件）
$CLI --json scaffold table --x 256 --y 416 --title 项目列表 --variant plain \
  --columns "项目名称,类型,服务器" \
  --row-json '[["fast-web","Vite","生产 A"]]' \
  --row-actions "编辑=goto:项目集,构建,删除" \
  --column-width 220 --column-width 120 --column-width 160

# 一条 batch 写多页：每条 op 自带 page（id 或名称）
$CLI --json widget batch --file ops.json --quiet

# 弹层：遮罩 + 面板 + 文案 + 按钮默认隐藏，返回多目标 toggle 给触发按钮
$CLI --json scaffold modal --title "删除项目" --text "删除后不可恢复。"

$CLI --json validate --overlap --render      # 无头浏览器实测溢出（表格会指到行列）
$CLI --json render --page 项目集 -o shot.png --scale 2   # 单页快照，约 1 秒
$CLI --json render --pages 项目集,服务器 -o shots/ --scale 2  # 多页一次出图
$CLI --json export html app.html --landing page_a --overwrite
$CLI --json export png app.zip --overwrite
$CLI --json export png preview.zip --only page_a --overwrite  # 迭代只重截一页
$CLI --json project diff old.json app.json  # 两版原型的控件级差异
```

能力面：`scaffold admin/stats/table/form/state/field/modal`（弹层一键生成，默认隐藏 + 多目标 toggle）（母版导航、图标、面包屑、指标副文本、跨列表单、表格行操作与 `--variant`、空/加载/错误状态）、`layout`、`project theme`（design tokens + 组件级 `buttonRadius/controlRadius/buttonHeight/controlHeight` → `:root{--fb-*}`）、`project styles`（`defaultStyles` 按类型预置样式）、`project css`（项目级 CSS，导出/预览/PNG 生效）、`project sync-chrome --prefix/--id`（自定义侧栏也能母版同步）、`project outline` / `project diff`、`validate`（severity 分级 + 单元格折行 + 悬空 action + `--render` 浏览器探针（`--page`/`--concurrency`/每页 `--timeout`）+ `--allow-layer/--ignore-widget/--fail-on`）、`widget batch --prune --quiet`（每条 op 可带 `page`/`name`/`hidden`/`growPage`/`below`/`rightOf`，results 始终带 `id`）、`widget list --brief`、`widget add text|html --auto-height [--grow-page]`、`page replace`、`export html --landing`、`export png --only`、`render`（单页或多页 PNG）、`serve --detach`。表格列宽与表头按内容盒计算（有边框也不再误报溢出）；`rowActions` 列宽按文案估算；单元格支持 `tag/icon/ellipsis`；`button` 支持纯图标；`toggle` 支持多目标；`--hidden` 让弹层初始隐藏；`goto:` 接受页面名称。表格 `cell.link` 与 `rowActions` 导出后可点；`table.variant` 可主题化；`button/input/select/tag` 支持 `props.icon`；`html` 控件支持 `props.scope` 样式隔离；`goto:` 接受页面名称。

需要本机 Node。详见 `agent-harness/SPEC.md`、端到端示例 `agent-harness/examples/build-admin.py` 与 `skills/cli-anything-prototype-design/SKILL.md`。

## 验证

```bash
npm test
npm run build
npm run tauri:build
```

升级 `@element-plus/icons-vue` 后，运行 `npm run generate:icons` 更新用于图标选择和离线导出的 SVG 资源。

发版
git push origin main && git push origin v1.0.1
