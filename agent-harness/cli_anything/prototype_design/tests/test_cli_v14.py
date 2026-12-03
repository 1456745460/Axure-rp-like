"""v1.4 CLI/导出：位置提示、brief/quiet/prune、page replace 回滚、export 选项、theme、scaffold 新选项。"""

from __future__ import annotations

import json
import os
import signal
import socket
import time
import urllib.request
import zipfile
from pathlib import Path

import pytest
from click.testing import CliRunner

import cli_anything.prototype_design.prototype_design_cli as cli_module
from cli_anything.prototype_design.core.export import export_png_zip
from cli_anything.prototype_design.core.project import (
    DocumentError,
    add_page,
    create_project,
    save_project,
)
from cli_anything.prototype_design.core.widgets import add_widget
from cli_anything.prototype_design.prototype_design_cli import cli
from cli_anything.prototype_design.utils import browser as browser_tools
from cli_anything.prototype_design.utils.node_backend import widget_defaults

# --------------------------------------------------------------------------- helpers


def invoke(args, **kwargs):
    return CliRunner().invoke(cli, ["--json", *args], **kwargs)


def payload(result):
    """命令成功时 stdout 是一份 JSON；失败时 stderr 也是 JSON（fail() 输出）。"""
    text = (result.output or "").strip()
    assert text, "命令没有任何输出"
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        for line in reversed(text.splitlines()):
            line = line.strip()
            if line.startswith("{"):
                return json.loads(line)
        raise AssertionError(f"输出不是 JSON：{text}")


def new_project(tmp_path, name="v14"):
    target = tmp_path / "app.json"
    result = invoke(["project", "new", "-o", str(target), "--name", name])
    assert result.exit_code == 0, result.output
    return target


def page_ids(target):
    return [page["id"] for page in json.loads(Path(target).read_text(encoding="utf-8"))["pages"]]


def widgets_of(target, page_id=None):
    args = ["widget", "list", "--project", str(target)]
    if page_id:
        args += ["--page", page_id]
    return payload(invoke(args))["widgets"]


def browser_available() -> bool:
    try:
        browser_tools.find_browser()
    except DocumentError:
        return False
    return True


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


# --------------------------------------------------------------------------- 位置提示


def test_group_level_misplaced_subcommand_option_explains_the_position():
    cases = {
        "--page": ["--page", "p1", "widget", "list"],
        "--only": ["--only", "p1", "export", "png", "out.zip"],
        "--landing": ["--landing", "p1", "export", "html", "out.html"],
        "--render": ["--render", "validate"],
        "--brief": ["--brief", "widget", "list"],
    }
    for name, args in cases.items():
        result = CliRunner().invoke(cli, args)
        assert result.exit_code != 0, name
        assert name in result.output
        assert "属于子命令选项，应写在子命令之后" in result.output, result.output
        assert "例如" in result.output


def test_subcommand_level_unknown_option_also_gets_the_hint():
    result = CliRunner().invoke(cli, ["export", "html", "out.html", "--only", "p1"])
    assert result.exit_code != 0
    assert "--only" in result.output
    assert "属于子命令选项，应写在子命令之后" in result.output
    assert "export png out.zip --only PAGE_ID" in result.output

    quiet = CliRunner().invoke(cli, ["widget", "list", "--quiet"])
    assert quiet.exit_code != 0
    assert "widget batch --quiet" in quiet.output


def test_global_option_hint_still_says_global():
    result = CliRunner().invoke(cli, ["tree", "add-folder", "工作台", "--strict-project"])
    assert result.exit_code != 0
    assert "全局选项" in result.output


def test_new_help_text_lists_the_new_options():
    for args, needle in (
        (["export", "png", "--help"], "--only"),
        (["export", "html", "--help"], "--landing"),
        (["validate", "--help"], "--fail-on"),
        (["widget", "batch", "--help"], "--prune"),
        (["scaffold", "state", "--help"], "--kind"),
        (["scaffold", "field", "--help"], "--label"),
        (["scaffold", "field", "-h"], "--error"),
        (["page", "replace", "--help"], "--file"),
        (["project", "theme", "--help"], "--show"),
        (["project", "sync-chrome", "--help"], "--from"),
        (["serve", "--help"], "--detach"),
    ):
        result = CliRunner().invoke(cli, args)
        assert result.exit_code == 0, result.output
        assert needle in result.output, (args, result.output)


