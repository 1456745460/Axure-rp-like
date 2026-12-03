"""v1.7：超长控件坐标、batch results id、validate --render 按页与并发。

这些用例守住长图场景下“命令成功但坐标被偷改/结果字段忽然缺失/探针整批卡住”的坑：
- autoHeight 撑高后不再把控件夹到 (0,0)；
- --grow-page 显式把画布撑到控件右下角；
- batch results 两种模式都带 id；
- validate --render 只探指定页、可并发、单页失败不拖垮整次校验。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from cli_anything.prototype_design.core.batch import apply_batch
from cli_anything.prototype_design.core.project import (
    DocumentError,
    add_page,
    create_project,
    save_project,
)
from cli_anything.prototype_design.core.session import get_session
from cli_anything.prototype_design.core.validate import validate_render
from cli_anything.prototype_design.core.widgets import add_widget, move_widget, resize_widget, upsert_widget
from cli_anything.prototype_design.prototype_design_cli import cli
from cli_anything.prototype_design.utils.node_backend import widget_defaults
from cli_anything.prototype_design.core import validate as validate_module
from cli_anything.prototype_design.core import widgets as widgets_module


def _invoke(args):
    result = CliRunner().invoke(cli, ["--json", *args])
    text = (result.output or "").strip() or (result.stderr or "").strip()
    assert text, "命令没有任何输出"
    return json.loads(text), result.exit_code


def _widget(project, widget_id):
    for page in project["pages"]:
        for widget in page.get("widgets") or []:
            if widget["id"] == widget_id:
                return widget
    raise AssertionError(f"widget not found: {widget_id}")


# --------------------------------------------------------------------------- auto height


def test_auto_height_taller_than_page_keeps_requested_y(monkeypatch):
    project = create_project("autofit")
    page = project["pages"][0]
    monkeypatch.setattr(widgets_module, "_auto_height", lambda *args, **kwargs: 1500)

    result = add_widget(
        project,
        widget_defaults("html"),
        40,
        150,
        width=1360,
        height=100,
        widget_id="flow",
        auto_height=True,
    )

    widget = _widget(project, "flow")
    assert widget["y"] == 150
    assert widget["height"] == 1500
    assert result["clamped"] is False
    assert "pageGrown" not in result
    # 默认不动画布：越界交给 validate 报 out_of_bounds。
    assert page["height"] == 900


def test_upsert_auto_height_keeps_existing_y(monkeypatch):
    project = create_project("autofit-upsert")
    page = project["pages"][0]
    add_widget(project, widget_defaults("html"), 40, 150, width=1360, height=100, widget_id="flow")
    monkeypatch.setattr(widgets_module, "_auto_height", lambda *args, **kwargs: 1600)

    result = upsert_widget(project, widget_defaults("html"), "flow", 40, 150, auto_height=True)

    assert _widget(project, "flow")["y"] == 150
    assert _widget(project, "flow")["height"] == 1600
    assert page["height"] == 900
    assert result["clamped"] is False


def test_normal_widget_still_clamps_into_page():
    project = create_project("clamp")
    result = add_widget(
        project, widget_defaults("text"), 1400, 850, width=200, height=100, widget_id="label"
    )
    widget = _widget(project, "label")
    assert result["clamped"] is True
    assert (widget["x"], widget["y"]) == (1240, 800)


def test_resize_larger_than_page_keeps_origin():
    project = create_project("resize")
    add_widget(project, widget_defaults("html"), 40, 150, width=1360, height=100, widget_id="flow")
    resize_widget(project, "flow", 1360, 2000)
    widget = _widget(project, "flow")
    assert widget["height"] == 2000
    assert (widget["x"], widget["y"]) == (40, 150)


def test_move_keeps_coordinate_when_widget_is_wider_than_page():
    project = create_project("move")
    add_widget(project, widget_defaults("html"), 0, 0, width=2000, height=100, widget_id="wide")
    move_widget(project, "wide", 120, 80)
    widget = _widget(project, "wide")
    assert (widget["x"], widget["y"]) == (120, 80)


def test_grow_page_expands_canvas_to_widget_bottom():
    project = create_project("grow")
    page = project["pages"][0]
    result = add_widget(
        project,
        widget_defaults("html"),
        40,
        150,
        width=1360,
        height=1500,
        widget_id="flow",
        grow_page=True,
    )

    assert _widget(project, "flow")["y"] == 150
    assert page["height"] == 1650
    assert page["width"] == 1440
    assert result["pageGrown"] == {"width": 1440, "height": 1650}


def test_grow_page_keeps_page_when_widget_already_fits():
    project = create_project("grow-fit")
    page = project["pages"][0]
    result = add_widget(
        project, widget_defaults("button"), 20, 20, width=120, height=36, widget_id="ok", grow_page=True
    )
    assert page["height"] == 900
    assert "pageGrown" not in result


# --------------------------------------------------------------------------- batch results


def test_batch_results_carry_id_in_both_modes():
    project = create_project("batch-id")
    loud = apply_batch(
        project,
        [{"op": "add", "type": "button", "id": "save", "props": {"text": "保存"}}],
        widget_defaults,
    )
    assert loud["results"][0]["id"] == "save"
    quiet = apply_batch(
        project,
        [{"op": "set", "id": "save", "props": {"text": "保存并关闭"}}],
        widget_defaults,
        quiet=True,
    )
    assert quiet["results"][0]["id"] == "save"


def test_batch_grow_page_expands_canvas():
    project = create_project("batch-grow")
    page = project["pages"][0]
    result = apply_batch(
        project,
        [
            {
                "op": "upsert",
                "type": "html",
                "id": "flow",
                "x": 40,
                "y": 150,
                "width": 1360,
                "height": 1500,
                "growPage": True,
                "props": {"html": "<div>长内容</div>"},
            }
        ],
        widget_defaults,
    )
    assert result["results"][0]["widget"]["pageGrown"]["height"] == 1650
    assert page["height"] == 1650


# --------------------------------------------------------------------------- render control


def test_validate_render_only_probes_selected_pages(monkeypatch):
    project = create_project("render-pages")
    second = add_page(project, "第二页")["page"]
    rendered = []

    def fake_render(doc, options=None):
        rendered.append(doc["currentPageId"])
        return '<html><body data-render-overflow="[]"></body></html>'

    monkeypatch.setattr(validate_module, "find_browser", lambda browser=None: "/fake/chrome")
    monkeypatch.setattr(validate_module, "render_html", fake_render)
    monkeypatch.setattr(
        validate_module, "dump_dom", lambda engine, path, timeout=60: '<body data-render-overflow="[]"></body>'
    )

    result = validate_render(project, page_ids=[second["id"]], concurrency=2)

    assert result["pages"] == [second["id"]]
    assert rendered == [second["id"]]
    assert result["concurrency"] == 1


def test_validate_render_rejects_unknown_page():
    project = create_project("render-unknown")
    with pytest.raises(DocumentError, match="页面不存在"):
        validate_render(project, page_ids=["page_missing"])


def test_validate_render_collects_page_failure_and_continues(monkeypatch):
    project = create_project("render-failure")
    good = project["pages"][0]
    bad = add_page(project, "坏页")["page"]

    def fake_render(doc, options=None):
        return f'<html><body data-page="{doc["currentPageId"]}" data-render-overflow="[]"></body></html>'

    def fake_dump(engine, path, timeout=60):
        content = Path(path).read_text(encoding="utf-8")
        if f'data-page="{bad["id"]}"' in content:
            raise DocumentError("浏览器读取 DOM 超时（1s）")
        return content

    monkeypatch.setattr(validate_module, "find_browser", lambda browser=None: "/fake/chrome")
    monkeypatch.setattr(validate_module, "render_html", fake_render)
    monkeypatch.setattr(validate_module, "dump_dom", fake_dump)

    result = validate_render(project, page_ids=[good["id"], bad["id"]], concurrency=2)

    assert result["ok"] is True
    assert result["overflowCount"] == 0
    assert result["pages"] == [good["id"], bad["id"]]
    assert len(result["failures"]) == 1
    assert result["failures"][0]["pageId"] == bad["id"]
    assert "超时" in result["failures"][0]["error"]


def test_validate_render_counts_concurrency_by_selected_pages(monkeypatch):
    project = create_project("render-concurrency")
    add_page(project, "第二页")
    monkeypatch.setattr(validate_module, "find_browser", lambda browser=None: "/fake/chrome")
    monkeypatch.setattr(validate_module, "render_html", lambda doc, options=None: "<html></html>")
    monkeypatch.setattr(
        validate_module, "dump_dom", lambda engine, path, timeout=60: '<body data-render-overflow="[]"></body>'
    )
    result = validate_render(project, concurrency=8)
    assert result["concurrency"] == 2


# --------------------------------------------------------------------------- CLI


def test_cli_widget_add_grow_page(tmp_path):
    target = tmp_path / "grow-cli.json"
    save_project(str(target), create_project("grow-cli"))
    get_session().open_path(str(target))

    data, code = _invoke(
        [
            "widget",
            "add",
            "html",
            "--id",
            "flow",
            "--x",
            "40",
            "--y",
            "150",
            "--width",
            "1360",
            "--height",
            "1500",
            "--grow-page",
            "--set",
            "html=<div>长内容</div>",
        ]
    )

    assert code == 0
    assert data["widget"]["pageGrown"]["height"] == 1650
    assert json.loads(target.read_text(encoding="utf-8"))["pages"][0]["height"] == 1650


def test_cli_validate_page_filters_static_issues(tmp_path):
    project = create_project("validate-page")
    first = project["pages"][0]
    second = add_page(project, "第二页")["page"]
    add_widget(project, widget_defaults("text"), 20, 20, width=100, height=10, widget_id="a", page_id=first["id"])
    add_widget(project, widget_defaults("text"), 20, 20, width=100, height=10, widget_id="b", page_id=second["id"])
    target = tmp_path / "validate-page.json"
    save_project(str(target), project)
    get_session().open_path(str(target))

    whole, _ = _invoke(["validate"])
    one_page, code = _invoke(["validate", "--page", "第二页"])

    assert whole["issueCount"] == 2
    assert one_page["issueCount"] == 1
    assert one_page["issues"][0]["pageId"] == second["id"]
    assert code == 0


def test_cli_validate_unknown_page_errors(tmp_path):
    target = tmp_path / "validate-unknown.json"
    save_project(str(target), create_project("validate-unknown"))
    get_session().open_path(str(target))

    result = CliRunner().invoke(cli, ["--json", "validate", "--page", "不存在的页"])
    assert result.exit_code == 1
    payload = json.loads((result.output or "").strip() or (result.stderr or "").strip())
    assert payload["ok"] is False
    assert "页面不存在" in payload["error"]
