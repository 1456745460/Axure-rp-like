"""Tests for the v1.1 additions: layout helpers, validation, scaffolds and find/upsert."""

from __future__ import annotations

from cli_anything.prototype_design.core.layout import align_widgets, distribute_widgets, grid_widgets
from cli_anything.prototype_design.core.project import create_project
from cli_anything.prototype_design.core.scaffold import add_stats, add_table_block, scaffold_admin
from cli_anything.prototype_design.core.validate import validate_design
from cli_anything.prototype_design.core.widgets import add_widget, find_widgets, upsert_widget
from cli_anything.prototype_design.utils.node_backend import widget_defaults


def _project():
    project = create_project("layout-test")
    page = project["pages"][0]
    ids = []
    for label, x, y in (("A", 100, 100), ("B", 300, 140), ("C", 500, 100)):
        widget = add_widget(
            project,
            widget_defaults("text"),
            x,
            y,
            props={"text": label},
            width=120,
            height=30,
            page_id=page["id"],
        )
        ids.append(widget["id"])
    return project, page, ids


def test_add_widget_accepts_explicit_size_and_id_without_resize():
    project, page, _ = _project()
    widget = add_widget(
        project,
        widget_defaults("button"),
        40,
        50,
        props={"text": "保存"},
        width=160,
        height=44,
        widget_id="save_btn",
        page_id=page["id"],
    )
    assert widget["id"] == "save_btn"
    assert (widget["width"], widget["height"]) == (160, 44)
    assert (widget["x"], widget["y"]) == (40, 50)


def test_find_widgets_matches_text_and_type():
    project, page, _ = _project()
    assert len(find_widgets(project, text="B", page_id=page["id"])) == 1
    assert len(find_widgets(project, type="text", page_id=page["id"])) == 3
    assert find_widgets(project, text="不存在", page_id=page["id"]) == []


def test_upsert_is_idempotent_and_updates_in_place():
    project, page, _ = _project()
    before = len(page["widgets"])
    upsert_widget(project, widget_defaults("text"), "stable_1", 10, 10, props={"text": "一"}, width=100, page_id=page["id"])
    second = upsert_widget(project, widget_defaults("text"), "stable_1", 60, 70, props={"text": "二"}, width=140, page_id=page["id"])
    assert len(page["widgets"]) == before + 1
    assert (second["x"], second["y"], second["width"]) == (60, 70, 140)
    assert second["props"]["text"] == "二"


def test_align_left_uses_selection_bounds_and_clamps_to_page():
    project, page, ids = _project()
    result = align_widgets(project, ids, "left", page_id=page["id"])
    assert len(result["moved"]) == 2  # 最左的那个本来就在目标位置
    assert {widget["x"] for widget in page["widgets"] if widget["id"] in ids} == {100}


def test_align_to_page_center_is_centered():
    project, page, ids = _project()
    align_widgets(project, ids, "center", page_id=page["id"], reference="page")
    for widget in page["widgets"]:
        if widget["id"] in ids:
            assert widget["x"] == round((page["width"] - widget["width"]) / 2)


def test_distribute_without_gap_keeps_the_ends_fixed():
    project, page, ids = _project()
    before = {widget["id"]: widget["x"] for widget in page["widgets"]}
    distribute_widgets(project, ids, "horizontal", page_id=page["id"])
    after = {widget["id"]: widget["x"] for widget in page["widgets"]}
    assert after[ids[0]] == before[ids[0]]
    assert after[ids[-1]] == before[ids[-1]]
    assert before[ids[0]] < after[ids[1]] < after[ids[-1]]


def test_grid_gives_each_column_the_same_width():
    project, page, ids = _project()
    result = grid_widgets(project, ids, 3, page_id=page["id"], gap=24, area={"x": 0, "y": 0, "width": 900, "height": 400})
    widths = {widget["width"] for widget in page["widgets"] if widget["id"] in ids}
    assert widths == {result["cellWidth"]}
    assert result["cellWidth"] == round((900 - 48) / 3)


def test_validate_reports_out_of_bounds_and_clipped_tables():
    project, page, ids = _project()
    for widget in page["widgets"]:
        if widget["id"] == ids[0]:
            widget["width"] = 2000
    table = add_widget(
        project,
        widget_defaults("table"),
        300,
        700,
        width=400,
        height=60,
        props={"autoHeight": False},
        page_id=page["id"],
    )
    report = validate_design(project)
    codes = {issue["code"] for issue in report["issues"]}
    assert "out_of_bounds" in codes
    assert "table_clipped" in codes
    assert report["ok"] is False
    assert any(issue["widgetId"] == table["id"] for issue in report["issues"])


def test_validate_passes_on_a_clean_scaffolded_page():
    project = create_project("clean")
    result = scaffold_admin(project, name="项目集", nav=["项目集", "服务器"], active="项目集")
    page = next(page for page in project["pages"] if page["id"] == result["page"])
    add_stats(project, x=256, y=184, width=1136, count=2, labels=["全部", "运行中"], values=["4", "2"], page_id=page["id"])
    add_table_block(
        project,
        x=256,
        y=416,
        width=1136,
        columns=["名称", "类型"],
        rows=[["fast-web", "Vite"], ["api", "Spring Boot"]],
        column_widths=[200, 120],
        page_id=page["id"],
    )
    report = validate_design(project)
    assert report["ok"] is True, report["issues"]


def test_scaffold_admin_reports_content_region():
    project = create_project("scaffold")
    result = scaffold_admin(project, name="项目集", nav=["项目集", "服务器"], active="服务器")
    assert result["content"]["x"] == 224
    assert result["content"]["y"] == 72
    assert result["activeNav"] == "服务器"
    page = next(page for page in project["pages"] if page["id"] == result["page"])
    assert project["currentPageId"] == page["id"]
    assert len(page["widgets"]) > 5