# --------------------------------------------------------------------------- widget list/add/batch


def test_widget_list_brief_returns_only_geometry_and_action(tmp_path):
    target = new_project(tmp_path)
    added = payload(
        invoke(
            [
                "widget", "add", "text", "--project", str(target), "--x", "20", "--y", "30",
                "--width", "200", "--height", "40", "--set", "text=标题",
            ]
        )
    )
    widget_id = added["widget"]["id"]

    brief = payload(invoke(["widget", "list", "--project", str(target), "--brief"]))
    assert brief["count"] == 1
    assert set(brief["widgets"][0]) == {"id", "type", "name", "x", "y", "width", "height", "action"}
    assert brief["widgets"][0]["id"] == widget_id
    assert (brief["widgets"][0]["x"], brief["widgets"][0]["y"]) == (20, 30)

    full = payload(invoke(["widget", "list", "--project", str(target)]))
    assert full["widgets"][0]["props"]["text"] == "标题"
    assert "style" in full["widgets"][0]
    assert "zIndex" in full["widgets"][0]


def test_widget_add_text_auto_height_and_the_type_guard(tmp_path):
    target = new_project(tmp_path)
    added = payload(
        invoke(
            [
                "widget", "add", "text", "--project", str(target), "--width", "120", "--height", "18",
                "--set", "text=很长的一段说明文字需要折行撑高", "--auto-height",
            ]
        )
    )
    assert added["widget"]["height"] > 18

    guarded = invoke(["widget", "add", "card", "--project", str(target), "--auto-height"])
    assert guarded.exit_code == 1
    # text 与 html 都支持 --auto-height，其它类型仍然是明确的用法错误。
    assert "--auto-height 支持" in guarded.output
    assert "html" in guarded.output and "text" in guarded.output


def test_widget_batch_quiet_and_prune(tmp_path):
    target = new_project(tmp_path)
    seed = tmp_path / "seed.json"
    seed.write_text(
        json.dumps(
            {
                "ops": [
                    {"op": "upsert", "type": "text", "id": "pn_a", "x": 10, "y": 10, "props": {"text": "A"}},
                    {"op": "upsert", "type": "text", "id": "pn_b", "x": 10, "y": 60, "props": {"text": "B"}},
                    {"op": "upsert", "type": "text", "id": "old_1", "x": 10, "y": 110, "props": {"text": "旧"}},
                    {"op": "upsert", "type": "text", "id": "keep", "x": 10, "y": 160, "props": {"text": "留"}},
                ]
            }
        ),
        encoding="utf-8",
    )
    first = payload(invoke(["widget", "batch", "--project", str(target), "--file", str(seed), "--quiet"]))
    assert first["applied"] == 4 and first["failed"] == 0
    # --quiet：每条结果只剩 index/op/id/ok，不再回传几十 KB props。
    assert all(set(item) <= {"index", "op", "id", "ok"} for item in first["results"])
    assert all("widget" not in item for item in first["results"])
    assert first["pruned"] == []

    rewrite = tmp_path / "rewrite.json"
    rewrite.write_text(
        json.dumps([{"op": "upsert", "type": "text", "id": "pn_a", "props": {"text": "新 A"}}]),
        encoding="utf-8",
    )
    pruned = payload(
        invoke(
            [
                "widget", "batch", "--project", str(target), "--file", str(rewrite),
                "--quiet", "--prune", "pn_,old_",
            ]
        )
    )
    # 本批没写到的同前缀控件被清掉，本批写过的 pn_a 与无前缀的 keep 保留。
    assert pruned["pruned"] == ["pn_b", "old_1"]
    assert [widget["id"] for widget in widgets_of(target)] == ["pn_a", "keep"]


# --------------------------------------------------------------------------- page replace


