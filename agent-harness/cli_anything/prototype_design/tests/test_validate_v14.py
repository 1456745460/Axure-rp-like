"""v1.4 校验层：severity、表格单元格折行、悬挂 action、allow-layer、分桶重叠与 --render。

这些用例全部用纯字典构造控件，不依赖 Node / Chrome，只有 ``dump_dom`` /
``validate_render`` 的两条走 monkeypatch 的单元测试例外。
"""

from __future__ import annotations

import html
import inspect
import json
import random
import time
from pathlib import Path

from cli_anything.prototype_design.core import validate as validate_module
from cli_anything.prototype_design.core.project import create_project
from cli_anything.prototype_design.core.validate import (
    estimated_text_height,
    parse_render_overflow,
    validate_design,
    validate_render,
)
from cli_anything.prototype_design.utils import browser as browser_tools
from cli_anything.prototype_design.utils.browser import dump_dom


def _page(project):
    return project["pages"][0]


def _widget(
    page,
    kind,
    x,
    y,
    width,
    height,
    *,
    wid=None,
    props=None,
    style=None,
    z_index=None,
    action=None,
):
    widget = {
        "id": wid or f"{kind}_{len(page['widgets']) + 1}",
        "type": kind,
        "name": kind,
        "x": x,
        "y": y,
        "width": width,
        "height": height,
        "props": dict(props or {}),
        "style": dict(style or {}),
        "zIndex": z_index if z_index is not None else len(page["widgets"]) + 1,
    }
    if action is not None:
        widget["action"] = action
    page["widgets"].append(widget)
    return widget


def _codes(report):
    return [issue["code"] for issue in report["issues"]]


def _issues(report, code):
    return [issue for issue in report["issues"] if issue["code"] == code]


def test_issue_severity_and_counts():
    project = create_project("severity")
    page = _page(project)
    _widget(page, "button", 10, 10, 100, 36, props={"text": "保存"})
    _widget(page, "button", 1500, 10, 100, 36, props={"text": "越界"})
    _widget(page, "text", 10, 60, 120, 24, props={"text": ""})

    report = validate_design(project)
    assert set(report) == {"ok", "issueCount", "errorCount", "warningCount", "issues"}
    assert report["issueCount"] == len(report["issues"]) == 2
    assert report["errorCount"] == 1
    assert report["warningCount"] == 1
    assert report["ok"] is False
    assert {issue["severity"] for issue in report["issues"]} == {"error", "warning"}
    assert [issue["severity"] for issue in report["issues"]] == ["error", "warning"]
    assert all("severity" in issue for issue in report["issues"])
    # 未开启重叠检查时旧字段保持不变。
    assert "ignoredOverlaps" not in report


def test_ok_only_means_no_error():
    project = create_project("warnings")
    page = _page(project)
    _widget(page, "text", 10, 10, 120, 24, props={"text": ""})
    report = validate_design(project)
    assert report["ok"] is True
    assert report["errorCount"] == 0
    assert report["warningCount"] == 1
    assert report["issueCount"] == 1


def test_text_overflow_severity_splits_at_two_pixels():
    project = create_project("text")
    page = _page(project)
    needed = estimated_text_height("短", 100, 10)
    assert needed == 23
    _widget(page, "text", 10, 10, 100, needed - 1, props={"text": "短"}, style={"fontSize": 10})
    report = validate_design(project)
    [warning] = _issues(report, "text_overflow")
    assert warning["severity"] == "warning"
    assert report["ok"] is True
    assert report["warningCount"] == 1

    project = create_project("text-error")
    page = _page(project)
    _widget(page, "text", 10, 10, 100, 10, props={"text": "短"}, style={"fontSize": 10})
    report = validate_design(project)
    [error] = _issues(report, "text_overflow")
    assert error["severity"] == "error"
    assert report["ok"] is False


