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
python3 -m cli_anything.prototype_design --json project new -o login.json --name 登录稿
python3 -m cli_anything.prototype_design --json --project login.json scaffold admin --name 列表 --nav 首页,设置
python3 -m cli_anything.prototype_design --json --project login.json scaffold table --x 256 --y 184 \
  --columns "名称,状态" --row "订单服务|正常" --column-width 200 --column-width 120
python3 -m cli_anything.prototype_design --json --project login.json validate
python3 -m cli_anything.prototype_design --json --project login.json export html login.html
python3 -m cli_anything.prototype_design --json --project login.json export png login.zip --overwrite
```

新增能力：`scaffold`（admin/stats/table/form 区块）、`layout`（align/distribute/grid）、`validate`（越界/表格裁切/空文案/文本盒模型溢出/容器感知重叠）、`widget find`/`upsert --replace`/`clear`/`order`/`icons`/`styles`、`widget types --with-defaults`（含盒模型）、`page duplicate`/`resize`/`delete`/`clear`、`tree list`、控件交互动作（`--action goto/toggle/back/url`）、`export html --presentation`、`export png`（镜像页面目录树的 zip，每页一张 1:1 PNG）。`--style` 现在是任意 CSS 透传（只由画布接管 `position/left/top/right/bottom/width/height/zIndex`），导出器也修正了组件默认样式覆盖 `--style` 的问题，表格不再裁掉末行，列宽支持 px 模式。

需要本机 Node。详见 `agent-harness/cli_anything/prototype_design/README.md` 与 `skills/cli-anything-prototype-design/SKILL.md`。

## 验证

```bash
npm test
npm run build
npm run tauri:build
```

升级 `@element-plus/icons-vue` 后，运行 `npm run generate:icons` 更新用于图标选择和离线导出的 SVG 资源。

发版
git push origin main && git push origin v1.0.1