def test_page_replace_rewrites_the_page_and_rolls_back_on_failure(tmp_path):
    target = new_project(tmp_path)
    page_id = page_ids(target)[0]
    seed = tmp_path / "seed.json"
    seed.write_text(
        json.dumps(
            [
                {"op": "upsert", "type": "text", "id": "old_1", "x": 10, "y": 10, "props": {"text": "一"}},
                {"op": "upsert", "type": "text", "id": "old_2", "x": 10, "y": 60, "props": {"text": "二"}},
                {"op": "upsert", "type": "text", "id": "old_3", "x": 10, "y": 110, "props": {"text": "三"}},
            ]
        ),
        encoding="utf-8",
    )
    payload(invoke(["widget", "batch", "--project", str(target), "--file", str(seed)]))

    broken = tmp_path / "broken.json"
    broken.write_text(
        json.dumps(
            [
                {"op": "upsert", "type": "text", "id": "tmp_1", "x": 0, "y": 0, "props": {"text": "先写"}},
                {"op": "move", "id": "missing_id", "x": 1, "y": 1},
            ]
        ),
        encoding="utf-8",
    )
    failed = invoke(["page", "replace", "--page", page_id, "--file", str(broken), "--project", str(target)])
    assert failed.exit_code == 1
    assert "missing_id" in failed.output
    # 整页回滚：内存与磁盘文件都还是原来的三个控件，没有留下 tmp_1。
    assert [widget["id"] for widget in widgets_of(target)] == ["old_1", "old_2", "old_3"]
    on_disk = json.loads(Path(target).read_text(encoding="utf-8"))
    assert [widget["id"] for widget in on_disk["pages"][0]["widgets"]] == ["old_1", "old_2", "old_3"]

    rebuilt = tmp_path / "rebuilt.json"
    rebuilt.write_text(
        json.dumps({"ops": [{"op": "upsert", "type": "card", "id": "new_1", "x": 40, "y": 40}]}),
        encoding="utf-8",
    )
    replaced = payload(invoke(["page", "replace", "--page", page_id, "--file", str(rebuilt), "--project", str(target)]))
    assert replaced["page"] == {"id": page_id, "name": "首页"}
    assert (replaced["replaced"], replaced["applied"], replaced["failed"], replaced["widgetCount"]) == (3, 1, 0, 1)
    assert [widget["id"] for widget in widgets_of(target)] == ["new_1"]


# --------------------------------------------------------------------------- export


def test_export_html_landing_sets_the_first_shown_page(tmp_path):
    target = new_project(tmp_path, "landing")
    project = create_project("landing")
    second = add_page(project, "项目集")["page"]
    save_project(str(target), project, overwrite=True)
    output = tmp_path / "land.html"

    result = payload(invoke(["export", "html", str(output), "--project", str(target), "--landing", second["id"]]))
    assert result["landing"] == second["id"]
    assert result["options"]["landingPageId"] == second["id"]
    source = output.read_text(encoding="utf-8")
    # buildExportHtml 把 landing 页静态标成 active（hash 仍在运行时优先）。
    assert f'page-panel active" id="page-{second["id"]}' in source

    blank = invoke(["export", "html", str(tmp_path / "x.html"), "--project", str(target), "--landing", " "])
    assert blank.exit_code == 1
    assert "--landing" in blank.output


def test_export_png_only_and_pages_flags_reach_the_exporter(tmp_path, monkeypatch):
    target = new_project(tmp_path)
    captured: dict = {}

    def fake_export(project, output_path, **kwargs):
        captured.clear()
        captured.update(kwargs)
        captured["output"] = output_path
        return {
            "output": output_path,
            "bytes": 0,
            "format": "png-zip",
            "pages": [{"pageId": "a", "pageName": "A"}],
            "only": kwargs.get("only"),
        }

    monkeypatch.setattr(cli_module, "export_png_zip", fake_export)

    repeated = payload(
        invoke(["export", "png", "out.zip", "--project", str(target), "--only", "a", "--only", "b,c"])
    )
    assert captured["only"] == ["a", "b", "c"]
    assert repeated["only"] == ["a", "b", "c"]

    pages = payload(invoke(["export", "png", "out.zip", "--project", str(target), "--pages", "d,e"]))
    assert captured["only"] == ["d", "e"]
    assert pages["ok"] is True

    plain = payload(invoke(["export", "png", "out.zip", "--project", str(target)]))
    assert captured["only"] is None and plain["ok"] is True

    blank = invoke(["export", "png", "out.zip", "--project", str(target), "--only", ""])
    assert blank.exit_code == 1
    assert "页面 id" in blank.output


def test_export_png_only_rejects_unknown_pages_before_any_browser(tmp_path):
    project = create_project("only-guard")
    with pytest.raises(DocumentError, match="页面不存在"):
        export_png_zip(project, str(tmp_path / "bad.zip"), only=["page_missing"])

    target = new_project(tmp_path)
    result = invoke(["export", "png", str(tmp_path / "bad.zip"), "--project", str(target), "--only", "page_missing"])
    assert result.exit_code == 1
    assert "页面不存在：page_missing" in result.output