def test_table_row_overflow_reports_wrapped_cell():
    path_text = r"C:\Users\dev\apache-maven-3.9.6\conf\settings.xml"
    project = create_project("table")
    page = _page(project)
    table = _widget(
        page,
        "table",
        40,
        40,
        400,
        400,
        wid="paths",
        props={
            "columns": ["路径", "说明"],
            "rows": [[path_text, "Maven 配置"], ["/usr/local/bin/node", "Node"]],
            "columnWidths": [160, 240],
            "columnWidthMode": "px",
            "rowHeight": 44,
            "headerHeight": 34,
            "autoHeight": True,
        },
    )
    expected = estimated_text_height(path_text, 160 - 16, 13)
    assert expected > 44 + 1
    report = validate_design(project)
    [issue] = _issues(report, "table_row_overflow")
    assert issue["severity"] == "error"
    assert issue["widgetId"] == table["id"]
    assert f"单元格折行需要 {expected}px，rowHeight=44" in issue["message"]
    assert report["ok"] is False

    # 同样的几何，单元格文字放得下时不报。
    clean = create_project("table-clean")
    clean_page = _page(clean)
    _widget(
        clean_page,
        "table",
        40,
        40,
        400,
        400,
        props={
            "columns": ["路径", "说明"],
            "rows": [["/opt/node", "Node"], ["/opt/maven", "Maven"]],
            "columnWidths": [160, 240],
            "columnWidthMode": "px",
            "rowHeight": 44,
            "headerHeight": 34,
            "autoHeight": True,
        },
    )
    assert "table_row_overflow" not in _codes(validate_design(clean))


def test_table_row_overflow_percent_and_average_column_widths():
    long_text = "构建脚本 " * 18
    project = create_project("percent")
    page = _page(project)
    _widget(
        page,
        "table",
        20,
        20,
        600,
        400,
        props={
            "columns": ["命令", "输出", "备注"],
            "rows": [[long_text, "ok", "-"]],
            "columnWidths": [20, 30, 50],
            "columnWidthMode": "%",
            "rowHeight": 40,
            "autoHeight": True,
        },
    )
    assert "table_row_overflow" in _codes(validate_design(project))

    average = create_project("average")
    average_page = _page(average)
    _widget(
        average_page,
        "table",
        20,
        20,
        600,
        400,
        props={"columns": ["a", "b"], "rows": [[long_text, "b"]], "rowHeight": 40, "autoHeight": True},
    )
    [issue] = _issues(validate_design(average), "table_row_overflow")
    assert issue["severity"] == "error"


def test_dangling_action_reports_missing_goto_and_toggle():
    project = create_project("actions")
    page = _page(project)
    target = _widget(page, "text", 10, 10, 160, 40, wid="target", props={"text": "面板"})
    _widget(
        page,
        "button",
        10,
        100,
        100,
        36,
        wid="goto_missing",
        props={"text": "去"},
        action={"type": "goto", "targetId": "page_missing"},
    )
    _widget(
        page,
        "button",
        10,
        150,
        100,
        36,
        wid="toggle_missing",
        props={"text": "开"},
        action={"type": "toggle", "targetId": "widget_missing"},
    )
    _widget(
        page,
        "button",
        10,
        200,
        100,
        36,
        wid="goto_ok",
        props={"text": "去"},
        action={"type": "goto", "targetId": page["id"]},
    )
    _widget(
        page,
        "button",
        10,
        250,
        100,
        36,
        wid="toggle_ok",
        props={"text": "开"},
        action={"type": "toggle", "targetId": target["id"]},
    )
    _widget(page, "button", 10, 300, 100, 36, wid="back_ok", props={"text": "回"}, action={"type": "back"})

    report = validate_design(project)
    dangling = _issues(report, "dangling_action")
    assert [issue["widgetId"] for issue in dangling] == ["goto_missing", "toggle_missing"]
    assert {issue["severity"] for issue in dangling} == {"error"}
    assert "goto 目标页面不存在：page_missing" in dangling[0]["message"]
    assert "toggle 目标控件不存在：widget_missing" in dangling[1]["message"]
    assert report["ok"] is False

    # 目标和页面补齐后自动消失。
    _widget(page, "button", 200, 100, 100, 36, wid="widget_missing", props={"text": "补"})
    project["pages"].append(
        {
            "id": "page_missing",
            "name": "补齐",
            "width": 1440,
            "height": 900,
            "widgets": [],
        }
    )
    assert _issues(validate_design(project), "dangling_action") == []


