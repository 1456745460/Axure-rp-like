"""cli-anything-prototype-design — one-shot commands and a default REPL."""

from __future__ import annotations

import functools
import json
import shlex

import click

from cli_anything.prototype_design import __version__
from cli_anything.prototype_design.core.export import export_html
from cli_anything.prototype_design.core.project import (
    DocumentError,
    add_folder,
    add_page,
    create_project,
    delete_node,
    list_pages,
    move_node,
    project_info,
    rename_node,
    rename_page,
    save_project,
    switch_page,
)
from cli_anything.prototype_design.core.session import (
    get_session,
    in_repl,
    set_repl_mode,
)
from cli_anything.prototype_design.core.widgets import (
    add_widget,
    list_widgets,
    move_widget,
    remove_widget,
    resize_widget,
    set_widget,
)
from cli_anything.prototype_design.utils.node_backend import widget_defaults, widget_types
from cli_anything.prototype_design.utils.repl_skin import ReplSkin

REPL_COMMANDS = {
    "project new -o PATH": "新建项目 JSON",
    "project open PATH": "打开项目 JSON",
    "project save": "保存项目和撤销历史",
    "project info": "查看项目摘要",
    "page list / add / rename / switch": "页面",
    "tree add-folder / rename / move / delete": "目录树",
    "widget types / list / add / set / move / resize / remove": "控件",
    "export html PATH": "用编辑器的 buildExportHtml 导出",
    "undo / redo / status": "撤销与会话",
    "help / quit": "帮助和退出",
}


def emit(ctx: click.Context, payload: dict, human: str | None = None) -> None:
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


@click.group(invoke_without_command=True)
@click.option("--json", "use_json", is_flag=True, help="Output as JSON")
@click.option("--project", "project_path", type=str, default=None, help="Path to project file")
@click.option("--dry-run", "dry_run", is_flag=True, default=False, help="Run without saving")
@click.version_option(__version__, prog_name="cli-anything-prototype-design")
@click.pass_context
def cli(ctx: click.Context, use_json: bool, project_path: str | None, dry_run: bool) -> None:
    ctx.ensure_object(dict)
    ctx.obj["json"] = use_json
    ctx.obj["dry_run"] = dry_run
    if project_path:
        try:
            get_session().open_path(project_path)
        except DocumentError as exc:
            fail(ctx, exc)
    if ctx.invoked_subcommand is None:
        if in_repl():
            return
        ctx.invoke(repl)


@cli.result_callback()
def auto_save_on_exit(result, use_json, project_path, dry_run):
    if in_repl() or dry_run:
        return
    sess = get_session()
    if sess.has_project() and sess._modified and sess.project_path:
        try:
            sess.save_session()
        except Exception as exc:
            click.echo(f"Warning: Auto-save failed: {exc}", err=True)


def guarded(fn):
    @click.pass_context
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        ctx = args[0] if args else click.get_current_context()
        try:
            return fn(*args, **kwargs)
        except DocumentError as exc:
            fail(ctx, exc)

    return wrapper


@cli.group()
def project() -> None:
    """Create, open, and inspect project JSON files."""


@project.command("new")
@click.option("-o", "--output", "output_path", required=True, help="Project JSON path")
@click.option("--name", default="未命名项目", show_default=True)
@click.option("--overwrite", is_flag=True, default=False)
@guarded
def project_new(ctx, output_path: str, name: str, overwrite: bool) -> None:
    sess = get_session()
    created = create_project(name)
    if not ctx.obj.get("dry_run"):
        save_project(output_path, created, overwrite=overwrite)
    sess.set_project(created, output_path, reset_history=True)
    if not ctx.obj.get("dry_run"):
        sess.save_session()
    emit(ctx, ok({"project": project_info(created), "path": sess.project_path}), f"已创建 {sess.project_path}")


@project.command("open")
@click.argument("path")
@guarded
def project_open(ctx, path: str) -> None:
    project_doc = get_session().open_path(path)
    emit(ctx, ok({"project": project_info(project_doc), "path": get_session().project_path}), f"已打开 {path}")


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


@cli.group()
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
@guarded
def page_add(ctx, name: str, parent_id: str | None) -> None:
    result = get_session().mutate(lambda project_doc: add_page(project_doc, name, parent_id))
    emit(ctx, ok(result), f"已添加页面 {result['page']['name']}")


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


@cli.group()
def tree() -> None:
    """Page and folder tree."""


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
@guarded
def tree_delete(ctx, node_id: str) -> None:
    result = get_session().mutate(lambda project_doc: delete_node(project_doc, node_id))
    emit(ctx, ok(result), "已删除节点")


@cli.group()
def widget() -> None:
    """Widgets on the current page."""


@widget.command("types")
@guarded
def widget_types_cmd(ctx) -> None:
    types = widget_types()
    emit(ctx, ok({"types": types}))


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
@click.option("--centered", is_flag=True, default=False)
@click.option("--set", "sets", multiple=True, help="prop key=value")
@click.option("--style", "styles", multiple=True, help="style key=value")
@click.option("--page", "page_id", default=None)
@guarded
def widget_add(ctx, widget_type, x, y, centered, sets, styles, page_id) -> None:
    defaults = widget_defaults(widget_type)
    props = parse_pairs(sets, "--set")
    style = parse_pairs(styles, "--style")
    result = get_session().mutate(
        lambda project_doc: add_widget(
            project_doc, defaults, x, y, centered=centered, props=props, style=style, page_id=page_id
        )
    )
    emit(ctx, ok({"widget": result}), f"已添加 {result['type']} {result['id']}")


@widget.command("set")
@click.argument("widget_id")
@click.option("--name", default=None)
@click.option("--set", "sets", multiple=True)
@click.option("--style", "styles", multiple=True)
@click.option("--page", "page_id", default=None)
@guarded
def widget_set(ctx, widget_id, name, sets, styles, page_id) -> None:
    props = parse_pairs(sets, "--set")
    style = parse_pairs(styles, "--style")
    result = get_session().mutate(
        lambda project_doc: set_widget(project_doc, widget_id, name=name, props=props or None, style=style or None, page_id=page_id)
    )
    emit(ctx, ok({"widget": result}), f"已更新 {result['id']}")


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


@cli.group()
def export() -> None:
    """Export using the editor renderer."""


@export.command("html")
@click.argument("output_path")
@click.option("--overwrite", is_flag=True, default=False)
@guarded
def export_html_cmd(ctx, output_path: str, overwrite: bool) -> None:
    result = export_html(get_session().require_project(), output_path, overwrite=overwrite)
    emit(ctx, ok(result), f"已导出 {result['output']} ({result['bytes']} bytes)")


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
