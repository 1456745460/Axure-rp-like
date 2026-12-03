"""cli-anything-prototype-design — one-shot commands and a default REPL.

命令地图（`--json` 结果都带 `ok` 与 `projectPath`）：

* 项目/页面：`project new|open|save|info|theme|styles|css|outline|diff|sync-chrome`、
  `page list|add|get|rename|switch|duplicate|delete|resize|clear|replace`、`tree list|add-folder|rename|move|delete`。
* 控件：`widget list|add|find|upsert|set|clear|order|move|resize|remove|batch`；
  `list --brief` 只回几何与动作，`batch --quiet --prune PREFIX[,PREFIX]` 精简结果并清掉本批没写到的旧控件，
  `add text --auto-height` 按文字自动撑高，`add html --auto-height` 用无头浏览器实测内容高度；
  控件比画布高/宽时该轴保留坐标，`add|upsert --grow-page`（batch: growPage）改为把页面撑到控件右下角。
* 布局：`layout align|distribute|grid|duplicate|stack`。
* 校验：`validate [--overlap] [--allow-layer] [--ignore-widget ID] [--render] [--page PAGE] [--concurrency N] [--fail-on …]`；
  `--render` 用无头浏览器探针实测溢出（`--page` 只探指定页，默认 2 路并发，`--timeout` 为每页超时；
  单页失败进 `render.failures`），`--fail-on` 命中时先输出报告再退出码 1。
* 脚手架：`scaffold admin|stats|table|form|state|field|modal`（admin 支持 nav-goto/nav-icon/breadcrumb/user/version；
  modal 生成默认隐藏的确认弹层并返回多目标 toggle）。
* 导出：`export html PATH [--landing PAGE_ID]`、`export png PATH.zip [--only PAGE_ID … | --pages a,b]`、
  `render --page A --page B / --pages a,b -o DIR [--scale 2]` 一次截多页（不打 zip，每页一个进程），
  `serve [--detach --pid-file --log]` 后台预览，`undo` / `redo` / `status` / `repl`。
* 会话：`project new` / `project open` 会记住当前项目，后续命令不带 `--project` 也接着用同一个文件。
"""

from __future__ import annotations

import copy
import functools
import http.server
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

import click

from cli_anything.prototype_design import __version__
from cli_anything.prototype_design.core.actions import parse_action
from cli_anything.prototype_design.core.export import export_html, export_png_page, export_png_zip
from cli_anything.prototype_design.core.inspect import diff_projects, project_outline
from cli_anything.prototype_design.core.project import (
    DocumentError,
    add_folder,
    add_page,
    clear_default_style,
    clear_page,
    create_project,
    delete_node,
    delete_page,
    duplicate_page,
    find_page,
    list_pages,
    list_tree,
    load_project_with_kind,
    move_node,
    project_info,
    rename_node,
    rename_page,
    resolve_page_id,
    resize_page,
    save_project,
    page_detail,
    set_custom_css,
    set_default_style,
    set_theme,
    switch_page,
    sync_chrome,
)
from cli_anything.prototype_design.core.session import (
    get_session,
    in_repl,
    set_repl_mode,
)
from cli_anything.prototype_design.core.widgets import (
    AUTO_HEIGHT_TYPES,
    ORDER_MODES,
    UNSET,
    add_widget,
    clear_widget,
    find_widgets,
    list_widgets,
    move_widget,
    order_widget,
    remove_widget,
    resize_widget,
    set_widget,
    upsert_widget,
)
from cli_anything.prototype_design.core.batch import apply_batch
from cli_anything.prototype_design.core.layout import (
    ALIGN_MODES,
    align_widgets,
    distribute_widgets,
    duplicate_widgets,
    grid_widgets,
    stack_widgets,
)
from cli_anything.prototype_design.core.scaffold import (
    add_field,
    add_form_block,
    add_modal,
    add_state_block,
    add_stats,
    add_table_block,
    scaffold_admin,
)
from cli_anything.prototype_design.core.style import style_hints
from cli_anything.prototype_design.core.validate import validate_design, validate_render
from cli_anything.prototype_design.utils.node_backend import (
    widget_defaults,
    widget_icons,
    widget_types,
    widget_types_full,
)
from cli_anything.prototype_design.utils.repl_skin import ReplSkin

REPL_COMMANDS = {
    "project new -o PATH [--blank]": "新建项目 JSON（并记住它）",
    "project open PATH": "打开项目 JSON 或导出的 HTML（并记住它）",
    "project save": "保存项目和撤销历史",
    "project info": "查看项目摘要",
    "project outline [--no-widgets]": "页面树 + 控件清单",
    "project diff A.json B.json [--brief]": "两版原型的控件级差异",
    "project theme --set primary=#2563eb [--show]": "设计令牌",
    "project styles --for button --style radius=8 [--show]": "按控件类型的默认样式",
    "project sync-chrome --from PAGE [--to all|PAGE] [--prefix nav_,topbar_]": "把侧栏/顶栏复制到其它页",
    "page list / add / duplicate / resize / delete / rename / switch": "页面",
    "page replace --page PAGE --file ops.json": "整页重建（失败回滚）",
    "tree list / add-folder / rename / move / delete": "目录树",
    "widget types / icons / styles / list [--brief] / add / set / move / resize / order / remove": "控件",
    "widget batch [--quiet] [--prune PREFIX]": "一次应用一批控件操作（每条可带 page）",
    "layout align / distribute / grid / duplicate / stack": "对齐与均分",
    "validate [--overlap] [--render] [--fail-on error]": "静态校验 + 无头浏览器实测溢出",
    "scaffold admin / stats / table / form / state / field": "页面骨架与可复用区块",
    "export html PATH [--landing PAGE] / export png PATH.zip [--only PAGE]": "导出离线 HTML 或 PNG 压缩包",
    "render --page PAGE -o OUT.png [--scale 2]": "单页快速截图",
    "serve [--detach --pid-file --log]": "本地预览",
    "undo / redo / status": "撤销与会话",
    "help / quit": "帮助和退出",
}

GLOBAL_OPTIONS = ("--json", "--project", "--dry-run", "--strict-project")

# 写到错误位置时最常撞的子命令选项：给出「应写在子命令之后」的提示与正确示例。
SUBCOMMAND_OPTIONS: dict[str, str] = {
    "--page": "widget/list/layout/scaffold 与 render，例如 widget list --page PAGE_ID 或 render --page PAGE_ID -o a.png",
    "--x": "widget add/upsert/move、layout、scaffold 系列，例如 widget add text --x 24 --y 48",
    "--y": "widget add/upsert/move、layout、scaffold 系列，例如 widget add text --x 24 --y 48",
    "--width": "widget add/upsert/resize、layout、scaffold 系列，例如 widget resize ID --width 320 --height 120",
    "--height": "widget add/upsert/resize、layout、scaffold 系列，例如 widget resize ID --width 320 --height 120",
    "--set": "widget add/upsert/set 与 project theme，例如 project theme --set primary=#2563eb",
    "--style": "widget add/upsert/set，例如 widget set ID --style fontSize=16",
    "--action": "widget add/upsert/set，例如 widget add button --action goto:PAGE_ID",
    "--id": "widget/layout 的 --id，例如 layout align --id w_1",
    "--file": "widget batch 与 page replace，例如 page replace --page PAGE --file ops.json",
    "--only": "export png，例如 export png out.zip --only PAGE_ID",
    "--landing": "export html，例如 export html out.html --landing PAGE_ID",
    "--prefix": "project sync-chrome，例如 project sync-chrome --from PAGE --prefix nav_,topbar_,custom_",
    "--for": "project styles，例如 project styles --for button --style borderRadius=8",
    "--variant": "scaffold table / widget add table，例如 --set variant=plain",
    "--scale": "export png / render，例如 render --page PAGE -o a.png --scale 2",
    "--prune": "widget batch，例如 widget batch --prune pn_",
    "--brief": "widget list，例如 widget list --brief",
    "--quiet": "widget batch，例如 widget batch --quiet",
    "--render": "validate，例如 validate --render",
    "--fail-on": "validate，例如 validate --fail-on error",
    "--allow-layer": "validate，例如 validate --overlap --allow-layer",
    "--ignore-widget": "validate，例如 validate --overlap --ignore-widget w_1",
    "--auto-height": "widget add/upsert，例如 widget add text --auto-height（text 与 html）",
}


def _position_hint(ctx: click.Context, exc: click.NoSuchOption) -> click.UsageError | None:
    name = getattr(exc, "option_name", "").split("=")[0]
    if name in GLOBAL_OPTIONS:
        return click.UsageError(
            f"{exc.format_message()}\n提示：{name} 是全局选项，可放在子命令之前，或写在子命令之后"
            f"（子命令后只支持 --project/--json/--dry-run）。"
        )
    example = SUBCOMMAND_OPTIONS.get(name)
    if example is None:
        return None
    return click.UsageError(
        f"{exc.format_message()}\n提示：{name} 属于子命令选项，应写在子命令之后，而不是全局位置（{example}）。"
    )


class HintedCommand(click.Command):
    """同名子命令级别也要给出“全局选项位置”的提示，而不是 Did you mean --parent。"""

    def parse_args(self, ctx, args):
        try:
            return super().parse_args(ctx, args)
        except click.NoSuchOption as exc:
            hint = _position_hint(ctx, exc)
            if hint is not None:
                raise hint from exc
            raise


class HintedGroup(click.Group):
    """Explain the global-option position instead of Click's misleading “Did you mean”."""

    command_class = HintedCommand

    def parse_args(self, ctx, args):
        try:
            return super().parse_args(ctx, args)
        except click.NoSuchOption as exc:
            hint = _position_hint(ctx, exc)
            if hint is not None:
                raise hint from exc
            raise