def test_export_png_only_narrows_the_zip_and_the_index(tmp_path):
    if not browser_available():
        pytest.skip("没有可用的无头浏览器")
    project = create_project("only")
    first = project["pages"][0]
    first["width"], first["height"] = 320, 240
    add_widget(
        project,
        widget_defaults("text"),
        20,
        20,
        props={"text": "首页内容"},
        width=200,
        height=40,
        page_id=first["id"],
    )
    second = add_page(project, "第二页", width=320, height=240)["page"]
    add_widget(
        project,
        widget_defaults("text"),
        20,
        20,
        props={"text": "第二页内容"},
        width=200,
        height=40,
        page_id=second["id"],
    )
    output = tmp_path / "only.zip"
    result = export_png_zip(project, str(output), only=[second["id"]])

    assert [page["pageId"] for page in result["pages"]] == [second["id"]]
    assert result["only"] == [second["id"]]
    with zipfile.ZipFile(output) as archive:
        names = set(archive.namelist())
        assert any(name.startswith("pages/第二页/") for name in names)
        assert not any("首页" in name for name in names), names
        index = archive.read("index.html").decode("utf-8")
        manifest = json.loads(archive.read("manifest.json"))
    assert "第二页内容" in index
    assert "首页内容" not in index, "整站 index.html 只应包含选中的页面"
    assert [page["pageName"] for page in manifest["pages"]] == ["第二页"]
    assert manifest["only"] == [second["id"]]


# --------------------------------------------------------------------------- theme / sync-chrome


def test_project_theme_set_show_and_export_tokens(tmp_path):
    target = new_project(tmp_path, "theme")
    saved = payload(
        invoke(["project", "theme", "--project", str(target), "--set", "primary=#2563eb", "--set", "radius=10"])
    )
    assert saved["theme"] == {"primary": "#2563eb", "radius": 10}
    assert saved["changed"] == ["primary", "radius"]

    on_disk = json.loads(Path(target).read_text(encoding="utf-8"))
    assert on_disk["theme"] == {"primary": "#2563eb", "radius": 10}

    shown = payload(invoke(["project", "theme", "--project", str(target), "--show"]))
    assert shown["theme"] == {"primary": "#2563eb", "radius": 10}
    assert "changed" not in shown

    output = tmp_path / "theme.html"
    payload(invoke(["export", "html", str(output), "--project", str(target)]))
    source = output.read_text(encoding="utf-8")
    assert "--fb-primary:#2563eb" in source
    assert "--fb-radius:10px" in source

    empty = invoke(["project", "theme", "--project", str(target)])
    assert empty.exit_code == 1
    assert "--set" in empty.output


def test_project_sync_chrome_copies_the_sidebar_to_other_pages(tmp_path):
    target = new_project(tmp_path, "chrome")
    page = page_ids(target)[0]
    admin = payload(
        invoke(["scaffold", "admin", "--project", str(target), "--name", "控制台", "--nav", "项目集,服务器"])
    )
    source = admin["page"]
    other = payload(invoke(["page", "add", "明细", "--project", str(target)]))["page"]["id"]

    chrome_count = len(admin["chromeWidgetIds"])
    result = payload(invoke(["project", "sync-chrome", "--project", str(target), "--from", source]))
    assert result["source"] == source
    # --to 默认 all：除源页外每页都收到一份 chrome。
    assert {item["pageId"] for item in result["pages"]} == {page, other}
    assert [item["copied"] for item in result["pages"]] == [chrome_count, chrome_count]
    assert result["totalCopied"] == chrome_count * 2

    chrome_ids = {widget["id"] for widget in widgets_of(target, other) if widget["id"].startswith(("nav_", "topbar_"))}
    assert len(chrome_ids) == chrome_count

    one = payload(invoke(["project", "sync-chrome", "--project", str(target), "--from", source, "--to", other]))
    assert [item["pageId"] for item in one["pages"]] == [other]
    assert one["pages"][0]["removed"] == chrome_count


# --------------------------------------------------------------------------- validate


