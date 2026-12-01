"""Call the real editor modules. Never reimplement HTML export in Python."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from cli_anything.prototype_design.core.project import DocumentError

_BRIDGE = Path(__file__).with_name("bridge.mjs")


def find_node() -> str:
    path = shutil.which("node")
    if path:
        return path
    raise DocumentError(
        "未找到 Node，无法读取组件库或导出 HTML。请先安装 Node.js，并在仓库根目录执行 npm install。"
    )


def find_repo_root() -> str:
    override = os.environ.get("PROTOTYPE_DESIGN_ROOT", "").strip()
    if override:
        root = Path(override).expanduser().resolve()
        if not (root / "src" / "utils" / "exportHtml.js").is_file():
            raise DocumentError(
                f"PROTOTYPE_DESIGN_ROOT 不是原型工具仓库：{root}。需要包含 src/utils/exportHtml.js。"
            )
        return str(root)
    for parent in Path(__file__).resolve().parents:
        if (parent / "src" / "utils" / "exportHtml.js").is_file():
            return str(parent)
    raise DocumentError(
        "找不到原型工具仓库（src/utils/exportHtml.js）。"
        "请在仓库内以可编辑方式安装，或设置 PROTOTYPE_DESIGN_ROOT。"
    )


def widget_types() -> list[dict]:
    payload = _run("types")
    return payload["types"]


def widget_types_full() -> list[dict]:
    """Every widget type with its default props, size and style in one call."""
    payload = _run("types-full")
    return payload["types"]


def widget_defaults(widget_type: str) -> dict:
    return _run("defaults", widget_type)


def widget_icons() -> list[str]:
    """Icon names accepted by the ``icon`` widget (Element Plus icon set)."""
    payload = _run("icons")
    return payload["icons"]


def render_html(project: dict, options: dict | None = None) -> str:
    payload = {"project": project, "options": options or {}}
    html = _run_text("export", stdin=json.dumps(payload, ensure_ascii=False))
    stripped = html.lstrip()
    if not stripped.lower().startswith("<!doctype html>"):
        raise DocumentError("buildExportHtml 没有返回 HTML 文档")
    return html


def _run(command: str, *args: str) -> dict:
    raw = _run_text(command, *args)
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise DocumentError(f"Node 桥接返回的不是 JSON：{exc}") from exc


def _run_text(command: str, *args: str, stdin: str | None = None) -> str:
    if not _BRIDGE.is_file():
        raise DocumentError(f"缺少 Node 桥接脚本：{_BRIDGE}")
    env = os.environ.copy()
    env["PROTOTYPE_DESIGN_ROOT"] = find_repo_root()
    try:
        completed = subprocess.run(
            [find_node(), str(_BRIDGE), command, *args],
            input=stdin,
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
    except OSError as exc:
        raise DocumentError(f"无法启动 Node：{exc}") from exc
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        raise DocumentError(detail or f"Node 桥接失败，退出码 {completed.returncode}")
    return completed.stdout
