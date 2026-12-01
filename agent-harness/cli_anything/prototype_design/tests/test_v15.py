"""v1.5：跨进程会话、batch 错误契约、表格/图标/令牌、html 自动高度、diff/outline、单页截图。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from cli_anything.prototype_design.core.actions import parse_action, validate_action
from cli_anything.prototype_design.core.batch import apply_batch
from cli_anything.prototype_design.core.inspect import diff_projects, project_outline
from cli_anything.prototype_design.core.project import (
    DocumentError,
    add_page,
    clear_default_style,
    create_project,
    require_page,
    resolve_page_id,
    save_project,
    set_default_style,
    sync_chrome,
)
from cli_anything.prototype_design.core.session import get_session, pointer_file, reset_session
from cli_anything.prototype_design.core.validate import (
    estimated_text_height,
    table_cell_padding,
    text_box_metrics,
    validate_design,
)
from cli_anything.prototype_design.core.widgets import add_widget
from cli_anything.prototype_design.prototype_design_cli import cli
from cli_anything.prototype_design.utils.node_backend import widget_defaults

# --------------------------------------------------------------------------- helpers


def invoke(args, **kwargs):
    return CliRunner().invoke(cli, ["--json", *args], **kwargs)


def payload(result):
    text = (result.output or "").strip() or (result.stderr or "").strip()
    assert text, "命令没有任何输出"
    return json.loads(text)


def new_project(tmp_path: Path, name: str = "v15") -> Path:
    target = tmp_path / "app.json"
    save_project(str(target), create_project(name))
    # 与真实使用一致：建好并打开，后续命令不用反复传 --project。
    get_session().open_path(str(target))
    return target


def _page(project: dict, index: int = 0) -> dict:
    return project["pages"][index]


# --------------------------------------------------------------------------- 1. session pointer


def test_project_new_is_remembered_across_processes(tmp_path, monkeypatch):
    target = tmp_path / "t1.json"
    created = payload(invoke(["project", "new", "-o", str(target), "--name", "T", "--blank"]))
    assert created["ok"] is True
    # 新进程：session 是全新的，但指针文件让它接着用上一个项目。
    reset_session()
    listed = payload(invoke(["page", "list"]))
    assert listed["ok"] is True
    assert listed["projectPath"] == str(target)
    assert pointer_file().is_file()


def test_project_open_updates_the_pointer_and_status_reports_it(tmp_path):
    first = new_project(tmp_path / "a")
    second = new_project(tmp_path / "b")
    payload(invoke(["project", "open", str(first)]))
    reset_session()
    assert payload(invoke(["status"]))["projectPath"] == str(first)
    payload(invoke(["project", "open", str(second)]))
    reset_session()
    assert payload(invoke(["status"]))["projectPath"] == str(second)


def test_stale_pointer_does_not_break_a_command(tmp_path):
    target = new_project(tmp_path)
    payload(invoke(["project", "open", str(target)]))
    target.unlink()
    reset_session()
    status = payload(invoke(["status"]))
    assert status["open"] is False
    assert status["rememberedProject"] is None
    # 显式 --project 依然工作
    assert payload(invoke(["project", "open", str(new_project(tmp_path / "fresh"))]))["ok"] is True


def test_dry_run_new_does_not_remember_a_file_that_was_never_written(tmp_path):
    target = tmp_path / "dry.json"
    payload(invoke(["project", "new", "-o", str(target), "--dry-run"]))
    reset_session()
    assert payload(invoke(["status"]))["open"] is False


# --------------------------------------------------------------------------- 2. batch error contract


def test_batch_wraps_non_document_errors_with_op_index_and_id(tmp_path):
    target = new_project(tmp_path)
    project = get_session().open_path(str(target))
    ops = [
        {"op": "upsert", "type": "text", "id": "t_ok", "x": 0, "y": 0, "props": {"text": "hi"}},
        {"op": "upsert", "type": "text", "id": "t_bad", "x": 0, "y": 40, "height": "生产 A · 10.20.31.11"},
    ]
    with pytest.raises(DocumentError) as excinfo:
        apply_batch(project, ops, widget_defaults)
    message = str(excinfo.value)
    assert "ops[1]" in message
    assert "t_bad" in message
    assert "height 必须是数字" in message
    assert "ValueError" not in message


def test_batch_continue_on_error_keeps_going_and_reports_failures(tmp_path):
    target = new_project(tmp_path)
    project = get_session().open_path(str(target))
    ops = [
        {"op": "upsert", "type": "text", "id": "ok", "x": 0, "y": 0, "props": {"text": "hi"}},
        {"op": "upsert", "type": "text", "id": "bad", "x": 0, "y": 40, "width": ["nope"]},
    ]
    result = apply_batch(project, ops, widget_defaults, continue_on_error=True)
    assert result["applied"] == 1 and result["failed"] == 1
    assert result["results"][1]["id"] == "bad"
    assert "width 必须是数字" in result["results"][1]["error"]


def test_cli_batch_bad_number_is_json_error_exit_1(tmp_path):
    target = new_project(tmp_path)
    ops = json.dumps({"ops": [{"op": "add", "type": "text", "height": "abc"}]})
    result = invoke(["widget", "batch", "--file", "-", "--project", str(target)], input=ops)
    assert result.exit_code == 1
    data = payload(result)
    assert data["ok"] is False
    assert "ops[0]" in data["error"]


# --------------------------------------------------------------------------- 3. empty project hint


def test_empty_project_page_errors_say_what_to_do_next(tmp_path):
    target = tmp_path / "blank.json"
    save_project(str(target), create_project("blank", blank=True))
    with pytest.raises(DocumentError, match="page add"):
        require_page(create_project("blank", blank=True))
    result = invoke(["widget", "add", "text", "--project", str(target)])
    assert result.exit_code == 1
    assert "page add" in payload(result)["error"]


# --------------------------------------------------------------------------- 4. text box metrics


def test_text_box_metrics_follow_style_padding_and_line_height():
    assert text_box_metrics({}) == (8.0, 1.5)
    assert text_box_metrics({"padding": 0, "lineHeight": 1.2}) == (0.0, 1.2)
    assert text_box_metrics({"padding": "4px 12px"}) == (8.0, 1.5)
    assert text_box_metrics({"padding": "1px 2px 3px 4px"}) == (4.0, 1.5)
    assert text_box_metrics({"paddingTop": 2, "paddingBottom": 6}) == (8.0, 1.5)
    assert text_box_metrics({"lineHeight": "18px"}, font_size=12) == (8.0, 1.5)
    assert text_box_metrics({"lineHeight": "18px"}, font_size=18) == (8.0, 1.0)


def test_compact_label_is_not_reported_as_overflow():
    project = create_project("tight")
    page = _page(project)
    add_widget(
        project,
        widget_defaults("text"),
        0,
        0,
        props={"text": "12px 标签"},
        style={"fontSize": 12, "padding": 0, "lineHeight": 1.2},
        width=200,
        height=18,
        page_id=page["id"],
    )
    report = validate_design(project)
    assert [issue for issue in report["issues"] if issue["code"] == "text_overflow"] == []

    loose = create_project("loose")
    add_widget(
        loose,
        widget_defaults("text"),
        0,
        0,
        props={"text": "12px 标签"},
        style={"fontSize": 12},
        width=200,
        height=18,
        page_id=_page(loose)["id"],
    )
    codes = [issue["code"] for issue in validate_design(loose)["issues"]]
    assert "text_overflow" in codes


def test_estimated_text_height_defaults_are_unchanged():
    assert estimated_text_height("单行", 200, 14) == round(14 * 1.5 + 8)
    assert estimated_text_height("单行", 200, 14, padding=0, line_height=1.2) == round(14 * 1.2)


# --------------------------------------------------------------------------- 5. table cell padding


def test_table_cell_padding_reads_props_and_shrinks_the_wrap_estimate():
    assert table_cell_padding({}) == 8.0
    assert table_cell_padding({"cellPadding": 0}) == 0.0
    assert table_cell_padding({"cellPadding": "6px"}) == 6.0
    assert table_cell_padding({"cellPadding": "4px 10px"}) == 10.0

    def table_project(cell_padding):
        project = create_project("table")
        add_widget(
            project,
            widget_defaults("table"),
            0,
            0,
            props={
                "columns": ["路径"],
                # 16 个全角字符 = 208px：cellPadding=8 时可用宽 204 折成两行，=0 时一行。
                "rows": [["服务器配置检查报告附录说明文档表"]],
                "columnWidths": [220],
                "columnWidthMode": "px",
                "rowHeight": 40,
                "cellPadding": cell_padding,
            },
            width=220,
            height=80,
            page_id=_page(project)["id"],
        )
        return project

    padded = [issue["code"] for issue in validate_design(table_project(8))["issues"]]
    tight = [issue["code"] for issue in validate_design(table_project(0))["issues"]]
    assert "table_row_overflow" in padded
    assert "table_row_overflow" not in tight


# --------------------------------------------------------------------------- 6. decoration overlap


def test_small_icon_inside_another_widget_is_decoration_not_overlap():
    project = create_project("deco")
    page = _page(project)
    add_widget(project, widget_defaults("input"), 0, 0, width=240, height=36, page_id=page["id"])
    add_widget(
        project,
        widget_defaults("icon"),
        10,
        10,
        width=16,
        height=16,
        props={"icon": "Search"},
        page_id=page["id"],
    )
    report = validate_design(project, overlap=True)
    assert [issue for issue in report["issues"] if issue["code"] == "overlapping"] == []
    assert report["ignoredOverlaps"] == 1


def test_ignore_overlap_prop_opts_a_widget_out():
    project = create_project("ignore")
    page = _page(project)
    add_widget(project, widget_defaults("text"), 0, 0, width=100, height=40, props={"text": "a"}, page_id=page["id"])
    add_widget(
        project,
        widget_defaults("text"),
        10,
        10,
        width=100,
        height=40,
        props={"text": "b", "ignoreOverlap": True},
        page_id=page["id"],
    )
    report = validate_design(project, overlap=True)
    assert [issue for issue in report["issues"] if issue["code"] == "overlapping"] == []
    assert report["ignoredOverlaps"] == 1


def test_two_normal_widgets_still_report_overlap():
    project = create_project("normal")
    page = _page(project)
    add_widget(project, widget_defaults("text"), 0, 0, width=100, height=40, props={"text": "a"}, page_id=page["id"])
    add_widget(project, widget_defaults("text"), 10, 10, width=100, height=40, props={"text": "b"}, page_id=page["id"])
    report = validate_design(project, overlap=True)
    assert [issue["code"] for issue in report["issues"]].count("overlapping") == 1


# --------------------------------------------------------------------------- 7. defaultStyles / theme tokens


def test_default_styles_are_merged_on_add_and_reset_on_replace(tmp_path):
    project = create_project("styles")
    page = _page(project)
    set_default_style(project, "button", {"borderRadius": 8, "fontSize": 13})
    widget = add_widget(
        project, widget_defaults("button"), 0, 0, width=120, height=36, props={"text": "保存"}, page_id=page["id"]
    )
    assert widget["style"]["borderRadius"] == 8
    assert widget["style"]["fontSize"] == 13

    # 单次 --style 覆盖项目默认
    overridden = add_widget(
        project,
        widget_defaults("button"),
        0,
        60,
        width=120,
        height=36,
        props={"text": "取消"},
        style={"borderRadius": 2},
        page_id=page["id"],
    )
    assert overridden["style"]["borderRadius"] == 2

    cleared = clear_default_style(project, "button")
    assert cleared["removed"] == ["button"]
    assert "defaultStyles" not in project


def test_default_styles_survive_save_and_load(tmp_path):
    target = tmp_path / "styles.json"
    project = create_project("styles")
    set_default_style(project, "input", {"borderRadius": 6})
    save_project(str(target), project, overwrite=True)
    reloaded = get_session().open_path(str(target))
    assert reloaded["defaultStyles"]["input"] == {"borderRadius": 6}


def test_theme_control_height_is_the_default_widget_height(tmp_path):
    new_project(tmp_path)
    payload(invoke(["project", "theme", "--set", "controlHeight=36", "--set", "buttonHeight=44"]))
    input_widget = payload(invoke(["widget", "add", "input", "--width", "240"]))["widget"]
    button_widget = payload(invoke(["widget", "add", "button", "--width", "120"]))["widget"]
    assert input_widget["height"] == 36
    assert button_widget["height"] == 44


def test_cli_styles_command_merges_and_reports_blocked_keys(tmp_path):
    new_project(tmp_path)
    result = payload(
        invoke(["project", "styles", "--for", "button", "--style", "borderRadius=8", "--style", "height=40"])
    )
    assert result["style"] == {"borderRadius": 8}
    assert any("style.height" in warning for warning in result["warnings"])
    assert payload(invoke(["project", "styles", "--show"]))["defaultStyles"]["button"] == {"borderRadius": 8}
    assert payload(invoke(["project", "styles", "--for", "button", "--clear"]))["removed"] == ["button"]


# --------------------------------------------------------------------------- 8. batch per-op page + goto by name


def test_batch_ops_can_target_pages_individually(tmp_path):
    target = new_project(tmp_path)
    payload(invoke(["page", "add", "项目集"]))
    project = get_session().open_path(str(target))
    first, second = project["pages"][0], project["pages"][1]
    result = apply_batch(
        project,
        [
            {"op": "upsert", "type": "text", "id": "t1", "page": first["id"], "x": 0, "y": 0, "props": {"text": "a"}},
            {"op": "upsert", "type": "text", "id": "t2", "page": "项目集", "x": 0, "y": 0, "props": {"text": "b"}},
        ],
        widget_defaults,
    )
    assert result["applied"] == 2
    assert [widget["id"] for widget in first["widgets"]] == ["t1"]
    assert [widget["id"] for widget in second["widgets"]] == ["t2"]


def test_action_targets_accept_page_and_widget_names():
    project = create_project("names")
    page = _page(project)
    other = add_page(project, "详情")["page"]
    button = add_widget(
        project,
        widget_defaults("button"),
        0,
        0,
        width=120,
        height=36,
        props={"text": "去详情"},
        page_id=page["id"],
    )
    action = validate_action(project, parse_action("goto:详情"))
    assert action == {"type": "goto", "targetId": other["id"]}

    dialog = add_widget(
        project, widget_defaults("dialog"), 0, 0, width=200, height=120, page_id=page["id"]
    )
    toggle = validate_action(project, parse_action(f"toggle:{dialog['name']}"))
    assert toggle["targetId"] == dialog["id"]
    assert button["action"] is None


def test_unknown_action_target_still_fails_with_a_pointer():
    project = create_project("names")
    with pytest.raises(DocumentError, match="goto 目标页面不存在"):
        validate_action(project, parse_action("goto:没有这个页面"))


# --------------------------------------------------------------------------- 9. sync-chrome prefixes


def _chrome_project():
    project = create_project("chrome")
    source = _page(project)
    add_page(project, "第二页")
    target = project["pages"][1]
    add_widget(project, widget_defaults("card"), 0, 0, width=224, height=900, widget_id="nav_bg", page_id=source["id"])
    add_widget(
        project,
        widget_defaults("html"),
        0,
        0,
        width=224,
        height=900,
        props={"html": "<div>自定义侧栏</div>"},
        widget_id="custom_side",
        page_id=source["id"],
    )
    add_widget(
        project,
        widget_defaults("text"),
        240,
        20,
        width=200,
        height=30,
        props={"text": "正文"},
        widget_id="content",
        page_id=source["id"],
    )
    return project, source, target


def test_sync_chrome_default_prefixes_only_move_nav_and_topbar():
    project, source, target = _chrome_project()
    report = sync_chrome(project, source["id"], "all")
    assert report["totalCopied"] == 1
    assert [widget["id"] for widget in target["widgets"]][0].startswith("nav_")


def test_sync_chrome_accepts_custom_prefixes_and_explicit_ids():
    project, source, target = _chrome_project()
    report = sync_chrome(project, source["id"], "all", prefixes=["custom_"])
    assert report["totalCopied"] == 2
    ids = [widget["id"] for widget in target["widgets"]]
    assert any(widget_id.startswith("custom_") for widget_id in ids)
    assert "content" not in ids

    # --id 精确选择源控件；副本保留 id 作为前缀，重跑 sync 不会叠出第二份。
    project, source, target = _chrome_project()
    report = sync_chrome(project, source["id"], "all", ids=["content"])
    assert report["totalCopied"] == 2  # nav_ 默认仍同步，content 额外加上
    assert any(widget["id"].startswith("content_") for widget in target["widgets"])
    again = sync_chrome(project, source["id"], "all", ids=["content"])
    assert again["totalCopied"] == 2
    assert len(target["widgets"]) == 2


def test_sync_chrome_without_matching_widgets_says_how_to_fix_it():
    project = create_project("empty")
    with pytest.raises(DocumentError, match="--prefix"):
        sync_chrome(project, _page(project)["id"])


def test_cli_sync_chrome_prefix_flag(tmp_path):
    target = new_project(tmp_path)
    payload(invoke(["page", "add", "第二页"]))
    project = get_session().open_path(str(target))
    source = _page(project)
    add_widget(
        project,
        widget_defaults("html"),
        0,
        0,
        width=224,
        height=900,
        props={"html": "<div>侧栏</div>"},
        widget_id="custom_side",
        page_id=source["id"],
    )
    get_session().save_session()
    result = payload(invoke(["project", "sync-chrome", "--from", source["id"], "--prefix", "custom_"]))
    assert result["totalCopied"] == 1
    assert "custom_" in result["prefixes"]


# --------------------------------------------------------------------------- 10. outline / diff


def test_project_outline_lists_pages_types_and_actions():
    project = create_project("outline")
    page = _page(project)
    add_widget(project, widget_defaults("text"), 0, 0, width=100, height=30, props={"text": "标题"}, page_id=page["id"])
    add_widget(project, widget_defaults("button"), 0, 40, width=100, height=36, props={"text": "按钮"}, page_id=page["id"])
    outline = project_outline(project)
    assert outline["pageCount"] == 1
    assert outline["widgetCount"] == 2
    assert outline["pages"][0]["types"] == {"button": 1, "text": 1}
    assert [widget["type"] for widget in outline["pages"][0]["widgets"]] == ["text", "button"]
    assert "widgets" not in project_outline(project, include_widgets=False)["pages"][0]


def test_project_diff_reports_added_removed_and_changed_widgets():
    before = create_project("diff")
    page = _page(before)
    kept = add_widget(before, widget_defaults("text"), 0, 0, width=100, height=30, props={"text": "旧"}, page_id=page["id"])
    add_widget(before, widget_defaults("text"), 0, 40, width=100, height=30, widget_id="gone", props={"text": "删"}, page_id=page["id"])

    after = json.loads(json.dumps(before))
    after["pages"][0]["widgets"] = [widget for widget in after["pages"][0]["widgets"] if widget["id"] != "gone"]
    after["pages"][0]["widgets"][0]["props"]["text"] = "新"
    add_widget(after, widget_defaults("button"), 0, 80, width=100, height=36, widget_id="added", props={"text": "加"}, page_id=after["pages"][0]["id"])

    diff = diff_projects(before, after)
    assert diff["same"] is False
    assert diff["counts"]["widgetsAdded"] == 1
    assert diff["counts"]["widgetsRemoved"] == 1
    assert diff["counts"]["widgetsChanged"] == 1
    changed = diff["widgets"]["changed"][0]
    assert changed["id"] == kept["id"]
    assert changed["changes"]["props"] == {"before": {"text": "旧"}, "after": {"text": "新"}}
    brief = diff_projects(before, after, brief=True)
    assert brief["widgets"]["changed"][0]["changes"] == ["props"]


def test_project_diff_detects_page_rename_and_resize():
    before = create_project("diff")
    after = json.loads(json.dumps(before))
    after["pages"][0]["name"] = "改名"
    after["pages"][0]["width"] = 1200
    diff = diff_projects(before, after)
    assert diff["counts"]["pagesChanged"] == 1
    assert diff["pages"]["changed"][0]["changes"]["name"] == {"before": "首页", "after": "改名"}
    assert diff["pages"]["changed"][0]["changes"]["width"] == {"before": 1440, "after": 1200}


def test_cli_project_diff_reads_two_files(tmp_path):
    target = new_project(tmp_path)
    before = tmp_path / "before.json"
    before.write_text(target.read_text(encoding="utf-8"), encoding="utf-8")
    payload(invoke(["page", "add", "第二页"]))
    result = payload(invoke(["project", "diff", str(before), str(target)]))
    assert result["counts"]["pagesAdded"] == 1
    assert result["pages"]["added"][0]["pageName"] == "第二页"


def test_cli_project_outline_no_widgets(tmp_path):
    target = new_project(tmp_path)
    result = payload(invoke(["project", "outline", "--no-widgets", "--project", str(target)]))
    assert "widgets" not in result["pages"][0]


# --------------------------------------------------------------------------- 11. resolve_page_id


def test_resolve_page_id_accepts_names_and_reports_ambiguity():
    project = create_project("names")
    add_page(project, "重复")
    add_page(project, "重复")
    with pytest.raises(DocumentError, match="名称不唯一"):
        resolve_page_id(project, "重复")
    with pytest.raises(DocumentError, match="页面不存在"):
        resolve_page_id(project, "没有")
    assert resolve_page_id(project, "首页") == _page(project)["id"]