def test_validate_fail_on_exit_codes(tmp_path):
    target = new_project(tmp_path)
    payload(
        invoke(
            ["widget", "add", "text", "--project", str(target), "--x", "10", "--y", "10",
             "--width", "100", "--height", "40", "--set", "text="]
        )
    )
    # 只有 warning：默认退出 0；--fail-on warning 退出 1；--fail-on error 仍是 0。
    assert invoke(["validate", "--project", str(target)]).exit_code == 0
    warnings_only = invoke(["validate", "--project", str(target), "--fail-on", "warning"])
    assert warnings_only.exit_code == 1
    report = payload(warnings_only)
    assert report["warningCount"] >= 1 and report["errorCount"] == 0
    assert invoke(["validate", "--project", str(target), "--fail-on", "error"]).exit_code == 0

    payload(
        invoke(
            ["widget", "add", "text", "--project", str(target), "--x", "300", "--y", "300",
             "--width", "60", "--height", "20", "--set", "text=很长很长的一段说明文字用于溢出"]
        )
    )
    strict = invoke(["validate", "--project", str(target), "--fail-on", "error"])
    assert strict.exit_code == 1
    strict_report = payload(strict)
    assert strict_report["ok"] is False and strict_report["errorCount"] >= 1
    # 不加 --fail-on 时仍然退出 0（原有语义：报告问题不等于命令失败）。
    assert invoke(["validate", "--project", str(target)]).exit_code == 0


def test_validate_overlap_allow_layer_and_ignore_widget(tmp_path):
    target = new_project(tmp_path)
    card = payload(
        invoke(
            ["widget", "add", "card", "--project", str(target), "--x", "200", "--y", "100",
             "--width", "300", "--height", "200", "--set", "title=指标", "--set", "content=说明"]
        )
    )["widget"]["id"]
    payload(
        invoke(
            ["widget", "add", "button", "--project", str(target), "--x", "250", "--y", "150",
             "--width", "120", "--height", "40", "--set", "text=查看"]
        )
    )
    base = ["validate", "--project", str(target), "--overlap", "--no-container-aware"]

    def codes(result):
        return [issue["code"] for issue in payload(result)["issues"]]

    assert "overlapping" in codes(invoke(base))
    layered = payload(invoke([*base, "--allow-layer"]))
    assert "overlapping" not in [issue["code"] for issue in layered["issues"]]
    assert layered["ignoredOverlaps"] >= 1
    ignored = payload(invoke([*base, "--ignore-widget", card]))
    assert "overlapping" not in [issue["code"] for issue in ignored["issues"]]


def test_validate_render_merges_probe_overflows(tmp_path, monkeypatch):
    target = new_project(tmp_path)
    card = payload(
        invoke(
            ["widget", "add", "card", "--project", str(target), "--x", "200", "--y", "100",
             "--width", "300", "--height", "160"]
        )
    )["widget"]["id"]
    page_id = page_ids(target)[0]
    seen: dict = {}

    def fake_render(project, *, browser=None, timeout=60.0, page_ids=None, concurrency=2):
        seen.update(browser=browser, timeout=timeout, page_ids=page_ids, concurrency=concurrency)
        return {
            "ok": False,
            "overflowCount": 1,
            "method": "headless-chrome",
            "overflows": [{"pageId": page_id, "widgetId": card, "dy": 40, "dx": 0}],
        }

    monkeypatch.setattr(cli_module, "validate_render", fake_render)
    failed = invoke(
        ["validate", "--project", str(target), "--render", "--timeout", "12.5", "--fail-on", "error"]
    )
    assert seen == {"browser": None, "timeout": 12.5, "page_ids": None, "concurrency": 2}
    assert failed.exit_code == 1
    report = payload(failed)
    overflow = [issue for issue in report["issues"] if issue["code"] == "render_overflow"]
    assert overflow and overflow[0]["severity"] == "error"
    assert overflow[0]["widgetId"] == card and overflow[0]["pageId"] == page_id
    assert report["errorCount"] == 1 and report["ok"] is False
    assert report["render"]["overflowCount"] == 1

    # 探针没数据时只提示，不让本来干净的项目失败。
    monkeypatch.setattr(
        cli_module,
        "validate_render",
        lambda *args, **kwargs: {
            "ok": True,
            "overflowCount": 0,
            "overflows": [],
            "method": "headless-chrome",
            "warning": "探针未返回数据",
        },
    )
    clean = payload(invoke(["validate", "--project", str(target), "--render"]))
    assert clean["ok"] is True
    assert clean["render"]["warning"] == "探针未返回数据"
    assert clean["errorCount"] == 0