def test_allow_layer_exempts_interactive_above_container():
    project = create_project("layer")
    page = _page(project)
    _widget(page, "table", 100, 100, 400, 200, wid="table", props={"columns": ["a"], "rows": [["1"]]}, z_index=1)
    _widget(page, "button", 120, 120, 80, 30, wid="button", props={"text": "编辑"}, z_index=5)

    plain = validate_design(project, overlap=True)
    [overlap] = _issues(plain, "overlapping")
    assert overlap["severity"] == "warning"
    assert overlap["widgetId"] == "button"
    assert plain["ignoredOverlaps"] == 0

    layered = validate_design(project, overlap=True, allow_layer=True)
    assert _issues(layered, "overlapping") == []
    assert layered["ignoredOverlaps"] == 1
    assert layered["ok"] is True

    # zIndex 没拉开（交互控件没有真正浮在底板上）时仍然报重叠。
    page["widgets"][1]["zIndex"] = 1
    assert _issues(validate_design(project, overlap=True, allow_layer=True), "overlapping")
    # 交互控件在底板下方也不是"刻意叠加"。
    page["widgets"][1]["zIndex"] = 0
    assert _issues(validate_design(project, overlap=True, allow_layer=True), "overlapping")


def test_ignore_widgets_skips_overlap_only():
    project = create_project("ignore")
    page = _page(project)
    _widget(page, "text", 10, 10, 200, 40, wid="a", props={"text": "甲"})
    _widget(page, "text", 20, 20, 200, 40, wid="b", props={"text": "乙"})
    _widget(page, "text", 1400, 600, 200, 40, wid="outside", props={"text": "越界"})

    report = validate_design(project, overlap=True, ignore_widgets=["a"])
    assert _issues(report, "overlapping") == []
    assert report["ignoredOverlaps"] == 0

    ignored = validate_design(project, overlap=True, ignore_widgets=["outside"])
    assert "out_of_bounds" in _codes(ignored)
    assert ignored["errorCount"] == 1
    # 其它控件之间的重叠照常报告。
    assert [issue["widgetId"] for issue in _issues(ignored, "overlapping")] == ["b"]


def test_container_flags_still_control_overlap_reporting():
    project = create_project("containers")
    page = _page(project)
    _widget(page, "card", 100, 100, 300, 160, props={"title": "指标", "content": "4 个"})
    _widget(page, "text", 108, 108, 200, 40, props={"text": "全部项目"})

    aware = validate_design(project, overlap=True)
    assert _issues(aware, "overlapping") == []
    assert aware["ignoredOverlaps"] == 1

    # --ignore-containers 跳过容器参与的对（并计数），--no-container-aware 才把它当重叠。
    loose = validate_design(project, overlap=True, ignore_containers=True)
    assert _issues(loose, "overlapping") == []
    assert loose["ignoredOverlaps"] == 1
    strict = validate_design(project, overlap=True, container_aware=False)
    [overlap] = _issues(strict, "overlapping")
    assert overlap["widgetId"] == "text_2"


CONTAINER_TYPES = ("card", "container", "dialog", "messagebox", "html")


def _intersects(first, second):
    return (
        first["x"] < second["x"] + second["width"]
        and first["x"] + first["width"] > second["x"]
        and first["y"] < second["y"] + second["height"]
        and first["y"] + first["height"] > second["y"]
    )


