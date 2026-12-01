#!/usr/bin/env python3
"""端到端示例：用 CLI 从 0 搭一个 6 页后台原型。

运行方式（先 `cd agent-harness && pip install -e .`）：

    python3 examples/build-admin.py [输出目录]

脚本演示本轮新增能力的典型用法，可直接当模板改：

1. `project theme` 一次定设计令牌，所有页共用；
2. `scaffold admin --nav-goto/--nav-icon/--breadcrumb/--user` 建母版页，
   返回 `navItems` 后不用再手抄导航 id；
3. `scaffold table --row-json/--row-actions` 出真实行操作，`scaffold form` 出表单态；
4. `scaffold state` 出空/加载/错误状态；
5. `project sync-chrome --from` 把侧栏/顶栏同步到其余页；
6. `validate --overlap --render` 做机器可读校验；
7. `export png --only` 迭代时只重截改动页。
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

CLI = [sys.executable, "-m", "cli_anything.prototype_design"]


def run(*args: str, project: Path | None = None) -> dict:
    command = [*CLI, "--json"]
    if project:
        command += ["--project", str(project)]
    command += list(args)
    completed = subprocess.run(command, capture_output=True, text=True)
    if completed.returncode != 0:
        raise SystemExit(f"{' '.join(command)}\n{completed.stderr or completed.stdout}")
    return json.loads(completed.stdout)


def main() -> None:
    out = Path(sys.argv[1]).expanduser().resolve() if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="prototype-demo-"))
    out.mkdir(parents=True, exist_ok=True)
    project = out / "build-platform.json"

    run("project", "new", "-o", str(project), "--name", "构建平台", "--blank")
    run(
        "project", "theme",
        "--set", "primary=#2563eb", "--set", "radius=10", "--set", "font=13",
        "--set", "bg=#f5f7fb", "--set", "surface=#ffffff",
        "--set", "text=#111827", "--set", "muted=#6b7280", "--set", "border=#e5e7eb",
        project=project,
    )

    nav = "项目集,项目详情,服务器,JDK,Maven"
    content_names = ["项目详情", "服务器", "服务器管理", "JDK", "Maven"]
    # 子页面对应侧栏里的哪个导航项（服务器管理属于「服务器」）。
    active_for = {"项目详情": "项目详情", "服务器": "服务器", "服务器管理": "服务器", "JDK": "JDK", "Maven": "Maven"}
    pages: dict[str, str] = {}
    for name in content_names:
        result = run(
            "scaffold", "admin", "--name", name, "--nav", nav, "--active", active_for[name],
            "--nav-icon", "FolderOpened", "--breadcrumb", name,
            "--user", "王冰冰", "--version", "v1.4.0",
            project=project,
        )
        pages[name] = result["page"]

    # 母版页建完之前拿不到自己的 id，先把内容页的 goto 一次绑好。
    nav_goto = ",".join(f"{name}={pages[name]}" for name in content_names)
    master = run(
        "scaffold", "admin",
        "--name", "项目集",
        "--nav", nav,
        "--active", "项目集",
        "--nav-goto", nav_goto,
        "--nav-icon", "FolderOpened",
        "--breadcrumb", "项目集",
        "--user", "王冰冰",
        "--version", "v1.4.0",
        project=project,
    )
    master_page = master["page"]
    content = master["content"]

    # navItems 直接给出导航文字控件 id，不用再手抄随机 id。
    home = next(item for item in master["navItems"] if item["label"] == "项目集")
    run(
        "widget", "set", home["textWidgetId"],
        "--action", f"goto:{master_page}", "--page", master_page,
        project=project,
    )

    # 其余页同步母版的侧栏/顶栏；导航 goto 保持原目标（首页仍指向母版）。
    run("project", "sync-chrome", "--from", master_page, "--to", "all", project=project)

    run(
        "scaffold", "stats",
        "--x", str(content["x"] + 32), "--y", str(content["y"] + 32),
        "--width", str(content["width"] - 64),
        "--count", "3",
        "--label", "全部项目", "--value", "6",
        "--label", "运行中", "--value", "4",
        "--label", "今日构建", "--value", "12",
        "--note", "较昨日 +2", "--note", "2 个异常", "--note", "",
        "--page", master_page,
        project=project,
    )

    run(
        "scaffold", "table",
        "--x", str(content["x"] + 32), "--y", str(content["y"] + 160),
        "--width", str(content["width"] - 64),
        "--title", "项目列表", "--subtitle", "按最近部署排序",
        "--columns", "项目名称,类型,服务器,状态",
        "--row-json", json.dumps(
            [
                ["fast-web", "Vite", "生产 A", {"text": "运行中", "color": "#059669", "background": "#ecfdf5"}],
                ["api", "Spring Boot", "生产 A", {"text": "构建中", "color": "#2563eb", "background": "#eff6ff"}],
            ],
            ensure_ascii=False,
        ),
        "--row-actions", "编辑=goto:" + master_page + ",构建,删除",
        "--column-width", "260", "--column-width", "140", "--column-width", "180",
        "--page", master_page,
        project=project,
    )

    run(
        "scaffold", "form",
        "--x", str(content["x"] + 32), "--y", str(content["y"] + 32),
        "--width", str(content["width"] - 64),
        "--title", "新增项目",
        "--columns", "3",
        "--field", "项目名称|input|fast-web",
        "--field", "项目类型|select||Vite,Spring Boot,Node",
        "--field", "构建命令|input|npm run build|span=3|help=在工作目录执行，失败会阻断部署",
        "--field", "仓库地址|input||span=2|state=error|error=仓库地址不可访问",
        "--field", "启动命令|input|npm run preview",
        "--page", pages["项目详情"],
        project=project,
    )

    run(
        "scaffold", "state",
        "--kind", "empty",
        "--x", str(content["x"] + 32), "--y", str(content["y"] + 32),
        "--width", str(content["width"] - 64), "--height", "320",
        "--title", "还没有项目",
        "--description", "创建第一个项目后，这里会显示构建与部署记录",
        "--action-text", "新建项目",
        "--page", pages["服务器管理"],
        project=project,
    )

    report = run("validate", "--overlap", "--render", project=project)
    print(json.dumps({"pages": len(run("page", "list", project=project)["pages"]),
                      "issues": report.get("issueCount"),
                      "errors": report.get("errorCount")}, ensure_ascii=False))

    run("export", "html", str(out / "build-platform.html"), "--landing", master_page, "--overwrite", project=project)
    run("export", "png", str(out / "build-platform.zip"), "--overwrite", project=project)
    run(
        "export", "png", str(out / "build-platform-preview.zip"),
        "--only", master_page, "--overwrite", project=project,
    )
    print(f"输出目录：{out}")


if __name__ == "__main__":
    main()