# --------------------------------------------------------------------------- scaffold


def test_scaffold_admin_nav_goto_icons_breadcrumb_user_version(tmp_path):
    target = new_project(tmp_path, "admin")
    project_page = payload(invoke(["page", "add", "项目集", "--project", str(target)]))["page"]["id"]
    created = payload(
        invoke(
            [
                "scaffold", "admin", "--project", str(target), "--name", "控制台",
                "--nav", "项目集,服务器",
                "--nav-goto", f"项目集={project_page}",
                "--nav-icon", "Menu",
                "--nav-icon", "项目集=FolderOpened",
                "--breadcrumb", "首页 / 控制台",
                "--user", "王冰冰",
                "--version", "v1.4.0",
            ]
        )
    )
    nav_items = created["navItems"]
    assert [item["label"] for item in nav_items] == ["项目集", "服务器"]
    assert all(item["iconWidgetId"] for item in nav_items)
    chrome = set(created["chromeWidgetIds"])
    assert {"topbar_breadcrumb", "topbar_user", "nav_version"} <= chrome
    assert len(chrome) == len(created["chromeWidgetIds"])

    widgets = {widget["id"]: widget for widget in widgets_of(target, created["page"])}
    assert widgets[nav_items[0]["textWidgetId"]]["action"] == {"type": "goto", "targetId": project_page}
    assert widgets[nav_items[1]["textWidgetId"]]["action"] is None
    # 统一图标被 label=Icon 覆盖
    assert widgets[nav_items[0]["iconWidgetId"]]["props"]["icon"] == "FolderOpened"
    assert widgets[nav_items[1]["iconWidgetId"]]["props"]["icon"] == "Menu"
    texts = [widget["props"].get("text") for widget in widgets.values() if widget["type"] == "text"]
    assert "王冰冰" in texts
    assert "v1.4.0" in texts
    assert "首页 / 控制台" in texts


def test_scaffold_admin_reports_nav_goto_warnings(tmp_path):
    target = new_project(tmp_path, "admin-warn")
    created = payload(
        invoke(
            [
                "scaffold", "admin", "--project", str(target), "--name", "控制台",
                "--nav", "项目集", "--nav-goto", "项目集=page_missing",
            ]
        )
    )
    assert created["warnings"]
    assert any("项目集" in warning for warning in created["warnings"])


def test_scaffold_stats_notes_render_under_the_values(tmp_path):
    target = new_project(tmp_path)
    created = payload(
        invoke(
            [
                "scaffold", "stats", "--project", str(target), "--count", "2",
                "--label", "全部", "--label", "运行中", "--value", "4", "--value", "2",
                "--note", "共 4 个", "--note", "占 50%",
            ]
        )
    )
    assert len(created["noteWidgetIds"]) == 2
    texts = {widget["id"]: widget["props"].get("text") for widget in widgets_of(target)}
    assert [texts[note_id] for note_id in created["noteWidgetIds"]] == ["共 4 个", "占 50%"]


def test_scaffold_table_row_json_and_row_actions(tmp_path):
    target = new_project(tmp_path)
    page_id = page_ids(target)[0]
    rows_file = tmp_path / "rows.json"
    rows_file.write_text(json.dumps([[{"text": "fast-web", "bold": True, "color": "#f00"}, "Vite"]]), encoding="utf-8")
    created = payload(
        invoke(
            [
                "scaffold", "table", "--project", str(target), "--y", "300",
                "--columns", "名称,类型",
                "--row-json", f"@{rows_file}",
                "--row", "api|Spring",
                "--row-actions", f"编辑=goto:{page_id},删除",
            ]
        )
    )
    assert created["rowActionCount"] == 2
    table = next(widget for widget in widgets_of(target) if widget["type"] == "table")
    props = table["props"]
    assert props["rowActions"] == [{"text": "编辑", "action": f"goto:{page_id}"}, {"text": "删除"}]
    assert ["api", "Spring"] in props["rows"]
    assert [{"text": "fast-web", "bold": True, "color": "#f00"}, "Vite"] in props["rows"]
    assert props["columns"] == ["名称", "类型"]


def test_scaffold_table_rejects_malformed_row_json(tmp_path):
    target = new_project(tmp_path)
    broken = invoke(
        ["scaffold", "table", "--project", str(target), "--columns", "一,二", "--row-json", "{not json"]
    )
    assert broken.exit_code == 1
    assert "--row-json" in broken.output