def _contains(outer, inner):
    return (
        outer["x"] <= inner["x"]
        and outer["y"] <= inner["y"]
        and inner["x"] + inner["width"] <= outer["x"] + outer["width"]
        and inner["y"] + inner["height"] <= outer["y"] + outer["height"]
    )


def _is_containment(first, second):
    if first["type"] in CONTAINER_TYPES and _contains(first, second):
        return True
    return second["type"] in CONTAINER_TYPES and _contains(second, first)


def _is_content(widget):
    props = widget.get("props") or {}
    if widget["type"] == "card" and not str(props.get("title") or "").strip() and not str(props.get("content") or "").strip():
        return False
    if widget["type"] == "text" and not str(props.get("text") or "").strip():
        return False
    return widget["type"] != "divider"


def _pairwise_reference(widgets):
    """旧 O(n²) 实现：返回 (重叠对, 容器包含对数)，顺序与旧实现一致。"""
    overlapping, contained = [], 0
    for index, first in enumerate(widgets):
        for second in widgets[index + 1 :]:
            if not (_intersects(first, second) and _is_content(first) and _is_content(second)):
                continue
            if _is_containment(first, second):
                contained += 1
                continue
            overlapping.append((first["id"], second["id"]))
    return overlapping, contained


def test_bucketed_overlap_matches_pairwise_reference():
    project = create_project("grid")
    page = _page(project)
    random.seed(11)
    for index in range(200):
        kind = "card" if index % 5 == 0 else "text"
        props = {"title": f"卡片{index}"} if kind == "card" else {"text": f"文字{index}"}
        _widget(
            page,
            kind,
            random.randrange(0, 1300),
            random.randrange(0, 820),
            random.randrange(40, 260),
            random.randrange(28, 160),
            wid=f"w{index}",
            props=props,
        )
    expected, expected_contained = _pairwise_reference(page["widgets"])
    assert len(expected) > 100

    report = validate_design(project, overlap=True)
    actual = []
    for issue in report["issues"]:
        if issue["code"] != "overlapping":
            continue
        first_id = issue["message"].split("与 ", 1)[1].split(" 重叠", 1)[0]
        actual.append((first_id, issue["widgetId"]))
    assert actual == expected
    assert report["ignoredOverlaps"] == expected_contained


def test_overlap_500_widgets_is_fast():
    project = create_project("sweep")
    page = _page(project)
    for row in range(20):
        for column in range(25):
            _widget(page, "text", column * 50, row * 40, 40, 30, wid=f"t_{row}_{column}", props={"text": "x"})
    assert len(page["widgets"]) == 500

    started = time.perf_counter()
    report = validate_design(project, overlap=True)
    elapsed = time.perf_counter() - started
    assert report["issueCount"] == 0, report["issues"]
    assert report["ok"] is True
    # 旧实现要比较 12.4 万对；分桶后应远低于 2 秒（CI 上留足余量）。
    assert elapsed < 2.0, f"500 控件重叠检测耗时 {elapsed:.2f}s"


def test_browser_helpers_keep_their_signatures():
    assert list(inspect.signature(browser_tools.find_browser).parameters) == ["override"]
    assert list(inspect.signature(browser_tools.screenshot).parameters) == [
        "browser",
        "html_path",
        "target_path",
        "width",
        "height",
        "scale",
        "timeout",
    ]
    assert list(inspect.signature(dump_dom).parameters) == ["browser", "html_path", "timeout"]


def test_dump_dom_builds_headless_chrome_command(monkeypatch, tmp_path):
    html_path = tmp_path / "index.html"
    html_path.write_text("<!doctype html><html><body></body></html>", encoding="utf-8")
    captured = {}

    class Completed:
        returncode = 0
        stdout = '<html><body data-render-overflow="[]"></body></html>'
        stderr = ""

    def fake_run(command, **kwargs):
        captured["command"] = command
        captured["kwargs"] = kwargs
        return Completed()

    monkeypatch.setattr(browser_tools.subprocess, "run", fake_run)
    dom = dump_dom("/fake/chrome", str(html_path), 12)

    command = captured["command"]
    assert command[0] == "/fake/chrome"
    assert "--headless=new" in command
    assert "--disable-gpu" in command
    assert "--virtual-time-budget=1500" in command
    assert "--dump-dom" in command
    assert any(arg.startswith("--user-data-dir=") for arg in command)
    assert command[-1] == html_path.resolve().as_uri()
    assert captured["kwargs"]["timeout"] == 12
    assert dom == Completed.stdout


