# cli-anything-prototype-design

给 Axure-like 原型编辑器准备的 agent CLI。读写独立项目 JSON，导出走编辑器自己的 `buildExportHtml`。

## 依赖

- Python 3.10+
- Node.js（读取 `COMPONENT_LIBRARY` 和导出 HTML）
- 本仓库源码（或设置 `PROTOTYPE_DESIGN_ROOT` 指向仓库根）

```bash
cd agent-harness
pip install -e .
```

`pip install -e .` 可能把脚本装到不在 `PATH` 的目录（例如 `~/Library/Python/3.14/bin`）。模块入口始终可用：

```bash
python3 -m cli_anything.prototype_design --help
```

## 用法

### 推荐流程：脚手架 → 区块 → 校验 → 导出

```bash
CLI="python3 -m cli_anything.prototype_design"

$CLI --json project new -o app.json --name 管理端
# project new/open 会记住当前项目，后面的命令可以省掉 --project

# 深色侧栏 + 顶栏 + 内容区，返回 content 区域坐标
$CLI --json scaffold admin \
  --name 项目集 --nav 项目集,服务器,JDK,Maven --active 项目集

# 统计卡、列表页、表单页区块，放到 content 区域内
$CLI --json scaffold stats --x 256 --y 184 \
  --label 全部项目 --value 4 --label 运行中 --value 2

# 现代数据表：只留行分隔线（不用退回 html 控件写表格）
$CLI --json scaffold table --x 256 --y 416 --title 项目列表 --variant plain \
  --columns "项目名称,类型,服务器,操作" \
  --row "fast-web|Vite|生产 A|" --row "api|Spring Boot|生产 A|" \
  --column-width 190 --column-width 110 --column-width 150 --column-width 120

$CLI --json scaffold form --x 256 --y 252 --title 基本信息 \
  --field "项目名称|input|fast-web" --field "类型|select||Vite,Spring Boot"

# 导出前检查越界、表格裁切、空文案；--render 再用无头浏览器实测溢出
$CLI --json validate --overlap --render

$CLI --json export html app.html --overwrite
```

### 基础命令

```bash
$CLI --json project new -o login.json --name 登录稿
$CLI --json page add 列表
$CLI --json widget add button --x 24 --y 40 --width 120 --height 40 --set text=保存 --set icon=Check
$CLI --json widget types --with-defaults
$CLI --json widget find --text 保存
$CLI --json widget upsert button save_btn --x 24 --y 40 --width 120 --height 40 --set text=保存
$CLI --json layout align --mode left --reference page
$CLI --json layout distribute --axis vertical --gap 16
$CLI --json widget order save_btn --front
# goto 可以写页面 id，也可以写页面名称（写入时解析成 id）
$CLI --json widget add button --id go --x 24 --y 100 --set text=下一步 --action goto:列表
$CLI --json project outline              # 页面树 + 控件清单
$CLI --json project diff old.json login.json  # 两版原型的控件级差异
$CLI --json render --page 列表 -o list.png --scale 2   # 单页快照（约 1 秒）
$CLI --json export html login.html
$CLI --json export png login.zip --overwrite
```

### 批量写入与预览

```bash
# 一次提交多个控件：4 个 op 只读写项目一次
$CLI --json widget batch --file ops.json

# 每条 op 可以自带 page（id 或名称）：6 页也能一个进程写完
# {"op":"upsert","type":"text","id":"home_title","page":"首页","x":24,"y":24,"props":{"text":"首页"}}

# 复制一组控件、按顺序紧密堆叠
$CLI --json layout duplicate --id nav_bg --count 2 --dy 40
$CLI --json layout stack --axis vertical --gap 8

# 本地 HTTP 预览（自己起服务，绕过浏览器对 file:// 的限制）
$CLI --json serve --port 3848

# 要求显式指定项目，避免静默写入上次打开的文件
$CLI --json --strict-project --project app.json validate
```

`ops.json` 里每个 op 支持 `add/upsert/set/move/resize/remove/clear/order`；`upsert` 加 `"replace": true` 会丢弃本次未提到的旧 props/style。例如：

```json
{"ops":[
  {"op":"upsert","type":"card","id":"nav_bg","x":0,"y":0,"width":224,"height":900,
   "props":{"title":"","content":""},"style":{"background":"#111827","border":"0","padding":0}},
  {"op":"upsert","type":"table","id":"tbl","x":256,"y":200,"width":800,"height":200,
   "props":{"columns":["名称","状态"],"columnAligns":["left","center"],
            "rows":[["fast-web",{"text":"正常","color":"#059669","background":"#ecfdf5"}]]}}
]}
```

表格单元格可以是字符串，也可以是 `{text,color,background,bold,align,link}` 对象——状态列上色、操作列做成链接文字，不必再叠 `link` 控件。

### PNG 压缩包

`export png` 用本机无头 Chrome/Chromium/Edge 逐页截图，zip 内镜像页面目录树：

```text
app.zip
├── index.html              # 整站多页 HTML（可点跳转）
├── manifest.json
├── 项目集/项目列表/
│   ├── index.html          # 单页独立 HTML
│   └── 项目列表.png         # 与画布 1:1
```

