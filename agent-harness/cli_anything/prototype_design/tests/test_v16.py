"""v1.6：表格内容盒契约、多目标动作、项目级 CSS、批量锚点与截图。

这些用例守住的是“看起来没问题、导出却溢出/失效”的那类边界：
表格边框与表头高度、操作列文案宽度、toggle 多目标、customCss 保留。
"""

from __future__ import annotations

import html
import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from cli_anything.prototype_design.core.actions import (
    action_targets,
    dangling_actions,
    parse_action,
    validate_action,
)
from cli_anything.prototype_design.core.batch import apply_batch
from cli_anything.prototype_design.core.project import (
    DocumentError,
    create_project,
    save_project,
    set_custom_css,
    validate_project,
)
from cli_anything.prototype_design.core.session import get_session
from cli_anything.prototype_design.core.scaffold import add_modal
from cli_anything.prototype_design.core.validate import (
    _table_column_widths,
    parse_render_overflow,
    style_inset,
    table_cell_padding_y,
    table_header_height,
    table_required_height,
    validate_design,
)
from cli_anything.prototype_design.core.widgets import add_widget, set_widget
from cli_anything.prototype_design.prototype_design_cli import cli
from cli_anything.prototype_design.utils.node_backend import render_html, widget_defaults


def test_style_inset_reads_border_and_padding():
    assert style_inset(None) == (0.0, 0.0)
    assert style_inset({"border": "1px solid #e5e7eb"}) == (2.0, 2.0)
    assert style_inset({"padding": "4px 10px"}) == (20.0, 8.0)
    assert style_inset({"border": "2px solid #ddd", "padding": 6}) == (16.0, 16.0)
    assert style_inset({"boxSizing": "content-box", "border": "1px solid #ddd"}) == (0.0, 0.0)


def test_table_header_height_follows_cell_padding():
    assert table_header_height({}) == 36  # 8*2 + 13*1.5 = 35.5 → 36
    assert table_header_height({"headerHeight": 34, "cellPadding": 12}) == 44
    assert table_header_height({"headerHeight": 48, "cellPadding": 12}) == 48
    assert table_header_height({}, {"fontSize": 16}) == 40
    assert table_cell_padding_y({"cellPadding": "8px 12px"}) == 8
    assert table_cell_padding_y({"cellPadding": "6px 12px 10px 14px"}) == 8


def test_table_required_height_adds_inset_and_real_header():
    props = {"rows": [["1"], ["2"]], "headerHeight": 34, "rowHeight": 40, "cellPadding": 12}
    assert table_required_height(props) == 44 + 2 * 40 + 2
    assert table_required_height(props, {"border": "1px solid #ddd"}) == 44 + 2 * 40 + 2 + 2


def test_table_column_widths_subtract_border():
    widget = {
        "width": 400,
        "style": {"border": "1px solid #ddd"},
        "props": {"columns": ["a", "b"], "columnWidths": [100, 100], "columnWidthMode": "px"},
    }
    widths = _table_column_widths(widget)
    assert widths == [100, 298]
    assert sum(widths) == 398


# --------------------------------------------------------------------------- helpers


def _add(project, kind, x=10, y=10, width=120, height=40, **kwargs):
    return add_widget(
        project, widget_defaults(kind), x, y, width=width, height=height, **kwargs
    )


def _widget(project, widget_id):
    for page in project["pages"]:
        for widget in page.get("widgets") or []:
            if widget["id"] == widget_id:
                return widget
    raise AssertionError(f"widget not found: {widget_id}")


def _invoke(args):
    result = CliRunner().invoke(cli, ["--json", *args])
    text = (result.output or "").strip() or (result.stderr or "").strip()
    assert text, "命令没有任何输出"
    return json.loads(text)


# --------------------------------------------------------------------------- actions


def test_toggle_action_accepts_several_targets():
    multi = parse_action("toggle:one,two")
    assert multi == {"type": "toggle", "targetId": "one", "targetIds": ["one", "two"]}
    assert action_targets(multi) == ["one", "two"]
    from_json = parse_action('{"type":"toggle","targetIds":["x","y"]}')
    assert from_json["targetIds"] == ["x", "y"]
    # 单目标保持旧形状，老项目与老读法都不受影响。
    assert parse_action("toggle:one") == {"type": "toggle", "targetId": "one"}
    assert action_targets(parse_action("toggle:one")) == ["one"]


def test_validate_action_resolves_names_for_every_toggle_target():
    project = create_project("multi-toggle")
    page = project["pages"][0]
    _add(project, "card", widget_id="panel_a", name="面板 A", props={"title": "", "content": ""})
    _add(project, "card", widget_id="panel_b", name="面板 B", props={"title": "", "content": ""})
    action = validate_action(project, parse_action("toggle:面板 A,面板 B"))
    assert action["targetIds"] == ["panel_a", "panel_b"]
    assert action["targetId"] == "panel_a"


def test_dangling_actions_check_every_toggle_target():
    project = create_project("dangling-multi")
    page = project["pages"][0]
    _add(project, "card", widget_id="overlay", props={"title": "", "content": ""})
    _add(project, "card", widget_id="panel", props={"title": "", "content": ""})
    _add(project, "button", widget_id="open", props={"text": "打开"}, action=parse_action("toggle:overlay,panel"))
    page["widgets"] = [widget for widget in page["widgets"] if widget["id"] != "panel"]
    rows = dangling_actions(project)
    assert len(rows) == 1
    assert rows[0]["targetIds"] == ["overlay", "panel"]
    assert rows[0]["targetId"] == "overlay"