def test_validate_render_degrades_when_probe_is_missing(monkeypatch):
    captured = {}

    monkeypatch.setattr(validate_module, "find_browser", lambda override=None: "/fake/chrome")

    def fake_render(project, options=None):
        captured["options"] = options
        return "<!doctype html><html><body class=\"bare\"></body></html>"

    monkeypatch.setattr(validate_module, "render_html", fake_render)

    def fake_dump(engine, html_path, timeout=60):
        captured["engine"] = engine
        captured["timeout"] = timeout
        captured["path"] = html_path
        captured["content"] = Path(html_path).read_text(encoding="utf-8")
        return "<html><body class=\"bare\"></body></html>"

    monkeypatch.setattr(validate_module, "dump_dom", fake_dump)

    project = create_project("render")
    report = validate_render(project, timeout=5)
    assert report == {
        "ok": True,
        "overflowCount": 0,
        "overflows": [],
        "method": "headless-chrome",
        "warning": "探针未返回数据",
        "pages": [project["pages"][0]["id"]],
        "concurrency": 1,
    }
    assert captured["options"] == {"probe": True, "bare": True}
    assert captured["engine"] == "/fake/chrome"
    assert captured["timeout"] == 5
    assert "<!doctype html>" in captured["content"]
    # 临时 HTML 用完即删。
    assert not Path(captured["path"]).parent.exists()


def test_validate_render_maps_probe_attribute(monkeypatch):
    rows = [
        {"id": "w1", "pageId": "page_1", "dy": 88, "dx": 0},
        {"id": "w1", "pageId": "page_1", "dy": 90, "dx": 4},
        {"id": "w2", "pageId": "page_1", "dy": 0, "dx": 12},
    ]
    attr = html.escape(json.dumps(rows), quote=True)
    dom = f'<html><body data-render-overflow="{attr}"></body></html>'

    monkeypatch.setattr(validate_module, "find_browser", lambda override=None: "/fake/chrome")
    monkeypatch.setattr(validate_module, "render_html", lambda project, options=None: "<!doctype html>")
    monkeypatch.setattr(validate_module, "dump_dom", lambda engine, html_path, timeout=60: dom)

    report = validate_render(create_project("render"))
    assert report["ok"] is False
    assert report["overflowCount"] == 2
    assert report["method"] == "headless-chrome"
    assert report["overflows"][0] == {
        "pageId": "page_1",
        "widgetId": "w1",
        "dy": 90,
        "dx": 4,
        "severity": "error",
        "code": "render_overflow",
    }
    assert report["overflows"][1]["widgetId"] == "w2"
    assert report["overflows"][1]["dx"] == 12


def test_parse_render_overflow_edge_cases():
    assert parse_render_overflow("<html><body></body></html>") is None
    assert parse_render_overflow('<html><body data-render-overflow="[]"></body></html>') == []
    assert parse_render_overflow('<html><body data-render-overflow="不是 JSON"></body></html>') is None
    assert parse_render_overflow("<html><body data-render-overflow='[]'></body></html>") == []
    parsed = parse_render_overflow(
        "<html><body data-render-overflow='[{&quot;id&quot;:&quot;a&quot;,&quot;pageId&quot;:&quot;p&quot;,"
        "&quot;dy&quot;:3,&quot;dx&quot;:0}]'></body></html>"
    )
    assert parsed == [
        {"pageId": "p", "widgetId": "a", "dy": 3, "dx": 0, "severity": "error", "code": "render_overflow"}
    ]
