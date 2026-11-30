# cli-anything-prototype-design

给 Axure-like 原型编辑器准备的 agent CLI。读写独立项目 JSON，导出走编辑器自己的 `buildExportHtml`。

## 依赖

- Python 3.10+
- Node.js（读取 `COMPONENT_LIBRARY` 和导出 HTML）
- 本仓库源码（或设置 `PROTOTYPE_DESIGN_ROOT` 指向仓库根）

```bash
cd agent-harness
pip install -e .
cli-anything-prototype-design --help
```

## 用法

```bash
cli-anything-prototype-design --json project new -o login.json --name 登录稿
cli-anything-prototype-design --json --project login.json page add 列表
cli-anything-prototype-design --json --project login.json widget add button --x 24 --y 40 --set text=保存
cli-anything-prototype-design --json --project login.json export html login.html
```

无子命令进入 REPL。一次性修改会自动保存；`--dry-run` 不写盘。已存在的文件默认拒绝覆盖，加 `--overwrite`。

撤销历史在 `~/.cli-anything/prototype-design/sessions/`，不写进项目 JSON。

## 测试

```bash
cd agent-harness
python3 -m pytest cli_anything/prototype_design/tests/ -v --tb=no
CLI_ANYTHING_FORCE_INSTALLED=1 python3 -m pytest cli_anything/prototype_design/tests/ -v -s
```