def test_hidden_widgets_round_trip_and_toggle():
    project = create_project("hidden")
    _add(project, "button", widget_id="open", props={"text": "打开"})
    _add(project, "card", widget_id="panel", hidden=True, props={"title": "", "content": ""})
    assert _widget(project, "panel")["style"]["display"] == "none"
    set_widget(project, "panel", hidden=False, page_id=None)
    assert "display" not in _widget(project, "panel")["style"]
    set_widget(project, "panel", hidden=True, page_id=None)
    assert _widget(project, "panel")["style"]["display"] == "none"


def test_scaffold_modal_is_hidden_and_closes_with_one_multi_target_action():
    project = create_project("modal")
    result = add_modal(project, title="删除项目", text="删除后不可恢复。")
    widgets = {widget["id"]: widget for widget in project["pages"][0]["widgets"]}
    assert len(result["widgetIds"]) == 6
    for widget_id in result["widgetIds"]:
        assert widgets[widget_id]["style"]["display"] == "none"
    buttons = [widgets[widget_id] for widget_id in result["widgetIds"] if widgets[widget_id]["type"] == "button"]
    assert len(buttons) == 2
    for button in buttons:
        assert action_targets(button["action"]) == result["widgetIds"]
    assert validate_design(project)["ok"] is True


# --------------------------------------------------------------------------- project css


def test_custom_css_is_preserved_and_exported():
    project = create_project("css")
    set_custom_css(project, "  .w-text{color:#123456}  ")
    document = validate_project(project)
    assert document["customCss"] == ".w-text{color:#123456}"
    page_html = render_html(document)
    assert 'project-custom-css' in page_html
    assert ".w-text{color:#123456}" in page_html
    set_custom_css(project, "   ")
    assert "customCss" not in validate_project(project)


def test_project_css_cli_set_show_clear(tmp_path):
    target = tmp_path / "app.json"
    save_project(str(target), create_project("css-cli"))
    get_session().open_path(str(target))
    assert _invoke(["project", "css", "--set", ".a{color:red}"])["customCss"] == ".a{color:red}"
    assert _invoke(["project", "css", "--show"])["customCss"] == ".a{color:red}"
    assert json.loads(target.read_text(encoding="utf-8"))["customCss"] == ".a{color:red}"
    assert _invoke(["project", "css", "--clear"])["customCss"] == ""
    assert "customCss" not in json.loads(target.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- batch


def test_batch_names_anchors_and_hidden():
    project = create_project("batch")
    page = project["pages"][0]
    result = apply_batch(
        project,
        [
            {"op": "add", "type": "input", "id": "name", "x": 40, "y": 40, "width": 300,
             "height": 38, "name": "项目名称"},
            {"op": "add", "type": "input", "id": "dir", "below": "name", "gap": 20,
             "width": 300, "height": 38},
            {"op": "add", "type": "input", "id": "port", "rightOf": "dir", "gap": 16},
            {"op": "add", "type": "card", "id": "panel", "x": 0, "y": 0, "width": 200,
             "height": 100, "hidden": True, "props": {"title": "", "content": ""}},
        ],
        widget_defaults,
    )
    assert result["failed"] == 0
    assert _widget(project, "name")["name"] == "项目名称"
    assert (_widget(project, "dir")["x"], _widget(project, "dir")["y"]) == (40, 98)
    assert (_widget(project, "port")["x"], _widget(project, "port")["y"]) == (356, 98)
    assert _widget(project, "panel")["style"]["display"] == "none"


def test_batch_anchor_reports_missing_target():
    project = create_project("batch-missing")
    with pytest.raises(DocumentError) as error:
        apply_batch(
            project,
            [{"op": "add", "type": "input", "id": "b", "below": "nope", "width": 100, "height": 38}],
            widget_defaults,
        )
    assert "锚点控件不存在" in str(error.value)


# --------------------------------------------------------------------------- diagnostics


def test_render_overflow_keeps_the_widest_cell():
    payload = [{"id": "tbl", "pageId": "p", "dy": 0, "dx": 167, "cells": [{"row": 0, "col": 2, "dx": 167}]}]
    dom = f'<body data-render-overflow="{html.escape(json.dumps(payload))}"></body>'
    rows = parse_render_overflow(dom)
    assert rows and rows[0]["cells"][0]["col"] == 2
    assert rows[0]["cells"][0]["dx"] == 167


def test_hidden_widgets_do_not_trigger_overlap_or_empty_text():
    project = create_project("hidden-validate")
    page = project["pages"][0]
    _add(project, "table", x=40, y=40, width=400, height=200,
         props={"columns": ["A", "B"], "rows": [["a", "b"]]})
    # 遮罩盖住表格，但它是隐藏的：不该报 overlapping。
    _add(project, "card", x=0, y=0, width=1440, height=900, hidden=True,
         props={"title": "", "content": ""})
    # 纯图标按钮没有文案，但有 icon：不该报 empty_text。
    _add(project, "button", x=40, y=260, width=36, height=36,
         props={"text": "", "icon": "Bell"})
    report = validate_design(project, overlap=True)
    codes = [issue["code"] for issue in report["issues"]]
    assert "overlapping" not in codes
    assert "empty_text" not in codes
