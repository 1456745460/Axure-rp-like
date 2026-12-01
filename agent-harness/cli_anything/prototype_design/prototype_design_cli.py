"""cli-anything-prototype-design — one-shot commands and a default REPL."""

from __future__ import annotations

import functools
import http.server
import json
import os
import shlex
import sys
import tempfile
from pathlib import Path

import click

from cli_anything.prototype_design import __version__
from cli_anything.prototype_design.core.actions import parse_action
from cli_anything.prototype_design.core.export import export_html, export_png_zip
from cli_anything.prototype_design.core.project import (
    DocumentError,
    add_folder,
    add_page,
    clear_page,
    create_project,
    delete_node,
    delete_page,
    duplicate_page,
    list_pages,
    list_tree,
    move_node,
    project_info,
    rename_node,
    rename_page,
    resize_page,
    save_project,
    page_detail,
    switch_page,
)
from cli_anything.prototype_design.core.session import (
    get_session,
    in_repl,
    set_repl_mode,
)
from cli_anything.prototype_design.core.widgets import (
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
    add_form_block,
    add_stats,
    add_table_block,
    scaffold_admin,
)
from cli_anything.prototype_design.core.style import style_hints
from cli_anything.prototype_design.core.validate import validate_design
from cli_anything.prototype_design.utils.node_backend import (
    widget_defaults,
    widget_icons,
    widget_types,
    widget_types_full,
)
from cli_anything.prototype_design.utils.repl_skin import ReplSkin

REPL_COMMANDS = {
    "project new -o PATH [--blank]": "新建项目 JSON",
    "project open PATH": "打开项目 JSON 或导出的 HTML",
    "project save": "保存项目和撤销历史",
    "project info": "查看项目摘要",
    "page list / add / duplicate / resize / delete / rename / switch": "页面",
    "tree list / add-folder / rename / move / delete": "目录树",
    "widget types / icons / styles / list / add / set / move / resize / order / remove": "控件",
    "export html PATH / export png PATH.zip": "导出离线 HTML 或 PNG 压缩包",
    "undo / redo / status": "撤销与会话",
    "help / quit": "帮助和退出",
}

GLOBAL_OPTIONS = ("--json", "--project", "--dry-run", "--strict-project")