def emit(ctx: click.Context, payload: dict, human: str | None = None) -> None:
    # 每次结果都带上实际写入的文件，方便 agent 核对自己没因隐式 session 写错项目。
    sess = get_session()
    if sess.has_project() and sess.project_path:
        payload.setdefault("projectPath", sess.project_path)
    if sess.has_project() and sess.source_path:
        payload.setdefault("sourcePath", sess.source_path)
    if ctx.obj.get("json") or human is None:
        click.echo(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    click.echo(human)


def fail(ctx: click.Context, error: Exception) -> None:
    message = str(error)
    if ctx.obj.get("json"):
        click.echo(json.dumps({"ok": False, "error": message}, ensure_ascii=False), err=True)
    else:
        click.echo(message, err=True)
    raise SystemExit(1)


def parse_pairs(values: tuple[str, ...] | None, flag: str) -> dict:
    out: dict = {}
    for item in values or ():
        if "=" not in item:
            raise DocumentError(f"{flag} 需要 key=value，收到：{item}")
        key, raw = item.split("=", 1)
        key = key.strip()
        if not key:
            raise DocumentError(f"{flag} 的键不能为空")
        try:
            out[key] = json.loads(raw)
        except json.JSONDecodeError:
            out[key] = raw
    return out


def ok(payload: dict) -> dict:
    return {"ok": True, **payload}


def with_warnings(payload: dict, warnings: list[str]) -> dict:
    if warnings:
        payload["warnings"] = warnings
    return payload


def flatten_ids(values: Iterable[str | None] | None) -> list[str]:
    """展平可重复选项与逗号列表，保序去重；空白项忽略。"""
    ids: list[str] = []
    for raw in values or ():
        for piece in str(raw if raw is not None else "").split(","):
            piece = piece.strip()
            if piece and piece not in ids:
                ids.append(piece)
    return ids


def read_batch_ops(path: str | None) -> Any:
    """从 stdin（``-``）、JSON 文件或 ``@path`` 读取 ops；``{ops: [...]}`` 也接受。"""
    raw_path = str(path if path is not None else "-").strip() or "-"
    source = raw_path.removeprefix("@")
    if source == "-":
        raw = sys.stdin.read()
    else:
        try:
            raw = Path(source).read_text(encoding="utf-8")
        except OSError as exc:
            raise DocumentError(f"无法读取批量文件：{raw_path}（{exc}）") from exc
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise DocumentError(f"批量内容不是合法 JSON：{exc}") from exc
    return payload.get("ops") if isinstance(payload, dict) else payload


def parse_map_spec(spec: str | None, flag: str) -> dict[str, str]:
    """``a=x,b=y`` → ``{"a": "x", "b": "y"}``（保序）。"""
    out: dict[str, str] = {}
    for item in str(spec or "").split(","):
        item = item.strip()
        if not item:
            continue
        if "=" not in item:
            raise DocumentError(f"{flag} 需要 label=value，收到：{item}")
        key, value = item.split("=", 1)
        key, value = key.strip(), value.strip()
        if not key:
            raise DocumentError(f"{flag} 的 label 不能为空：{item}")
        out[key] = value
    return out


def parse_nav_icons(values: Sequence[str] | None, labels: Sequence[str]) -> dict[str, str] | str | None:
    """`--nav-icon Menu` 统一图标；`--nav-icon 项目集=Folder` 按 label；两者可混用（后者覆盖）。"""
    uniform: str | None = None
    per_label: dict[str, str] = {}
    for raw in values or ():
        item = str(raw).strip()
        if not item:
            continue
        if "=" in item:
            key, name = item.split("=", 1)
            key, name = key.strip(), name.strip()
            if not key or not name:
                raise DocumentError(f"--nav-icon 需要 Icon 或 label=Icon，收到：{item}")
            per_label[key] = name
        else:
            uniform = item
    if uniform is not None:
        merged = {label: uniform for label in labels}
        merged.update(per_label)
        return merged
    return per_label or None


def parse_row_json(values: Sequence[str] | None) -> list[list[Any]]:
    """``--row-json '[[…],[…]]'``、单行 ``[… ]`` 或 ``@file.json``。"""
    rows: list[list[Any]] = []
    for raw in values or ():
        text = str(raw).strip()
        if text.startswith("@"):
            path = text[1:]
            try:
                text = Path(path).read_text(encoding="utf-8")
            except OSError as exc:
                raise DocumentError(f"无法读取行数据文件：{path}（{exc}）") from exc
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            raise DocumentError(f"--row-json 不是合法 JSON：{exc}") from exc
        if not isinstance(payload, list):
            raise DocumentError("--row-json 需要 JSON 数组：整表 [[…], …] 或单行 […]，单元格可为字符串或对象")
        if all(isinstance(row, list) for row in payload):
            rows.extend(list(row) for row in payload)
        elif any(isinstance(row, list) for row in payload):
            raise DocumentError("--row-json 不能混用行与单元格：要么 [[…],[…]] 整表，要么 [… ] 单行")
        else:
            rows.append(list(payload))
    return rows


def parse_row_actions(values: Sequence[str] | None) -> list[dict[str, Any]] | None:
    """``--row-actions "编辑=goto:page_x,删除"``；也接受 JSON 数组作为转义口子。"""
    actions: list[dict[str, Any]] = []
    for raw in values or ():
        text = str(raw).strip()
        if not text:
            continue
        if text.startswith("["):
            try:
                payload = json.loads(text)
            except json.JSONDecodeError as exc:
                raise DocumentError(f"--row-actions 不是合法 JSON：{exc}") from exc
            for item in payload if isinstance(payload, list) else []:
                if isinstance(item, str):
                    actions.append({"text": item.strip() or "操作"})
                elif isinstance(item, dict):
                    actions.append(dict(item))
                else:
                    raise DocumentError("--row-actions 的 JSON 每项必须是字符串或 {text, action} 对象")
            continue
        for item in text.split(","):
            item = item.strip()
            if not item:
                continue
            if "=" in item:
                label, action = item.split("=", 1)
                label, action = label.strip(), action.strip()
                if not label:
                    raise DocumentError(f"--row-actions 的按钮文字不能为空：{item}")
                entry: dict[str, Any] = {"text": label}
                if action:
                    entry["action"] = action
                actions.append(entry)
            else:
                actions.append({"text": item})
    return actions or None


FIELD_SPEC_KEYS = ("span", "state", "help", "error", "placeholder", "required", "options", "kind", "value", "label")

# `scaffold field --help` 不带值时显示命令帮助，带值才是控件的 help 文案。
FIELD_HELP_FLAG = "\x00field-help"


def parse_field_spec(spec: str) -> dict[str, Any]:
    """``label|kind|value|opt1,opt2|span=3|state=error|help=…``（旧的 4 段写法照旧）。"""
    parts = str(spec).split("|")
    field: dict[str, Any] = {"label": parts[0].strip()}
    if len(parts) > 1 and parts[1].strip():
        field["kind"] = parts[1].strip()
    if len(parts) > 2:
        field["value"] = parts[2]
    if len(parts) > 3 and parts[3].strip():
        field["options"] = [option.strip() for option in parts[3].split(",") if option.strip()]
    for extra in parts[4:]:
        extra = extra.strip()
        if not extra:
            continue
        if extra == "required":
            field["required"] = True
            continue
        if "=" not in extra:
            raise DocumentError(
                f"--field 第 5 段起需要 key=value（{'/'.join(FIELD_SPEC_KEYS)}），收到：{extra}"
            )
        key, value = extra.split("=", 1)
        key, value = key.strip(), value.strip()
        if key == "span":
            try:
                field["span"] = int(value)
            except ValueError as exc:
                raise DocumentError(f"--field 的 span 需要整数，收到：{value}") from exc
        elif key == "required":
            field["required"] = value.lower() not in {"false", "0", "no", "off", ""}
        elif key == "options":
            field["options"] = [option.strip() for option in value.split(",") if option.strip()]
        elif key in FIELD_SPEC_KEYS:
            field[key] = value
        else:
            raise DocumentError(f"--field 不认识的键：{key}（可用 {'/'.join(FIELD_SPEC_KEYS)}）")
    return field


def recount_issues(report: dict[str, Any]) -> dict[str, Any]:
    """合并 render 溢出后重算 severity 计数与 ok。"""
    issues = report.get("issues") or []
    errors = sum(1 for issue in issues if issue.get("severity") == "error")
    warnings = sum(1 for issue in issues if issue.get("severity") == "warning")
    report["issueCount"] = len(issues)
    report["errorCount"] = errors
    report["warningCount"] = warnings
    report["ok"] = errors == 0
    return report


def replace_page_widgets(project: dict[str, Any], page_id: str, ops: Any) -> dict[str, Any]:
    """清空整页再按 ops 重建；任何一步失败都把页面恢复成快照（整页回滚）。"""
    page_id = resolve_page_id(project, page_id)
    page = find_page(project, page_id)
    snapshot = copy.deepcopy(page)
    replaced = len(page.get("widgets") or [])
    try:
        clear_page(project, page_id)
        batch = apply_batch(project, ops, widget_defaults, page_id=page_id)
    except Exception:
        page.clear()
        page.update(snapshot)
        raise
    return {
        "page": {"id": page["id"], "name": page["name"]},
        "replaced": replaced,
        "applied": batch["applied"],
        "failed": batch["failed"],
        "widgetCount": len(page.get("widgets") or []),
    }


@click.group(invoke_without_command=True, cls=HintedGroup)
@click.option("--json", "use_json", is_flag=True, help="Output as JSON")
@click.option("--project", "project_path", type=str, default=None, help="Path to project file")
@click.option("--dry-run", "dry_run", is_flag=True, default=False, help="Run without saving")
@click.option("--strict-project", "strict_project", is_flag=True, default=False, help="Require an explicit --project")
@click.version_option(__version__, prog_name="cli-anything-prototype-design")
@click.pass_context
def cli(ctx: click.Context, use_json: bool, project_path: str | None, dry_run: bool, strict_project: bool) -> None:
    ctx.ensure_object(dict)
    ctx.obj["json"] = use_json
    ctx.obj["dry_run"] = dry_run
    _RUNTIME["dry_run"] = dry_run
    if project_path:
        try:
            get_session().open_path(project_path)
        except DocumentError as exc:
            fail(ctx, exc)
    else:
        # 每个子命令都是新进程：不带 --project 时恢复上一次 new/open 的文件，
        # 否则文档里承诺的“不给 --project 就操作上次的项目”根本不成立。
        get_session().open_last()
    if strict_project and not project_path and ctx.invoked_subcommand not in (None, "project", "repl", "status"):
        fail(
            ctx,
            DocumentError("--strict-project 要求显式 --project：否则命令会静默写入上一次打开的项目文件"),
        )
    if ctx.invoked_subcommand is None:
        if in_repl():
            return
        ctx.invoke(repl)


@cli.result_callback()
def auto_save_on_exit(result, use_json, project_path, dry_run, strict_project):
    if in_repl() or dry_run or _RUNTIME["dry_run"]:
        return
    sess = get_session()
    if sess.has_project() and sess._modified and sess.project_path:
        try:
            sess.save_session()
        except Exception as exc:
            click.echo(f"Warning: Auto-save failed: {exc}", err=True)


_RUNTIME: dict[str, bool] = {"dry_run": False}


def guarded(fn):
    # 全局选项也能写在子命令后（agent 的自然顺序），不只局限于命令前。
    fn = click.option(
        "--project", "project_option", default=None, metavar="PATH", help="项目 JSON 或导出的 HTML（也可放在命令前）"
    )(fn)
    fn = click.option("--json", "json_option", is_flag=True, default=False, hidden=True, help="输出 JSON")(fn)
    fn = click.option("--dry-run", "dry_run_flag", is_flag=True, default=False, hidden=True, help="不写回项目文件")(fn)

    @click.pass_context
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        ctx = args[0] if args else click.get_current_context()
        if kwargs.pop("dry_run_flag", False):
            _RUNTIME["dry_run"] = True
            ctx.obj["dry_run"] = True
        if kwargs.pop("json_option", False):
            ctx.obj["json"] = True
        project_option = kwargs.pop("project_option", None)
        if project_option:
            try:
                get_session().open_path(project_option)
            except DocumentError as exc:
                fail(ctx, exc)
        try:
            return fn(*args, **kwargs)
        except DocumentError as exc:
            fail(ctx, exc)
        except (click.exceptions.ClickException, click.exceptions.Exit, click.Abort):
            # Click 自己的控制流（用法错误退出码 2、Abort、Exit）原样上抛。
            raise
        except Exception as exc:  # noqa: BLE001 - --json 契约优先于 Python 栈
            # 未知选项由 Click 处理；其它意外异常也必须转成 {"ok": false}，
            # 否则 agent 拿到的是 traceback 而不是可解析的错误。
            fail(ctx, DocumentError(f"内部错误（{type(exc).__name__}）：{exc}"))

    return wrapper


@cli.group(cls=HintedGroup)
def project() -> None:
    """Create, open, and inspect project JSON files."""


@project.command("new")
@click.option("-o", "--output", "output_path", required=True, help="Project JSON path")
@click.option("--name", default="未命名项目", show_default=True)
@click.option("--blank", is_flag=True, default=False, help="不创建默认「首页」，先给空项目")
@click.option("--overwrite", is_flag=True, default=False)
@guarded
def project_new(ctx, output_path: str, name: str, blank: bool, overwrite: bool) -> None:
    sess = get_session()
    created = create_project(name, blank=blank)
    if not ctx.obj.get("dry_run"):
        save_project(output_path, created, overwrite=overwrite)
    sess.set_project(created, output_path, reset_history=True, remember=not ctx.obj.get("dry_run"))
    if not ctx.obj.get("dry_run"):
        sess.save_session()
    emit(
        ctx,
        ok({"project": project_info(created), "path": sess.project_path, "blank": blank}),
        f"已创建 {sess.project_path}" + ("（空项目）" if blank else ""),
    )


@project.command("open")
@click.argument("path")
@guarded
def project_open(ctx, path: str) -> None:
    sess = get_session()
    project_doc = sess.open_path(path)
    payload = ok({"project": project_info(project_doc), "path": sess.project_path})
    if sess.source_path:
        payload["sourcePath"] = sess.source_path
        payload["note"] = "HTML 是只读来源；后续修改写回同目录 JSON"
    emit(
        ctx,
        payload,
        f"已打开 {path}"
        + (f"（写回目标：{sess.project_path}，原 HTML 不会被覆盖）" if sess.source_path else ""),
    )


@project.command("save")
@guarded
def project_save(ctx) -> None:
    if ctx.obj.get("dry_run"):
        emit(ctx, ok({"saved": False, "dryRun": True}), "dry-run：未写入")
        return
    path = get_session().save_session()
    emit(ctx, ok({"path": path}), f"已保存 {path}")


@project.command("info")
@guarded
def project_info_cmd(ctx) -> None:
    sess = get_session()
    payload = ok({"project": project_info(sess.require_project()), "path": sess.project_path})
    emit(ctx, payload)


@project.command("theme")
@click.option("--set", "sets", multiple=True, help="设计令牌 key=value，可重复（primary/success/danger/text/muted/bg/surface/border/radius/font）")
@click.option("--show", is_flag=True, default=False, help="只读显示当前 theme")
@guarded
def project_theme_cmd(ctx, sets: tuple[str, ...], show: bool) -> None:
    """写项目设计令牌（浅合并），导出时注入 :root{--fb-*}。"""
    if not sets and not show:
        raise DocumentError("需要 --set k=v（可重复）或 --show")
    values = parse_pairs(sets, "--set")
    if not values:
        theme = get_session().require_project().get("theme") or {}
        emit(ctx, ok({"theme": theme}), json.dumps(theme, ensure_ascii=False) or "（未设置 theme）")
        return
    result = get_session().mutate(lambda project_doc: set_theme(project_doc, values))
    summary = json.dumps(result["theme"], ensure_ascii=False)
    if result.get("changed"):
        summary += f"（更新 {', '.join(result['changed'])}）"
    emit(ctx, ok(result), summary)


@project.command("css")
@click.option("--set", "css_text", default=None, metavar="CSS", help="直接写入项目级 CSS")
@click.option("--file", "css_file", default=None, metavar="PATH", help="从文件读取 CSS（- 表示 stdin）")
@click.option("--show", is_flag=True, default=False, help="只读返回当前 CSS")
@click.option("--clear", is_flag=True, default=False, help="清空项目级 CSS")
@guarded
def project_css_cmd(ctx, css_text, css_file, show, clear) -> None:
    """项目级自定义 CSS：导出 HTML / 预览 / PNG 生效，编辑器画布不注入。"""
    project = get_session().require_project()
    if show:
        emit(ctx, ok({"customCss": project.get("customCss") or ""}), project.get("customCss") or "（未设置 customCss）")
        return
    if clear and (css_text is not None or css_file):
        raise DocumentError("--clear 不能和 --set / --file 同时使用")
    if css_text is not None and css_file:
        raise DocumentError("--set 与 --file 只能选一个")
    if clear:
        content = ""
    elif css_file:
        if css_file == "-":
            content = sys.stdin.read()
        else:
            try:
                content = Path(css_file).expanduser().read_text(encoding="utf-8")
            except OSError as exc:
                raise DocumentError(f"读取 CSS 文件失败：{exc}") from exc
    elif css_text is not None:
        content = css_text
    else:
        raise DocumentError("需要 --set / --file / --clear / --show 之一")
    stored = get_session().mutate(lambda project_doc: {"customCss": set_custom_css(project_doc, content)})
    emit(
        ctx,
        ok({"customCss": stored.get("customCss") or "", "length": len(stored.get("customCss") or "")}),
        f"已{'清空' if not stored.get('customCss') else '写入'}自定义 CSS（{len(stored.get('customCss') or '')} 字符）",
    )


@project.command("styles")
@click.option("--for", "widget_type", default=None, metavar="TYPE", help="控件类型，例如 button / input / table")
@click.option("--style", "styles", multiple=True, help="按类型的默认 CSS key=value，可重复")
@click.option("--replace", is_flag=True, default=False, help="用本次 style 整体替掉该类型的旧默认")
@click.option("--clear", is_flag=True, default=False, help="删除该类型（或全部）默认样式")
@click.option("--show", is_flag=True, default=False, help="只读显示 project.defaultStyles")
@guarded
def project_styles_cmd(ctx, widget_type: str | None, styles: tuple[str, ...], replace: bool, clear: bool, show: bool) -> None:
    """按控件类型预置样式（project.defaultStyles），add/upsert 时自动合并。"""
    if clear:
        result = get_session().mutate(lambda project_doc: clear_default_style(project_doc, widget_type))
        emit(
            ctx,
            ok(result),
            f"已清除默认样式：{'、'.join(result['removed']) or '（无）'}",
        )
        return
    values = parse_pairs(styles, "--style")
    if values:
        if not widget_type:
            raise DocumentError("--style 需要配 --for TYPE，例如 --for button --style borderRadius=8")
        result = get_session().mutate(
            lambda project_doc: set_default_style(project_doc, widget_type, values, replace=replace)
        )
        summary = json.dumps(result["style"], ensure_ascii=False)
        emit(
            ctx,
            with_warnings(ok(result), result.get("warnings") or []),
            f"{result['type']} 默认样式：{summary}",
        )
        return
    if not show:
        raise DocumentError("需要 --for TYPE --style k=v（可重复）、--clear 或 --show")
    stored = get_session().require_project().get("defaultStyles") or {}
    emit(ctx, ok({"defaultStyles": stored}), json.dumps(stored, ensure_ascii=False) or "（未设置 defaultStyles）")


@project.command("outline")
@click.option("--no-widgets", "no_widgets", is_flag=True, default=False, help="只给页面与控件类型统计，不逐条列控件")
@guarded
def project_outline_cmd(ctx, no_widgets: bool) -> None:
    """页面树 + 控件清单（带几何与动作），比翻 JSON 快。"""
    outline = project_outline(get_session().require_project(), include_widgets=not no_widgets)
    summary = f"{outline['pageCount']} 页 / {outline['widgetCount']} 个控件"
    for page in outline["pages"]:
        summary += f"\n  {page['path']}（{page['widgetCount']}）"
    emit(ctx, ok(outline), summary)


@project.command("diff")
@click.argument("before_path")
@click.argument("after_path")
@click.option("--brief", is_flag=True, default=False, help="只列改动字段名，不带 before/after 值")
@guarded
def project_diff_cmd(ctx, before_path: str, after_path: str, brief: bool) -> None:
    """两个项目 JSON 的控件级差异（新增/删除/修改），设计稿迭代时看这个。"""
    before, _ = load_project_with_kind(before_path)
    after, _ = load_project_with_kind(after_path)
    result = diff_projects(before, after, brief=brief)
    emit(
        ctx,
        ok({"before": os.path.abspath(before_path), "after": os.path.abspath(after_path), **result}),
        result["summary"],
    )


@project.command("sync-chrome")
@click.option("--from", "source", required=True, metavar="PAGE_ID", help="源页面 id（带 nav_/topbar_ 控件的母版）")
@click.option("--to", "targets", multiple=True, metavar="all|PAGE_ID", help="目标页，可重复/逗号；默认 all（除源页以外全部）")
@click.option("--prefix", "prefixes", multiple=True, metavar="PREFIX", help="额外母版前缀，可重复/逗号（默认已含 nav_,topbar_）")
@click.option("--id", "ids", multiple=True, metavar="WIDGET_ID", help="显式指定要同步的控件 id，可重复/逗号")
@guarded
def project_sync_chrome_cmd(
    ctx, source: str, targets: tuple[str, ...], prefixes: tuple[str, ...], ids: tuple[str, ...]
) -> None:
    """把源页的侧栏/顶栏（id 前缀 nav_/topbar_，可追加）复制到其它页。"""
    chosen = flatten_ids(targets)
    extra_prefixes = flatten_ids(prefixes)
    chosen_ids = flatten_ids(ids)
    result = get_session().mutate(
        lambda project_doc: sync_chrome(
            project_doc,
            source,
            chosen or "all",
            prefixes=extra_prefixes or None,
            ids=chosen_ids or None,
        )
    )
    pages = result.get("pages") or []
    detail = "，".join(f"{item['pageId']} 复制 {item['copied']} 个" for item in pages)
    emit(
        ctx,
        ok(result),
        f"已同步 {result['totalCopied']} 个控件到 {len(pages)} 页" + (f"（{detail}）" if detail else ""),
    )


@cli.group(cls=HintedGroup)
def page() -> None:
    """Pages in the open project."""


@page.command("list")
@guarded
def page_list(ctx) -> None:
    pages = list_pages(get_session().require_project())
    emit(ctx, ok({"pages": pages}))


@page.command("add")
@click.argument("name", required=False, default="新页面")
@click.option("--parent", "parent_id", default=None, help="Folder node id")
@click.option("--width", default=None, type=float, help="页面宽度，默认 1440")
@click.option("--height", default=None, type=float, help="页面高度，默认 900")
@guarded
def page_add(ctx, name: str, parent_id: str | None, width: float | None, height: float | None) -> None:
    result = get_session().mutate(
        lambda project_doc: add_page(project_doc, name, parent_id, width=width, height=height)
    )
    emit(ctx, ok(result), f"已添加页面 {result['page']['name']}（{result['page']['width']}×{result['page']['height']}）")


@page.command("duplicate")
@click.argument("page_id")
@click.option("--name", default=None, help="副本名称，默认「原名 副本」")
@click.option("--no-switch", "switch", is_flag=True, default=True, flag_value=False, help="复制后保持当前页不变")
@guarded
def page_duplicate(ctx, page_id: str, name: str | None, switch: bool) -> None:
    """复制整页（控件 id 全部重建），免去逐控件重建重复的侧栏与弹窗背景。"""
    result = get_session().mutate(lambda project_doc: duplicate_page(project_doc, page_id, name, switch=switch))
    emit(ctx, ok(result), f"已复制为 {result['page']['name']}（{result['widgetCount']} 个控件）")


@page.command("delete")
@click.argument("page_id")
@click.option("--allow-empty", "allow_empty", is_flag=True, default=False, help="允许删到空项目（至少一页的限制取消）")
@guarded
def page_delete(ctx, page_id: str, allow_empty: bool) -> None:
    result = get_session().mutate(lambda project_doc: delete_page(project_doc, page_id, allow_empty=allow_empty))
    emit(ctx, ok(result), f"已删除页面 {result['deletedPage']['name']}")


@page.command("resize")
@click.argument("page_id")
@click.option("--width", default=None, type=float)
@click.option("--height", default=None, type=float)
@guarded
def page_resize(ctx, page_id: str, width: float | None, height: float | None) -> None:
    result = get_session().mutate(lambda project_doc: resize_page(project_doc, page_id, width=width, height=height))
    emit(
        ctx,
        ok(result),
        f"页面尺寸 {result['width']}×{result['height']}" + (f"，{len(result['outOfBounds'])} 个控件超出画布" if result["outOfBounds"] else ""),
    )


@page.command("clear")
@click.argument("page_id")
@guarded
def page_clear(ctx, page_id: str) -> None:
    """清空页面上所有控件，重建前不必逐条 remove。"""
    result = get_session().mutate(lambda project_doc: clear_page(project_doc, page_id))
    emit(ctx, ok(result), f"已清空 {result['removed']} 个控件")


@page.command("rename")
@click.argument("page_id")
@click.argument("name")
@guarded
def page_rename(ctx, page_id: str, name: str) -> None:
    result = get_session().mutate(lambda project_doc: rename_page(project_doc, page_id, name))
    emit(ctx, ok({"page": result}), f"已重命名为 {result['name']}")


@page.command("switch")
@click.argument("page_id")
@guarded
def page_switch(ctx, page_id: str) -> None:
    result = get_session().mutate(lambda project_doc: switch_page(project_doc, page_id))
    emit(ctx, ok({"page": result}), f"当前页 {result['name']}")


@page.command("get")
@click.argument("page_id")
@guarded
def page_get(ctx, page_id: str) -> None:
    emit(ctx, ok({"page": page_detail(get_session().require_project(), page_id)}))


@page.command("replace")
@click.option("--page", "page_id", required=True, metavar="PAGE", help="要整页重建的页面 ID 或唯一名称")
@click.option("--file", "path", default="-", metavar="PATH|-", help="ops JSON（数组或 {ops:[…]}），- 表示 stdin，也接受 @file")
@guarded
def page_replace(ctx, page_id: str, path: str) -> None:
    """先清空整页再按同一份 batch ops 重建；任何 op 失败都回滚到原页。"""
    ops = read_batch_ops(path)
    result = get_session().mutate(lambda project_doc: replace_page_widgets(project_doc, page_id, ops))
    emit(
        ctx,
        ok(result),
        f"已重建 {result['page']['name']}：清掉 {result['replaced']} 个，写入 {result['widgetCount']} 个",
    )


@cli.group(cls=HintedGroup)
def tree() -> None:
    """Page and folder tree."""


@tree.command("list")
@guarded
def tree_list(ctx) -> None:
    """扁平列出目录节点（id / 类型 / 层级 / 路径），不用再翻 JSON。"""
    nodes = list_tree(get_session().require_project())
    emit(ctx, ok({"count": len(nodes), "nodes": nodes}), f"{len(nodes)} 个节点")


@tree.command("add-folder")
@click.argument("label", required=False, default="新建文件夹")
@click.option("--parent", "parent_id", default=None)
@guarded
def tree_add_folder(ctx, label: str, parent_id: str | None) -> None:
    result = get_session().mutate(lambda project_doc: add_folder(project_doc, label, parent_id))
    emit(ctx, ok({"node": result}), f"已添加文件夹 {result['label']}")


@tree.command("rename")
@click.argument("node_id")
@click.argument("label")
@guarded
def tree_rename(ctx, node_id: str, label: str) -> None:
    result = get_session().mutate(lambda project_doc: rename_node(project_doc, node_id, label))
    emit(ctx, ok({"node": result}), f"已重命名 {result['label']}")


@tree.command("move")
@click.argument("node_id")
@click.argument("target_id")
@click.option("--position", type=click.Choice(["inner", "before", "after"]), default="inner")
@guarded
def tree_move(ctx, node_id: str, target_id: str, position: str) -> None:
    result = get_session().mutate(lambda project_doc: move_node(project_doc, node_id, target_id, position))
    emit(ctx, ok({"node": result}), f"已移动 {result['id']}")


@tree.command("delete")
@click.argument("node_id")
@click.option("--allow-empty", "allow_empty", is_flag=True, default=False, help="允许删到空项目（默认拒绝删最后一页）")
@guarded
def tree_delete(ctx, node_id: str, allow_empty: bool) -> None:
    result = get_session().mutate(lambda project_doc: delete_node(project_doc, node_id, allow_empty=allow_empty))
    emit(ctx, ok(result), f"已删除节点，剩余 {result['pageCount']} 页")


@cli.group(cls=HintedGroup)
def widget() -> None:
    """Widgets on the current page."""


@widget.command("types")
@click.option("--with-defaults", is_flag=True, default=False, help="同时返回默认 props/size/style 与盒模型")
@guarded
def widget_types_cmd(ctx, with_defaults: bool) -> None:
    types = widget_types_full() if with_defaults else widget_types()
    emit(ctx, ok({"types": types}))


@widget.command("icons")
@click.option("--search", default=None, help="按子串过滤图标名，不区分大小写")
@guarded
def widget_icons_cmd(ctx, search: str | None) -> None:
    """列出 icon 控件可用的 Element Plus 图标名（共 293 个）。"""
    names = widget_icons()
    needle = (search or "").strip().lower()
    if needle:
        names = [name for name in names if needle in name.lower()]
    emit(ctx, ok({"count": len(names), "icons": names}), "\n".join(names))


@widget.command("styles")
@guarded
def widget_styles_cmd(ctx) -> None:
    """--style 的透传规则：哪些键被画布接管、数字何时补 px。"""
    emit(ctx, ok(style_hints()))


@widget.command("list")
@click.option("--page", "page_id", default=None)
@click.option("--brief", is_flag=True, default=False, help="只返回 id/type/name/几何/action，不带 props/style/zIndex")
@guarded
def widget_list(ctx, page_id: str | None, brief: bool) -> None:
    items = list_widgets(get_session().require_project(), page_id, brief=brief)
    emit(ctx, ok({"count": len(items), "widgets": items}))


@widget.command("add")
@click.argument("widget_type")
@click.option("--x", default=None, type=float, help="默认 0")
@click.option("--y", default=None, type=float, help="默认 0")
@click.option("--width", default=None, type=float, help="直接指定宽度，免去二次 resize")
@click.option("--height", default=None, type=float, help="直接指定高度，免去二次 resize")
@click.option("--id", "widget_id", default=None, help="指定稳定 id（脚本重跑时便于 upsert）")
@click.option("--centered", is_flag=True, default=False)
@click.option(
    "--auto-height",
    "auto_height",
    is_flag=True,
    default=False,
    help="按内容自动撑高：text 用盒模型估算，html 用无头浏览器实测",
)
@click.option("--set", "sets", multiple=True, help="prop key=value")
@click.option("--style", "styles", multiple=True, help="任意 CSS key=value")
@click.option("--action", "action", default=None, help="goto:PAGE_ID / toggle:A,B / back / url:https://…")
@click.option("--name", default=None, help="控件名称（图层列表可读，缺省用组件名）")
@click.option("--hidden/--shown", "hidden", default=None, help="初始隐藏（style.display=none）；toggle 可再显示")
@click.option(
    "--grow-page",
    "grow_page",
    is_flag=True,
    default=False,
    help="控件超出画布时把页面撑到控件右下角，而不是夹取坐标",
)
@click.option("--page", "page_id", default=None)
@guarded
def widget_add(
    ctx, widget_type, x, y, width, height, widget_id, centered, auto_height, sets, styles, action, name, hidden,
    grow_page, page_id
) -> None:
    defaults = widget_defaults(widget_type)
    if auto_height and defaults.get("type") not in AUTO_HEIGHT_TYPES:
        raise DocumentError(
            f"--auto-height 支持 {'、'.join(sorted(AUTO_HEIGHT_TYPES))}，收到 {defaults.get('type')}；"
            "其它控件直接用 --height"
        )
    props = parse_pairs(sets, "--set")
    style = parse_pairs(styles, "--style")
    warnings: list[str] = []
    result = get_session().mutate(
        lambda project_doc: add_widget(
            project_doc,
            defaults,
            x,
            y,
            centered=centered,
            props=props,
            style=style,
            action=parse_action(action),
            page_id=page_id,
            width=width,
            height=height,
            widget_id=widget_id,
            name=name,
            hidden=hidden,
            warnings=warnings,
            auto_height=auto_height,
            grow_page=grow_page,
        )
    )
    emit(
        ctx,
        with_warnings(ok({"widget": result}), warnings),
        f"已添加 {result['type']} {result['id']}"
        + (f"（{result['width']}×{result['height']}）" if auto_height else "")
        + (f"\n⚠ {'; '.join(warnings)}" if warnings else ""),
    )


@widget.command("find")
@click.option("--text", default=None, help="在名称、类型和 props 里搜索")
@click.option("--type", "type_", default=None, help="按控件类型过滤")
@click.option("--page", "page_id", default=None)
@guarded
def widget_find(ctx, text, type_, page_id) -> None:
    matches = find_widgets(get_session().require_project(), text=text, type=type_, page_id=page_id)
    emit(ctx, ok({"count": len(matches), "widgets": matches}), f"匹配 {len(matches)} 个控件")


@widget.command("upsert")
@click.argument("widget_type")
@click.argument("widget_id")
@click.option("--x", default=None, type=float, help="不传则保留旧控件坐标（新控件为 0）")
@click.option("--y", default=None, type=float, help="不传则保留旧控件坐标（新控件为 0）")
@click.option("--width", default=None, type=float)
@click.option("--height", default=None, type=float)
@click.option("--set", "sets", multiple=True)
@click.option("--style", "styles", multiple=True)
@click.option("--action", "action", default=None, help="goto:PAGE_ID / toggle:A,B / back / url:https://…")
@click.option("--name", default=None, help="控件名称")
@click.option("--hidden/--shown", "hidden", default=None, help="初始隐藏 / 移除隐藏")
@click.option("--replace", is_flag=True, default=False, help="丢弃本次未提到的旧 props/style（先重置为组件默认）")
@click.option(
    "--auto-height",
    "auto_height",
    is_flag=True,
    default=False,
    help="按内容自动撑高：text 用盒模型估算，html 用无头浏览器实测",
)
@click.option(
    "--grow-page",
    "grow_page",
    is_flag=True,
    default=False,
    help="控件超出画布时把页面撑到控件右下角，而不是夹取坐标",
)
@click.option("--page", "page_id", default=None)
@guarded
def widget_upsert(
    ctx, widget_type, widget_id, x, y, width, height, sets, styles, action, name, hidden, replace, auto_height,
    grow_page, page_id
) -> None:
    defaults = widget_defaults(widget_type)
    if auto_height and defaults.get("type") not in AUTO_HEIGHT_TYPES:
        raise DocumentError(
            f"--auto-height 支持 {'、'.join(sorted(AUTO_HEIGHT_TYPES))}，收到 {defaults.get('type')}；"
            "其它控件直接用 --height"
        )
    warnings: list[str] = []
    result = get_session().mutate(
        lambda project_doc: upsert_widget(
            project_doc,
            defaults,
            widget_id,
            x,
            y,
            props=parse_pairs(sets, "--set"),
            style=parse_pairs(styles, "--style"),
            action=parse_action(action),
            replace=replace,
            width=width,
            height=height,
            page_id=page_id,
            name=name,
            hidden=hidden,
            warnings=warnings,
            auto_height=auto_height,
            grow_page=grow_page,
        )
    )
    emit(ctx, with_warnings(ok({"widget": result}), warnings), f"已写入 {result['id']}")


@widget.command("clear")
@click.argument("widget_id")
@click.option("--props", "props_flag", is_flag=True, default=False, help="同时清空 props")
@click.option("--style", "style_flag", is_flag=True, default=False, help="同时清空 style")
@click.option("--action", "action_flag", is_flag=True, default=False, help="同时清除动作")
@click.option("--page", "page_id", default=None)
@guarded
def widget_clear(ctx, widget_id, props_flag, style_flag, action_flag, page_id) -> None:
    """清空控件的 props/style/action，不被旧值 merge。"""
    clear_props = props_flag or not (props_flag or style_flag or action_flag)
    clear_style = style_flag or not (props_flag or style_flag or action_flag)
    result = get_session().mutate(
        lambda project_doc: clear_widget(
            project_doc,
            widget_id,
            props=clear_props,
            style=clear_style,
            action=action_flag,
            page_id=page_id,
        )
    )
    emit(ctx, ok({"widget": result}), f"已清理 {'/'.join(result['cleared'])}")


@widget.command("order")
@click.argument("widget_id")
@click.option("--front", "front", is_flag=True, default=False, help="置于最上层")
@click.option("--back", "back", is_flag=True, default=False, help="置于最下层")
@click.option("--forward", "forward", is_flag=True, default=False, help="上移一层")
@click.option("--backward", "backward", is_flag=True, default=False, help="下移一层")
@click.option("--z", default=None, type=int, help="直接指定 zIndex")
@click.option("--page", "page_id", default=None)
@guarded
def widget_order(ctx, widget_id, front, back, forward, backward, z, page_id) -> None:
    """显式调整层级，不依赖“后添加的在上面”。"""
    modes = {name: flag for name, flag in zip(ORDER_MODES, (front, back, forward, backward)) if flag}
    if len(modes) > 1:
        raise DocumentError("一次只能指定一种层级调整方式")
    mode = next(iter(modes), None)
    result = get_session().mutate(
        lambda project_doc: order_widget(project_doc, widget_id, mode=mode, z=z, page_id=page_id)
    )
    emit(ctx, ok(result), f"层级顺序：{', '.join(result['stack'])}")


@widget.command("set")
@click.argument("widget_id")
@click.option("--name", default=None)
@click.option("--set", "sets", multiple=True)
@click.option("--style", "styles", multiple=True)
@click.option("--action", "action", default=None, help="动作，none 表示清除")
@click.option("--hidden/--shown", "hidden", default=None, help="隐藏 / 显示控件")
@click.option("--page", "page_id", default=None)
@guarded
def widget_set(ctx, widget_id, name, sets, styles, action, hidden, page_id) -> None:
    props = parse_pairs(sets, "--set")
    style = parse_pairs(styles, "--style")
    warnings: list[str] = []
    parsed_action = UNSET if action is None else parse_action(action)
    result = get_session().mutate(
        lambda project_doc: set_widget(
            project_doc,
            widget_id,
            name=name,
            props=props or None,
            style=style or None,
            action=parsed_action,
            page_id=page_id,
            hidden=hidden,
            warnings=warnings,
        )
    )
    emit(ctx, with_warnings(ok({"widget": result}), warnings), f"已更新 {result['id']}")


@widget.command("move")
@click.argument("widget_id")
@click.option("--x", required=True, type=float)
@click.option("--y", required=True, type=float)
@click.option("--page", "page_id", default=None)
@guarded
def widget_move(ctx, widget_id, x, y, page_id) -> None:
    result = get_session().mutate(lambda project_doc: move_widget(project_doc, widget_id, x, y, page_id=page_id))
    emit(ctx, ok({"widget": result}), f"已移动 {result['id']}")


@widget.command("resize")
@click.argument("widget_id")
@click.option("--width", required=True, type=float)
@click.option("--height", required=True, type=float)
@click.option("--page", "page_id", default=None)
@guarded
def widget_resize(ctx, widget_id, width, height, page_id) -> None:
    result = get_session().mutate(
        lambda project_doc: resize_widget(project_doc, widget_id, width, height, page_id=page_id)
    )
    emit(ctx, ok({"widget": result}), f"已调整 {result['id']}")


@widget.command("remove")
@click.argument("widget_id")
@click.option("--page", "page_id", default=None)
@guarded
def widget_remove(ctx, widget_id, page_id) -> None:
    result = get_session().mutate(lambda project_doc: remove_widget(project_doc, widget_id, page_id=page_id))
    emit(ctx, ok({"widget": result}), f"已删除 {result['id']}")


@widget.command("batch")
@click.option("--file", "path", default="-", help="JSON 文件路径（也接受 @file），默认从 stdin 读")
@click.option("--continue-on-error", is_flag=True, default=False)
@click.option("--prune", "prune", multiple=True, metavar="PREFIX", help="批次后删掉本页同前缀、且本批没写过的旧控件（可重复/逗号）")
@click.option("--quiet", is_flag=True, default=False, help="results 只留 {index, op, id, ok}，不回 props")
@click.option("--page", "page_id", default=None)
@guarded
def widget_batch(ctx, path, continue_on_error, prune, quiet, page_id) -> None:
    """应用一批操作（add/upsert/set/move/resize/remove/clear/order），只读写一次项目。"""
    ops = read_batch_ops(path)
    prefixes = flatten_ids(prune)
    result = get_session().mutate(
        lambda project_doc: apply_batch(
            project_doc,
            ops,
            widget_defaults,
            page_id=page_id,
            continue_on_error=continue_on_error,
            prune=prefixes or None,
            quiet=quiet,
        )
    )
    summary = f"已应用 {result['applied']} 个操作，失败 {result['failed']} 个"
    if result.get("pruned"):
        summary += f"，清理旧控件 {len(result['pruned'])} 个"
    emit(ctx, with_warnings(ok(result), result.get("warnings") or []), summary)


@cli.group(cls=HintedGroup)
def layout() -> None:
    """Alignment and spacing helpers for absolute-positioned widgets."""


@layout.command("align")
@click.option("--mode", type=click.Choice(ALIGN_MODES), default="left")
@click.option("--reference", type=click.Choice(["selection", "page"]), default="selection")
@click.option("--id", "ids", multiple=True, help="控件 id，可重复；省略则整页")
@click.option("--page", "page_id", default=None)
@guarded
def layout_align(ctx, mode, reference, ids, page_id) -> None:
    result = get_session().mutate(
        lambda project_doc: align_widgets(project_doc, list(ids) or None, mode, page_id=page_id, reference=reference)
    )
    emit(ctx, ok(result), f"已对齐 {len(result['moved'])} 个控件")


@layout.command("distribute")
@click.option("--axis", type=click.Choice(["horizontal", "vertical"]), default="horizontal")
@click.option("--gap", default=None, type=float, help="留空表示首尾不动、均分间距")
@click.option("--id", "ids", multiple=True)
@click.option("--page", "page_id", default=None)
@guarded
def layout_distribute(ctx, axis, gap, ids, page_id) -> None:
    result = get_session().mutate(
        lambda project_doc: distribute_widgets(project_doc, list(ids) or None, axis, page_id=page_id, gap=gap)
    )
    emit(ctx, ok(result), f"已分布 {len(result['order'])} 个控件")


@layout.command("grid")
@click.option("--columns", default=2, type=int)
@click.option("--gap", default=24, type=float)
@click.option("--area", default=None, help="x,y,width,height，留空则整页")
@click.option("--id", "ids", multiple=True)
@click.option("--page", "page_id", default=None)
@guarded
def layout_grid(ctx, columns, gap, area, ids, page_id) -> None:
    parsed = None
    if area:
        parts = [part.strip() for part in area.split(",")]
        if len(parts) != 4:
            raise DocumentError("--area 需要 x,y,width,height")
        parsed = {"x": float(parts[0]), "y": float(parts[1]), "width": float(parts[2]), "height": float(parts[3])}
    result = get_session().mutate(
        lambda project_doc: grid_widgets(
            project_doc, list(ids) or None, columns, page_id=page_id, gap=gap, area=parsed
        )
    )
    emit(ctx, ok(result))


@layout.command("duplicate")
@click.option("--count", default=1, type=int)
@click.option("--dx", default=0, type=float)
@click.option("--dy", default=24, type=float)
@click.option("--id", "ids", multiple=True)
@click.option("--page", "page_id", default=None)
@guarded
def layout_duplicate(ctx, count, dx, dy, ids, page_id) -> None:
    result = get_session().mutate(
        lambda project_doc: duplicate_widgets(
            project_doc, list(ids) or None, count=count, dx=dx, dy=dy, page_id=page_id
        )
    )
    emit(ctx, ok(result), f"已复制 {len(result['created'])} 个控件")


@layout.command("stack")
@click.option("--axis", type=click.Choice(["horizontal", "vertical"]), default="vertical")
@click.option("--gap", default=0, type=float)
@click.option("--id", "ids", multiple=True)
@click.option("--page", "page_id", default=None)
@guarded
def layout_stack(ctx, axis, gap, ids, page_id) -> None:
    result = get_session().mutate(
        lambda project_doc: stack_widgets(project_doc, list(ids) or None, axis, gap=gap, page_id=page_id)
    )
    emit(ctx, ok(result), f"已堆叠 {len(result['order'])} 个控件")


@cli.command("validate")
@click.option("--overlap", is_flag=True, default=False, help="同时检查内容控件重叠")
@click.option("--ignore-containers", is_flag=True, default=False, help="重叠检查跳过 card/container/dialog 等容器控件")
@click.option("--no-container-aware", "container_aware", is_flag=True, default=True, flag_value=False, help="容器包住子元素也算重叠")
@click.option("--allow-layer", "allow_layer", is_flag=True, default=False, help="放行刻意分层：交互控件叠在 table/card/container/html 上且 zIndex 有差")
@click.option("--ignore-widget", "ignore_widgets", multiple=True, metavar="ID", help="重叠检查跳过该控件，可重复")
@click.option("--render", is_flag=True, default=False, help="再用无头浏览器探针实测真实溢出（需本机 Chrome/Edge）")
@click.option("--browser", default=None, help="--render 用的无头浏览器路径，默认自动探测")
@click.option("--timeout", default=60.0, type=float, help="--render 每页探针超时（秒）")
@click.option("--page", "pages", multiple=True, metavar="PAGE", help="只校验指定页（id 或名称，可重复或逗号分隔）")
@click.option("--concurrency", default=2, type=int, show_default=True, help="--render 并发页数")
@click.option("--fail-on", "fail_on", type=click.Choice(["error", "warning"]), default=None, help="命中即先输出报告再退出码 1")
@guarded
def validate_cmd(
    ctx,
    overlap: bool,
    ignore_containers: bool,
    container_aware: bool,
    allow_layer: bool,
    ignore_widgets: tuple[str, ...],
    render: bool,
    browser: str | None,
    timeout: float,
    pages: tuple[str, ...],
    concurrency: int,
    fail_on: str | None,
) -> None:
    """Report geometry, table, copy, action, severity and (with --render) real overflow."""
    project_doc = get_session().require_project()
    selected_pages = [resolve_page_id(project_doc, value) for value in flatten_ids(pages)]
    report = validate_design(
        project_doc,
        overlap=overlap,
        container_aware=container_aware,
        ignore_containers=ignore_containers,
        allow_layer=allow_layer,
        ignore_widgets=list(ignore_widgets),
    )
    if selected_pages:
        wanted = set(selected_pages)
        report["issues"] = [issue for issue in report.get("issues") or [] if issue.get("pageId") in wanted]
        recount_issues(report)
    overflow_count = 0
    if render:
        result = validate_render(
            project_doc,
            browser=browser,
            timeout=timeout,
            page_ids=selected_pages or None,
            concurrency=concurrency,
        )
        names = {page.get("id"): page.get("name") for page in project_doc.get("pages") or []}
        overflows = []
        for item in result.get("overflows") or []:
            detail = ""
            cells = item.get("cells") or []
            if cells and isinstance(cells[0], dict):
                worst = cells[0]
                row_index = int(worst.get("row") or 0)
                where = "表头" if row_index < 0 else f"第 {row_index + 1} 行"
                detail = f"；最宽单元格在{where}第 {int(worst.get('col') or 0) + 1} 列（+{worst.get('dx')}px）"
            overflows.append(
                {
                    "page": names.get(item.get("pageId")),
                    "pageId": item.get("pageId"),
                    "widgetId": item.get("widgetId"),
                    "code": "render_overflow",
                    "severity": "error",
                    "message": f"实测内容溢出：高 {item.get('dy')}px、宽 {item.get('dx')}px"
                    f"（scrollHeight/scrollWidth 超出容器）{detail}",
                }
            )
        overflow_count = len(overflows)
        report["issues"] = list(report.get("issues") or []) + overflows
        recount_issues(report)
        report["render"] = {
            "ok": result.get("ok", not overflows),
            "overflowCount": overflow_count,
            "method": result.get("method"),
            "warning": result.get("warning"),
            "overflows": overflows,
            "pages": result.get("pages"),
            "concurrency": result.get("concurrency"),
            "failures": result.get("failures") or [],
        }
    if report["ok"]:
        summary = "校验通过" if not report["warningCount"] else f"校验通过（{report['warningCount']} 个警告）"
    else:
        summary = f"{report['errorCount']} 个错误、{report['warningCount']} 个警告"
    if report.get("ignoredOverlaps"):
        summary += f"（忽略 {report['ignoredOverlaps']} 条容器包含/刻意分层）"
    if render:
        summary += f"；实测溢出 {overflow_count} 处"
        if result.get("failures"):
            summary += f"（{len(result['failures'])} 页探针失败）"
    emit(ctx, ok(report), summary)
    hit = report["errorCount"] > 0 if fail_on == "error" else report["issueCount"] > 0
    if fail_on and hit:
        raise SystemExit(1)


@cli.group(cls=HintedGroup)
def scaffold() -> None:
    """Page skeletons and reusable blocks."""


@scaffold.command("admin")
@click.option("--name", default="首页")
@click.option("--nav", default="项目集,服务器,JDK,Maven", help="逗号分隔的侧栏导航")
@click.option("--active", default=None)
@click.option("--brand", default=None, help="侧栏品牌，默认使用项目名")
@click.option("--subtitle", default="BUILD · DEPLOY · MANAGE")
@click.option("--sidebar", default=224, type=int)
@click.option("--topbar", default=72, type=int)
@click.option("--nav-goto", "nav_goto", default=None, metavar="LABEL=PAGE", help="导航跳转：项目集=page_x,服务器=page_y（页面 id 或名称）")
@click.option("--nav-icon", "nav_icons", multiple=True, metavar="[NAME|label=Icon]", help="导航图标：不带值用 Menu，可 label=Icon，可重复")
@click.option("--breadcrumb", default=None, metavar="TEXT", help="顶栏左侧面包屑")
@click.option("--user", default=None, metavar="NAME", help="顶栏右侧用户名（带头像圆点）")
@click.option("--version", default=None, metavar="TEXT", help="侧栏底部版本号小字")
@guarded
def scaffold_admin_cmd(
    ctx, name, nav, active, brand, subtitle, sidebar, topbar, nav_goto, nav_icons, breadcrumb, user, version
) -> None:
    items = [item.strip() for item in nav.split(",") if item.strip()]
    goto_map = parse_map_spec(nav_goto, "--nav-goto")
    icons_arg = parse_nav_icons(nav_icons, items)
    result = get_session().mutate(
        lambda project_doc: scaffold_admin(
            project_doc,
            name=name,
            nav=items,
            active=active,
            brand=brand,
            subtitle=subtitle,
            sidebar=sidebar,
            topbar=topbar,
            nav_goto=goto_map or None,
            nav_icons=icons_arg,
            breadcrumb=breadcrumb,
            user=user,
            version=version,
        )
    )
    warnings = result.get("warnings") or []
    payload = with_warnings(ok(result), warnings)
    emit(
        ctx,
        payload,
        f"已创建 {result['pageName']}，内容区 {result['content']}，导航 {len(result.get('navItems') or [])} 项"
        + (f"\n⚠ {'; '.join(warnings)}" if warnings else ""),
    )


@scaffold.command("stats")
@click.option("--x", default=256, type=float)
@click.option("--y", default=184, type=float)
@click.option("--width", default=1136, type=float)
@click.option("--count", default=4, type=int)
@click.option("--label", "labels", multiple=True)
@click.option("--value", "values", multiple=True)
@click.option("--note", "notes", multiple=True, help="指标卡副文本（卡内数值下方 12px），与 --label 一一对应")
@click.option("--page", "page_id", default=None)
@guarded
def scaffold_stats_cmd(ctx, x, y, width, count, labels, values, notes, page_id) -> None:
    result = get_session().mutate(
        lambda project_doc: add_stats(
            project_doc,
            x=x,
            y=y,
            width=width,
            count=count,
            labels=list(labels),
            values=list(values),
            notes=list(notes),
            page_id=page_id,
        )
    )
    emit(ctx, ok(result))


@scaffold.command("table")
@click.option("--x", default=256, type=float)
@click.option("--y", default=416, type=float)
@click.option("--width", default=1136, type=float)
@click.option("--title", default="数据列表")
@click.option("--subtitle", default="")
@click.option("--columns", required=True, help="逗号分隔的列名")
@click.option("--row", "rows", multiple=True, help="用 | 分隔的一行，可重复")
@click.option("--row-json", "row_json", multiple=True, metavar="JSON|@FILE", help="JSON 行数据：[[…],[…]] 整表或 [… ] 单行，单元格可为 {text,color,…}，可重复")
@click.option("--row-actions", "row_actions", multiple=True, metavar="TEXT=ACTION,…", help="行尾操作列：编辑=goto:page_x,删除")
@click.option("--column-width", "column_widths", multiple=True, type=float, help="px 列宽，可重复")
@click.option("--row-height", default=44, type=int)
@click.option(
    "--variant",
    type=click.Choice(["bordered", "plain", "zebra"]),
    default=None,
    help="表格描边方式：bordered 全描边（默认）、plain 只留行分隔线、zebra 斑马纹",
)
@click.option("--no-filters", is_flag=True, default=False)
@click.option("--no-pagination", is_flag=True, default=False)
@click.option("--page", "page_id", default=None)
@guarded
def scaffold_table_cmd(
    ctx, x, y, width, title, subtitle, columns, rows, row_json, row_actions, column_widths, row_height, variant, no_filters, no_pagination, page_id
) -> None:
    parsed_rows: list[list[Any]] = [
        [cell.strip() for cell in row.split("|")] for row in rows
    ] + parse_row_json(row_json)
    parsed_columns = [column.strip() for column in columns.split(",") if column.strip()]
    result = get_session().mutate(
        lambda project_doc: add_table_block(
            project_doc,
            x=x,
            y=y,
            width=width,
            title=title,
            subtitle=subtitle,
            columns=parsed_columns,
            rows=parsed_rows,
            column_widths=list(column_widths) or None,
            row_height=row_height,
            with_filters=not no_filters,
            with_pagination=not no_pagination,
            row_actions=parse_row_actions(row_actions),
            variant=variant,
            page_id=page_id,
        )
    )
    emit(ctx, ok(result))


@scaffold.command("form")
@click.option("--x", default=256, type=float)
@click.option("--y", default=252, type=float)
@click.option("--width", default=1136, type=float)
@click.option("--title", default="基本信息")
@click.option("--columns", default=3, type=int)
@click.option(
    "--field",
    "fields",
    multiple=True,
    metavar="SPEC",
    help="label|kind|value|opt1,opt2|span=3|state=error|help=…|error=…|placeholder=…|required",
)
@click.option("--page", "page_id", default=None)
@guarded
def scaffold_form_cmd(ctx, x, y, width, title, columns, fields, page_id) -> None:
    parsed = [parse_field_spec(spec) for spec in fields]
    result = get_session().mutate(
        lambda project_doc: add_form_block(
            project_doc, x=x, y=y, width=width, title=title, fields=parsed, columns=columns, page_id=page_id
        )
    )
    emit(ctx, ok(result))


@scaffold.command("state")
@click.option("--kind", type=click.Choice(["empty", "loading", "error"]), default="empty", help="页面级状态：空列表/加载中/失败")
@click.option("--title", default=None)
@click.option("--description", default=None)
@click.option("--action-text", "action_text", default=None, help="主按钮文案（留空则不画按钮）")
@click.option("--x", default=0, type=float)
@click.option("--y", default=0, type=float)
@click.option("--width", default=560, type=float)
@click.option("--height", default=320, type=float)
@click.option("--page", "page_id", default=None)
@guarded
def scaffold_state_cmd(ctx, kind, title, description, action_text, x, y, width, height, page_id) -> None:
    """空态/载入/失败占位块：居中图标 + 标题 + 说明 + 可选主按钮。"""
    result = get_session().mutate(
        lambda project_doc: add_state_block(
            project_doc,
            kind=kind,
            x=x,
            y=y,
            width=width,
            height=height,
            title=title,
            description=description,
            action_text=action_text,
            page_id=page_id,
        )
    )
    emit(ctx, ok(result), f"已添加 {kind} 状态块（{result.get('blockHeight')}px）")


@scaffold.command("modal")
@click.option("--title", default="确认操作")
@click.option("--text", "text_", default="这个操作会立即生效，确定继续吗？")
@click.option("--confirm-text", "confirm_text", default="确定")
@click.option("--cancel-text", "cancel_text", default="取消")
@click.option("--width", default=480, type=float)
@click.option("--height", default=None, type=float, help="面板高度，缺省按文案自动计算")
@click.option("--page", "page_id", default=None)
@guarded
def scaffold_modal_cmd(ctx, title, text_, confirm_text, cancel_text, width, height, page_id) -> None:
    """确认弹层：遮罩 + 面板 + 标题/正文 + 取消/确定，默认全部隐藏。

    返回 triggerAction（toggle:id1,id2,…），把它写给触发按钮的 --action；
    关闭按钮已自动绑定同一个多目标 toggle。
    """
    result = get_session().mutate(
        lambda project_doc: add_modal(
            project_doc,
            title=title,
            text=text_,
            confirm_text=confirm_text,
            cancel_text=cancel_text,
            width=width,
            height=height,
            page_id=page_id,
        )
    )
    emit(
        ctx,
        ok(result),
        f"已添加确认弹层（{len(result['widgetIds'])} 个控件，默认隐藏）\n"
        f"触发按钮：--action {result['triggerAction']}",
    )


@scaffold.command("field", context_settings={"help_option_names": ["-h"]})
@click.option("--label", default=None, metavar="TEXT", help="字段名（必填；label 后自动加 * 表示必填项）")
@click.option("--kind", default="input", help="input/select/textarea/number …")
@click.option("--value", default="")
@click.option("--options", "options", default=None, help="逗号分隔的选项（select 用）")
@click.option("--span", default=1, type=int, help="需与 scaffold form 的 --columns 配合，1-4")
@click.option("--state", default="default", help="default/error/success/disabled/readonly")
@click.option(
    "--help",
    "help_text",
    default=None,
    is_flag=False,
    flag_value=FIELD_HELP_FLAG,
    help="控件下方帮助文案；不带值时显示本命令帮助（也可用 -h）",
)
@click.option("--error", "error_text", default=None, help="错误文案（state=error 时优先）")
@click.option("--required", is_flag=True, default=False, help="label 后加 *")
@click.option("--placeholder", default=None)
@click.option("--x", default=0, type=float)
@click.option("--y", default=0, type=float)
@click.option("--width", default=560, type=float)
@click.option("--page", "page_id", default=None)
@guarded
def scaffold_field_cmd(
    ctx, label, kind, value, options, span, state, help_text, error_text, required, placeholder, x, y, width, page_id
) -> None:
    """单个 label + 控件 + 提示文案（不进 form 卡片时用）。"""
    if help_text == FIELD_HELP_FLAG:
        click.echo(ctx.get_help())
        return
    if not label:
        raise DocumentError("scaffold field 需要 --label TEXT")
    option_list = [option.strip() for option in options.split(",") if option.strip()] if options else None
    result = get_session().mutate(
        lambda project_doc: add_field(
            project_doc,
            x=x,
            y=y,
            width=width,
            label=label,
            kind=kind,
            value=value,
            options=option_list,
            required=required,
            span=span,
            state=state,
            help=help_text,
            error=error_text,
            placeholder=placeholder,
            page_id=page_id,
        )
    )
    emit(ctx, ok(result), f"已添加字段 {label}（{result['fieldWidgetId']}）")


@cli.group(cls=HintedGroup)
def export() -> None:
    """Export using the editor renderer."""


def export_options(no_outline: bool, no_title: bool, no_fit: bool, presentation: bool) -> dict[str, Any]:
    return {
        "showOutline": not (no_outline or presentation),
        "showPageTitle": not (no_title or presentation),
        "fit": not (no_fit or presentation),
    }


def _child_env() -> dict[str, str]:
    """``serve --detach`` 子进程不管父进程从哪个目录启动都能 import 本包。"""
    env = dict(os.environ)
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    existing = env.get("PYTHONPATH")
    env["PYTHONPATH"] = root + ((os.pathsep + existing) if existing else "")
    return env


@export.command("html")
@click.argument("output_path")
@click.option("--overwrite", is_flag=True, default=False)
@click.option("--landing", "landing", default=None, metavar="PAGE_ID", help="首屏落地页（hash 优先于它，它优先于首页）")
@click.option("--no-outline", is_flag=True, default=False, help="不渲染左侧 260px 目录树")
@click.option("--no-title", is_flag=True, default=False, help="不渲染页标题")
@click.option("--no-fit", is_flag=True, default=False, help="窄视口不自动缩放（1:1 画布）")
@click.option("--presentation", is_flag=True, default=False, help="演示模式：无目录树/无页标题/不缩放")
@guarded
def export_html_cmd(
    ctx, output_path: str, overwrite: bool, landing: str | None, no_outline: bool, no_title: bool, no_fit: bool, presentation: bool
) -> None:
    options = export_options(no_outline, no_title, no_fit, presentation)
    if landing is not None:
        target = landing.strip()
        if not target:
            raise DocumentError("--landing 需要一个页面 id")
        options["landingPageId"] = target
    result = export_html(get_session().require_project(), output_path, overwrite=overwrite, options=options)
    emit(
        ctx,
        ok({**result, "landing": options.get("landingPageId")}),
        f"已导出 {result['output']} ({result['bytes']} bytes)"
        + (f"，落地页 {options['landingPageId']}" if options.get("landingPageId") else ""),
    )


@export.command("png")
@click.argument("output_path")
@click.option("--overwrite", is_flag=True, default=False)
@click.option("--browser", default=None, help="无头浏览器路径，默认自动探测 Chrome/Edge/Chromium")
@click.option("--scale", default=1.0, type=float, help="像素密度，2 表示 @2x")
@click.option("--timeout", default=60.0, type=float, help="单页截图超时（秒）")
@click.option("--only", "only_ids", multiple=True, metavar="PAGE_ID", help="只导出这些页面，可重复或逗号分隔（迭代时只重截改动页）")
@click.option("--pages", "pages", default=None, metavar="A,B", help="--only 的逗号写法")
@click.option("--no-outline", is_flag=True, default=False, help="整站 index.html 不带目录树")
@click.option("--no-title", is_flag=True, default=False, help="整站 index.html 不带页标题")
@click.option("--no-fit", is_flag=True, default=False, help="整站 index.html 不自动缩放")
@click.option("--presentation", is_flag=True, default=False, help="整站 index.html 用演示模式")
@guarded
def export_png_cmd(
    ctx,
    output_path: str,
    overwrite: bool,
    browser: str | None,
    scale: float,
    timeout: float,
    only_ids: tuple[str, ...],
    pages: str | None,
    no_outline: bool,
    no_title: bool,
    no_fit: bool,
    presentation: bool,
) -> None:
    """每页截图并打包 zip（镜像页面目录树：folder 成目录、page 成子目录）。"""
    selected = flatten_ids([*only_ids, pages])
    if (only_ids or pages) and not selected:
        raise DocumentError("--only/--pages 需要至少一个页面 id")
    result = export_png_zip(
        get_session().require_project(),
        output_path,
        overwrite=overwrite,
        browser=browser,
        scale=scale,
        timeout=timeout,
        options=export_options(no_outline, no_title, no_fit, presentation),
        only=selected or None,
    )
    emit(
        ctx,
        ok(result),
        f"已导出 {result['output']} ({result['bytes']} bytes)，{len(result['pages'])} 页 PNG"
        + ("（仅 " + "、".join(str(page["pageName"]) for page in result["pages"]) + "）" if selected else ""),
    )


@cli.command("render")
@click.option("--page", "pages", multiple=True, metavar="PAGE_ID|NAME", help="要截图的页面，可重复")
@click.option("--pages", "pages_csv", default=None, metavar="A,B", help="逗号分隔的多个页面（一次截图多页）")
@click.option("-o", "--output", "output_path", required=True, metavar="PATH.png|DIR",
              help="单页输出 PNG；多页时作为输出目录")
@click.option("--overwrite", is_flag=True, default=False)
@click.option("--browser", default=None, help="无头浏览器路径，默认自动探测")
@click.option("--scale", default=1.0, type=float, help="像素密度，2 表示 @2x")
@click.option("--timeout", default=60.0, type=float, help="截图超时（秒）")
@guarded
def render_cmd(
    ctx,
    pages: tuple[str, ...],
    pages_csv: str | None,
    output_path: str,
    overwrite: bool,
    browser: str | None,
    scale: float,
    timeout: float,
) -> None:
    """单页快速截图；多页时一次产出整个目录（每页仍是一个浏览器进程）。"""
    targets = [item.strip() for item in pages if item and item.strip()]
    if pages_csv:
        targets += [item.strip() for item in pages_csv.split(",") if item.strip()]
    if not targets:
        raise DocumentError("需要 --page（可重复）或 --pages a,b 指定页面")
    project = get_session().require_project()
    resolved: list[dict[str, Any]] = []
    for reference in targets:
        page = find_page(project, resolve_page_id(project, reference))
        if not page:
            raise DocumentError(f"页面不存在：{reference}")
        resolved.append(page)
    # -o 是已有目录 / 以分隔符结尾 / 多页 → 目录输出；否则保持单文件语义。
    as_directory = (
        len(resolved) > 1 or os.path.isdir(output_path) or output_path.endswith(os.sep)
    )
    if not as_directory:
        result = export_png_page(
            project, resolved[0]["id"], output_path, overwrite=overwrite,
            browser=browser, scale=scale, timeout=timeout,
        )
        emit(
            ctx,
            ok(result),
            f"已截图 {result['pageName']}（{result['width']}×{result['height']} @{result['scale']}x）→ {result['output']}",
        )
        return

    output_dir = os.path.abspath(output_path)
    os.makedirs(output_dir, exist_ok=True)
    results: list[dict[str, Any]] = []
    used: dict[str, int] = {}
    for page in resolved:
        base = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", str(page.get("name") or "page")).strip() or "page"
        used[base] = used.get(base, 0) + 1
        filename = f"{base}.png" if used[base] == 1 else f"{base}-{used[base]}.png"
        results.append(
            export_png_page(
                project,
                page["id"],
                os.path.join(output_dir, filename),
                overwrite=overwrite,
                browser=browser,
                scale=scale,
                timeout=timeout,
            )
        )
    emit(
        ctx,
        ok({"outputs": results, "count": len(results), "directory": output_dir}),
        f"已截图 {len(results)} 页 → {output_dir}",
    )


@cli.command("serve")
@click.option("--port", default=3848, type=int)
@click.option("--host", default="127.0.0.1")
@click.option("--no-outline", is_flag=True, default=False, help="预览不带目录树")
@click.option("--no-title", is_flag=True, default=False, help="预览不带页标题")
@click.option("--no-fit", is_flag=True, default=False, help="预览不自动缩放")
@click.option("--presentation", is_flag=True, default=False, help="演示模式预览")
@click.option("--detach", is_flag=True, default=False, help="后台起子进程后立即返回 url/pid，不阻塞终端")
@click.option("--pid-file", "pid_file", default=None, metavar="PATH", help="pid 写入路径，默认 <预览目录>/serve.pid")
@click.option("--log", "log_path", default=None, metavar="PATH", help="子进程日志路径，默认 <预览目录>/serve.log")
@click.option("--directory", "directory", default=None, hidden=True, metavar="PATH", help="（内部）直接服务已有目录，不重新导出")
@guarded
def serve_cmd(
    ctx,
    port: int,
    host: str,
    no_outline: bool,
    no_title: bool,
    no_fit: bool,
    presentation: bool,
    detach: bool,
    pid_file: str | None,
    log_path: str | None,
    directory: str | None,
) -> None:
    """导出到临时目录并用本地 HTTP 预览（前台阻塞；--detach 后台运行）。"""
    if directory:
        directory = os.path.abspath(directory)
    else:
        project_doc = get_session().require_project()
        directory = tempfile.mkdtemp(prefix="prototype-preview-")
        target = os.path.join(directory, "index.html")
        export_html(project_doc, target, overwrite=True, options=export_options(no_outline, no_title, no_fit, presentation))
    url = f"http://{host}:{port}/index.html"
    if detach:
        pid_path = os.path.abspath(pid_file) if pid_file else os.path.join(directory, "serve.pid")
        log = os.path.abspath(log_path) if log_path else os.path.join(directory, "serve.log")
        for path in (pid_path, log):
            parent = os.path.dirname(path)
            if parent:
                os.makedirs(parent, exist_ok=True)
        command = [
            sys.executable,
            "-m",
            "cli_anything.prototype_design",
            "--json",
            "serve",
            "--host",
            host,
            "--port",
            str(port),
            "--directory",
            directory,
        ]
        with open(log, "wb") as handle:
            process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=handle,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                env=_child_env(),
            )
        Path(pid_path).write_text(f"{process.pid}\n", encoding="utf-8")
        payload = ok({"url": url, "pid": process.pid, "pidFile": pid_path, "log": log, "directory": directory})
        emit(ctx, payload, f"预览已在后台启动：{url}（pid {process.pid}，日志 {log}）")
        return
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=directory)
    try:
        httpd = http.server.ThreadingHTTPServer((host, port), handler)
    except OSError as exc:
        raise DocumentError(f"无法监听 {host}:{port}（{exc}）") from exc
    with httpd:
        emit(ctx, ok({"url": url, "directory": directory}), f"预览：{url}（Ctrl+C 结束）")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass


@cli.command("undo")
@guarded
def undo_cmd(ctx) -> None:
    result = get_session().undo()
    emit(ctx, ok(result), "已撤销")


@cli.command("redo")
@guarded
def redo_cmd(ctx) -> None:
    result = get_session().redo()
    emit(ctx, ok(result), "已重做")


@cli.command("status")
@guarded
def status_cmd(ctx) -> None:
    emit(ctx, ok(get_session().status()))

@cli.command("repl")
@click.pass_context
def repl(ctx: click.Context) -> None:
    """Interactive session. Default when no subcommand is given."""
    set_repl_mode(True)
    skin = ReplSkin("prototype_design", version=__version__)
    if not ctx.obj.get("json"):
        skin.print_banner()
    prompt_session = skin.create_prompt_session()
    while True:
        sess = get_session()
        name = sess.project["name"] if sess.has_project() else ""
        try:
            line = skin.get_input(prompt_session, project_name=name, modified=sess._modified)
        except (EOFError, KeyboardInterrupt):
            skin.print_goodbye()
            return
        if not line:
            continue
        if line in {"quit", "exit"}:
            skin.print_goodbye()
            return
        if line in {"help", "?"}:
            skin.help(REPL_COMMANDS)
            continue
        try:
            args = shlex.split(line)
        except ValueError as exc:
            skin.error(str(exc))
            continue
        try:
            cli.main(args, standalone_mode=False, obj=ctx.obj)
        except SystemExit as exc:
            if exc.code not in (0, None):
                continue
        except click.ClickException as exc:
            skin.error(exc.format_message())
        except DocumentError as exc:
            skin.error(str(exc))


def main() -> None:
    cli(obj={})


if __name__ == "__main__":
    main()