找不到浏览器时会直接报错；用 `--browser` 或 `PROTOTYPE_DESIGN_CHROME` 指定，`--scale 2` 出 @2x 图。

### 组件级样式：theme 令牌 + defaultStyles

```bash
# 共享值（颜色/圆角/控件默认高度）走 theme
$CLI --json project theme --set primary=#2563eb --set radius=10 \
  --set buttonRadius=8 --set controlRadius=8 --set controlHeight=36 --set buttonHeight=40

# 每个按钮都一样的那几条样式走 defaultStyles，不用逐控件 --style
$CLI --json project styles --for button --style borderRadius=8 --style fontWeight=500 --style padding="0 16px"
$CLI --json project styles --show
$CLI --json project styles --for button --clear
```

合并顺序：组件默认 → `defaultStyles[type]` → 单次 `--style`。两个字段都写在项目 JSON 里，编辑器保存时原样保留。

### 表格外观与图标

```bash
# variant=bordered（默认）/plain（只留行分隔线）/zebra（斑马纹）
$CLI --json widget set tbl --set variant=plain --set cellPadding=10 --set borderColor=#e5e7eb

# 图标直接进控件，不用再叠 icon 控件
$CLI --json widget set search --set icon=Search --set suffixIcon=Close
$CLI --json widget set save_btn --set icon=Check --set iconPosition=right
```

叠放的装饰性 `icon`（≤ 48×48 且完全落在另一个控件包围盒内）不再被 `validate --overlap` 当成重叠；其它刻意叠放用 `--set ignoreOverlap=true`。

### HTML 容器

```bash
# 内容比控件高：--auto-height 用无头浏览器实测内容高度并写回 height
$CLI --json widget add html --id timeline --x 256 --y 184 --width 480 --height 40 --auto-height \
  --set 'html=<div class="tl">…</div>'

# 多个 html 控件各写 <style>：--set scope=true 自动加作用域前缀，导出也不互相污染
$CLI --json widget upsert html side --x 0 --y 0 --width 220 --height 900 \
  --set scope=true --set 'html=<div class="side">导航</div><style>.side{padding:16px}</style>'
```

### 交互动作

`--action goto:PAGE_ID` / `toggle:WIDGET_ID` / `back` / `url:https://…` 写入控件；导出 HTML 注入 `data-action` 与事件委托，画布内 `href="#page-xxx"` 也会切页。目标不存在会在写入时直接报错。

完整命令与 34 种控件属性见 `cli_anything/prototype_design/skills/SKILL.md`。

### 行为说明

- 无子命令进入 REPL；一次性修改会自动保存。
- `project new` / `project open` 会把项目路径写进 `~/.cli-anything/prototype-design/sessions/current.json`，后续命令不带 `--project` 也接着用同一个文件；`--strict-project` 可强制显式指定。
- `--dry-run` 可写在全局位置，也可写在子命令后（`widget add ... --dry-run`），都不写项目文件（`export`/`serve` 仍会生成产物）；`--project`/`--json` 同样支持子命令后位置。
- 打开导出的 HTML 后，修改写回同目录的新 `.json`（重名 `-2`），`sourcePath` 报告来源；HTML 本身不会被覆盖。
- 已存在的文件默认拒绝覆盖，加 `--overwrite`。
- `--style` 是任意 CSS 透传，只有 `position/left/top/right/bottom/width/height/zIndex` 由画布接管；未知键与黑名单键会出现在结果的 `warnings` 里。
- `--style` 永远覆盖组件默认外观；`card`/`tag` 的 `''` 表示不渲染占位文案。
- 文本盒模型是 4px 上下内边距 + 1.5 行高（13px 行约需 28px 盒高），`widget types --with-defaults` 的 `box` 与 `validate` 的 `text_overflow` 用同一组常量；控件自己写了 `--style padding` / `--style lineHeight` 时估算按真实盒模型算。
- `tree delete` 删最后一页会直接报错（不再重建「首页」），需要空项目时加 `--allow-empty` 或 `project new --blank`。
- `validate --overlap` 把 card/container/dialog/messagebox 包住子控件视为正常层级。
- 表格 `autoHeight`（默认开启）会按行数撑高，不再裁掉末行；`columnWidthMode=px` 让列宽按像素生效；`variant` 控制描边方式。
- `widget batch` 的失败消息是 `ops[i]（op id）失败：…`，参数类型错也不会漏 Python 栈。
- `page *` 命令吃 page id，`tree *` 命令吃 node id，传错会给出明确报错；`--page` / `--action goto:` 也接受页面名称。

会话（撤销历史 + `current.json` 当前项目指针）在 `~/.cli-anything/prototype-design/sessions/`，不写进项目 JSON。

## 测试

```bash
cd agent-harness
python3 -m pytest cli_anything/prototype_design/tests/ -v --tb=no
CLI_ANYTHING_FORCE_INSTALLED=1 python3 -m pytest cli_anything/prototype_design/tests/ -v -s
```