def _position_hint(ctx: click.Context, exc: click.NoSuchOption) -> click.UsageError | None:
    name = getattr(exc, "option_name", "")
    if name not in GLOBAL_OPTIONS:
        return None
    return click.UsageError(
        f"{exc.format_message()}\n提示：{name} 是全局选项，可放在子命令之前，或写在子命令之后"
        f"（子命令后只支持 --project/--json/--dry-run）。"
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
    sess.set_project(created, output_path, reset_history=True)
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
@guarded
def widget_list(ctx, page_id: str | None) -> None:
    items = list_widgets(get_session().require_project(), page_id)
    emit(ctx, ok({"widgets": items}))


@widget.command("add")
@click.argument("widget_type")
@click.option("--x", default=0, type=float)
@click.option("--y", default=0, type=float)
@click.option("--width", default=None, type=float, help="直接指定宽度，免去二次 resize")
@click.option("--height", default=None, type=float, help="直接指定高度，免去二次 resize")
@click.option("--id", "widget_id", default=None, help="指定稳定 id（脚本重跑时便于 upsert）")
@click.option("--centered", is_flag=True, default=False)
@click.option("--set", "sets", multiple=True, help="prop key=value")
@click.option("--style", "styles", multiple=True, help="任意 CSS key=value")
@click.option("--action", "action", default=None, help="goto:PAGE_ID / toggle:WIDGET_ID / back / url:https://…")
@click.option("--page", "page_id", default=None)
@guarded
def widget_add(ctx, widget_type, x, y, width, height, widget_id, centered, sets, styles, action, page_id) -> None:
    defaults = widget_defaults(widget_type)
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
            warnings=warnings,
        )
    )
    emit(
        ctx,
        with_warnings(ok({"widget": result}), warnings),
        f"已添加 {result['type']} {result['id']}"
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
@click.option("--x", default=0, type=float)
@click.option("--y", default=0, type=float)
@click.option("--width", default=None, type=float)
@click.option("--height", default=None, type=float)
@click.option("--set", "sets", multiple=True)
@click.option("--style", "styles", multiple=True)
@click.option("--action", "action", default=None)
@click.option("--replace", is_flag=True, default=False, help="丢弃本次未提到的旧 props/style（先重置为组件默认）")
@click.option("--page", "page_id", default=None)
@guarded
def widget_upsert(ctx, widget_type, widget_id, x, y, width, height, sets, styles, action, replace, page_id) -> None:
    defaults = widget_defaults(widget_type)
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
            warnings=warnings,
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
@click.option("--page", "page_id", default=None)
@guarded
def widget_set(ctx, widget_id, name, sets, styles, action, page_id) -> None:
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
@click.option("--file", "path", default="-", help="JSON 文件路径，默认从 stdin 读")
@click.option("--continue-on-error", is_flag=True, default=False)
@click.option("--page", "page_id", default=None)
@guarded
def widget_batch(ctx, path, continue_on_error, page_id) -> None:
    """应用一批操作（add/upsert/set/move/resize/remove/clear/order），只读写一次项目。"""
    if path in ("-", "", None):
        raw = sys.stdin.read()
    else:
        try:
            raw = Path(path).read_text(encoding="utf-8")
        except OSError as exc:
            raise DocumentError(f"无法读取批量文件：{path}（{exc}）") from exc
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise DocumentError(f"批量内容不是合法 JSON：{exc}") from exc
    ops = payload.get("ops") if isinstance(payload, dict) else payload
    result = get_session().mutate(
        lambda project_doc: apply_batch(
            project_doc,
            ops,
            widget_defaults,
            page_id=page_id,
            continue_on_error=continue_on_error,
        )
    )
    emit(ctx, with_warnings(ok(result), result.get("warnings") or []), f"已应用 {result['applied']} 个操作，失败 {result['failed']} 个")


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
@guarded
def validate_cmd(ctx, overlap: bool, ignore_containers: bool, container_aware: bool) -> None:
    report = validate_design(
        get_session().require_project(),
        overlap=overlap,
        container_aware=container_aware,
        ignore_containers=ignore_containers,
    )
    summary = "校验通过" if report["ok"] else f"{report['issueCount']} 个问题"
    if overlap and report.get("ignoredOverlaps"):
        summary += f"（忽略 {report['ignoredOverlaps']} 条容器包含关系）"
    emit(ctx, ok(report), summary)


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
@guarded
def scaffold_admin_cmd(ctx, name, nav, active, brand, subtitle, sidebar, topbar) -> None:
    items = [item.strip() for item in nav.split(",") if item.strip()]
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
        )
    )
    emit(ctx, ok(result), f"已创建 {result['pageName']}，内容区 {result['content']}")