def test_scaffold_form_field_spec_supports_span_state_help_and_legacy_four_segments(tmp_path):
    target = new_project(tmp_path)
    payload(
        invoke(
            [
                "scaffold", "form", "--project", str(target), "--width", "1136", "--columns", "3",
                "--field", "名称|select|a|a,b",
                "--field", "打包命令|input|npm run build||span=3|state=error|help=提示|error=错误文案",
            ]
        )
    )
    widgets = widgets_of(target)
    select = next(widget for widget in widgets if widget["type"] == "select")
    assert select["props"]["options"] == ["a", "b"]
    error_input = next(
        widget for widget in widgets if widget["type"] == "input" and widget["props"].get("state") == "error"
    )
    assert error_input["props"]["help"] == "提示"
    assert error_input["props"]["error"] == "错误文案"
    # span=3 的控件占满整行，span=1 的只有三分之一
    assert error_input["width"] > select["width"] * 2
    tip = [widget["props"].get("text") for widget in widgets if widget["type"] == "text"]
    assert "错误文案" in tip


def test_scaffold_state_block_and_field(tmp_path):
    target = new_project(tmp_path)
    state = payload(
        invoke(
            [
                "scaffold", "state", "--project", str(target), "--kind", "error",
                "--title", "加载失败", "--description", "请稍后重试", "--action-text", "重新加载",
                "--x", "300", "--y", "200",
            ]
        )
    )
    assert state["kind"] == "error"
    assert state["iconWidgetId"] and state["buttonWidgetId"]
    by_id = {widget["id"]: widget for widget in widgets_of(target)}
    assert by_id[state["buttonWidgetId"]]["props"]["text"] == "重新加载"
    assert by_id[state["iconWidgetId"]]["type"] == "icon"

    field = payload(
        invoke(
            [
                "scaffold", "field", "--project", str(target),
                "--label", "名称", "--kind", "select", "--options", "a,b",
                "--span", "2", "--state", "error", "--help", "提示", "--error", "错误文案",
                "--required", "--x", "300", "--y", "600",
            ]
        )
    )
    assert field["state"] == "error" and field["span"] == 2
    by_id = {widget["id"]: widget for widget in widgets_of(target)}
    assert by_id[field["labelWidgetId"]]["props"]["text"] == "名称 *"
    control = by_id[field["fieldWidgetId"]]
    assert control["type"] == "select"
    assert control["props"]["state"] == "error"
    assert control["props"]["options"] == ["a", "b"]
    assert by_id[field["tipWidgetId"]]["props"]["text"] == "错误文案"


def test_scaffold_state_rejects_unknown_kind(tmp_path):
    target = new_project(tmp_path)
    result = CliRunner().invoke(cli, ["scaffold", "state", "--project", str(target), "--kind", "bogus"])
    assert result.exit_code != 0
    assert "--kind" in result.output


# --------------------------------------------------------------------------- serve --detach


def test_serve_detach_returns_url_pid_and_log(tmp_path):
    target = new_project(tmp_path, "detach")
    port = free_port()
    pid_file = tmp_path / "serve.pid"
    log_file = tmp_path / "serve.log"
    result = invoke(
        [
            "serve", "--project", str(target), "--detach",
            "--port", str(port), "--pid-file", str(pid_file), "--log", str(log_file),
        ]
    )
    assert result.exit_code == 0, result.output
    data = payload(result)
    assert data["url"] == f"http://127.0.0.1:{port}/index.html"
    assert data["pidFile"] == str(pid_file) and data["log"] == str(log_file)
    assert Path(data["directory"]).is_dir() and (Path(data["directory"]) / "index.html").is_file()
    assert int(pid_file.read_text(encoding="utf-8").strip()) == data["pid"]
    pid = int(data["pid"])
    try:
        assert pid > 0
        served = False
        deadline = time.time() + 15
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(data["url"], timeout=1) as response:
                    served = response.status == 200
                    break
            except OSError:
                time.sleep(0.25)
        assert served, f"子进程没有把预览服务起来：{log_file.read_text(encoding='utf-8')[:500]}"
        # 父进程立即返回：serve 不在前台阻塞，日志由子进程写。
        assert '"url"' in log_file.read_text(encoding="utf-8")
    finally:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
