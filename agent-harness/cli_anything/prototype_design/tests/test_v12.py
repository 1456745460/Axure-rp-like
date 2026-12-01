"""Tests for v1.2: batch writes, duplicate/stack, and table cell objects."""

from __future__ import annotations

from cli_anything.prototype_design.core.batch import apply_batch
from cli_anything.prototype_design.core.layout import duplicate_widgets, stack_widgets
from cli_anything.prototype_design.core.project import DocumentError, create_project
from cli_anything.prototype_design.utils.node_backend import widget_defaults


def _batch(project, ops, **kwargs):
    return apply_batch(project, ops, widget_defaults, **kwargs)


def test_batch_applies_every_op_in_one_pass():
    project = create_project("batch")
    page = project["pages"][0]
    report = _batch(
        project,
        [
            {"op": "upsert", "type": "card", "id": "bg", "x": 0, "y": 0, "width": 200, "height": 400},
            {"op": "upsert", "type": "text", "id": "title", "x": 20, "y": 20, "width": 160, "height": 28,
             "props": {"text": "标题"}},
            {"op": "set", "id": "title", "props": {"text": "新标题"}},
            {"op": "move", "id": "title", "x": 40, "y": 60},
            {"op": "resize", "id": "title", "width": 300, "height": 40},
        ],
        page_id=page["id"],
    )
    assert report["applied"] == 5
    assert report["failed"] == 0
    assert len(page["widgets"]) == 2
    title = next(widget for widget in page["widgets"] if widget["id"] == "title")
    assert title["props"]["text"] == "新标题"
    assert (title["x"], title["y"], title["width"]) == (40, 60, 300)


def test_batch_names_the_failing_operation_index():
    project = create_project("batch")
    page = project["pages"][0]
    try:
        _batch(
            project,
            [
                {"op": "upsert", "type": "text", "id": "ok_one", "x": 0, "y": 0, "width": 100, "height": 20},
                {"op": "set"},
            ],
            page_id=page["id"],
        )
    except DocumentError as exc:
        assert "ops[1]" in str(exc)
        assert "set" in str(exc)
    else:
        raise AssertionError("expected DocumentError")


def test_batch_continue_on_error_reports_without_raising():
    project = create_project("batch")
    page = project["pages"][0]
    report = _batch(
        project,
        [{"op": "set"}, {"op": "upsert", "type": "text", "id": "good", "x": 0, "y": 0, "width": 90, "height": 20}],
        page_id=page["id"],
        continue_on_error=True,
    )
    assert report["failed"] == 1
    assert report["applied"] == 1
    assert [item["ok"] for item in report["results"]] == [False, True]


def test_duplicate_offsets_each_copy_and_keeps_the_source():
    project = create_project("dup")
    page = project["pages"][0]
    _batch(project, [{"op": "upsert", "type": "text", "id": "src", "x": 100, "y": 100, "width": 120, "height": 30,
                      "props": {"text": "A"}}], page_id=page["id"])
    result = duplicate_widgets(project, ["src"], count=2, dx=0, dy=30, page_id=page["id"])
    assert len(result["created"]) == 2
    ys = sorted(widget["y"] for widget in page["widgets"] if widget["id"] in result["created"])
    assert ys == [130, 160]
    assert any(widget["id"] == "src" for widget in page["widgets"])


def test_stack_packs_from_the_first_widget_without_keeping_the_last():
    project = create_project("stack")
    page = project["pages"][0]
    _batch(
        project,
        [
            {"op": "upsert", "type": "text", "id": "a", "x": 100, "y": 100, "width": 100, "height": 30},
            {"op": "upsert", "type": "text", "id": "b", "x": 400, "y": 500, "width": 100, "height": 30},
            {"op": "upsert", "type": "text", "id": "c", "x": 700, "y": 800, "width": 100, "height": 30},
        ],
        page_id=page["id"],
    )
    stack_widgets(project, ["a", "b", "c"], "horizontal", gap=10, page_id=page["id"])
    xs = [next(w for w in page["widgets"] if w["id"] == key)["x"] for key in ("a", "b", "c")]
    assert xs == [100, 210, 320]