@scaffold.command("stats")
@click.option("--x", default=256, type=float)
@click.option("--y", default=184, type=float)
@click.option("--width", default=1136, type=float)
@click.option("--count", default=4, type=int)
@click.option("--label", "labels", multiple=True)
@click.option("--value", "values", multiple=True)
@click.option("--page", "page_id", default=None)
@guarded
def scaffold_stats_cmd(ctx, x, y, width, count, labels, values, page_id) -> None:
    result = get_session().mutate(
        lambda project_doc: add_stats(
            project_doc,
            x=x,
            y=y,
            width=width,
            count=count,
            labels=list(labels),
            values=list(values),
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
@click.option("--column-width", "column_widths", multiple=True, type=float, help="px 列宽，可重复")
@click.option("--row-height", default=44, type=int)
@click.option("--no-filters", is_flag=True, default=False)
@click.option("--no-pagination", is_flag=True, default=False)
@click.option("--page", "page_id", default=None)
@guarded
def scaffold_table_cmd(ctx, x, y, width, title, subtitle, columns, rows, column_widths, row_height, no_filters, no_pagination, page_id) -> None:
    parsed_rows = [[cell.strip() for cell in row.split("|")] for row in rows]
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
@click.option("--field", "fields", multiple=True, help="label|kind|value|opt1,opt2")
@click.option("--page", "page_id", default=None)
@guarded
def scaffold_form_cmd(ctx, x, y, width, title, columns, fields, page_id) -> None:
    parsed = []
    for spec in fields:
        parts = spec.split("|")
        options = [option.strip() for option in parts[3].split(",")] if len(parts) > 3 and parts[3].strip() else None
        parsed.append(
            {
                "label": parts[0],
                "kind": parts[1] if len(parts) > 1 and parts[1].strip() else "input",
                "value": parts[2] if len(parts) > 2 else "",
                "options": options,
            }
        )
    result = get_session().mutate(
        lambda project_doc: add_form_block(
            project_doc, x=x, y=y, width=width, title=title, fields=parsed, columns=columns, page_id=page_id
        )
    )
    emit(ctx, ok(result))


@cli.group(cls=HintedGroup)
def export() -> None:
    """Export using the editor renderer."""


def export_options(no_outline: bool, no_title: bool, no_fit: bool, presentation: bool) -> dict[str, bool]:
    return {
        "showOutline": not (no_outline or presentation),
        "showPageTitle": not (no_title or presentation),
        "fit": not (no_fit or presentation),
    }


@export.command("html")
@click.argument("output_path")
@click.option("--overwrite", is_flag=True, default=False)
@click.option("--no-outline", is_flag=True, default=False, help="不渲染左侧 260px 目录树")
@click.option("--no-title", is_flag=True, default=False, help="不渲染页标题")
@click.option("--no-fit", is_flag=True, default=False, help="窄视口不自动缩放（1:1 画布）")
@click.option("--presentation", is_flag=True, default=False, help="演示模式：无目录树/无页标题/不缩放")
@guarded
def export_html_cmd(ctx, output_path: str, overwrite: bool, no_outline: bool, no_title: bool, no_fit: bool, presentation: bool) -> None:
    options = export_options(no_outline, no_title, no_fit, presentation)
    result = export_html(get_session().require_project(), output_path, overwrite=overwrite, options=options)
    emit(ctx, ok(result), f"已导出 {result['output']} ({result['bytes']} bytes)")


@export.command("png")
@click.argument("output_path")
@click.option("--overwrite", is_flag=True, default=False)
@click.option("--browser", default=None, help="无头浏览器路径，默认自动探测 Chrome/Edge/Chromium")
@click.option("--scale", default=1.0, type=float, help="像素密度，2 表示 @2x")
@click.option("--timeout", default=60.0, type=float, help="单页截图超时（秒）")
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
    no_outline: bool,
    no_title: bool,
    no_fit: bool,
    presentation: bool,
) -> None:
    """每页截图并打包 zip（镜像页面目录树：folder 成目录、page 成子目录）。"""
    result = export_png_zip(
        get_session().require_project(),
        output_path,
        overwrite=overwrite,
        browser=browser,
        scale=scale,
        timeout=timeout,
        options=export_options(no_outline, no_title, no_fit, presentation),
    )
    emit(
        ctx,
        ok(result),
        f"已导出 {result['output']} ({result['bytes']} bytes)，{len(result['pages'])} 页 PNG",
    )


@cli.command("serve")
@click.option("--port", default=3848, type=int)
@click.option("--host", default="127.0.0.1")
@click.option("--no-outline", is_flag=True, default=False, help="预览不带目录树")
@click.option("--no-title", is_flag=True, default=False, help="预览不带页标题")
@click.option("--no-fit", is_flag=True, default=False, help="预览不自动缩放")
@click.option("--presentation", is_flag=True, default=False, help="演示模式预览")
@guarded
def serve_cmd(ctx, port: int, host: str, no_outline: bool, no_title: bool, no_fit: bool, presentation: bool) -> None:
    """导出到临时目录并用本地 HTTP 预览（前台运行，Ctrl+C 结束）。"""
    project_doc = get_session().require_project()
    directory = tempfile.mkdtemp(prefix="prototype-preview-")
    target = os.path.join(directory, "index.html")
    export_html(project_doc, target, overwrite=True, options=export_options(no_outline, no_title, no_fit, presentation))
    url = f"http://{host}:{port}/index.html"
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
