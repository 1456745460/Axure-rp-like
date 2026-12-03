from cli_anything.prototype_design.core.project import add_page, create_project, duplicate_page, sync_chrome
from cli_anything.prototype_design.core.validate import validate_design


def _connector(project, page, widget_id, props, **geometry):
    widget = {
        "id": widget_id,
        "type": "connector",
        "x": geometry.get("x", 9000),
        "y": geometry.get("y", 9000),
        "width": geometry.get("width", 300),
        "height": geometry.get("height", 100),
        "props": props,
    }
    page["widgets"].append(widget)
    return widget


def _codes(project, **options):
    return [issue["code"] for issue in validate_design(project, **options)["issues"]]


def test_connector_uses_path_geometry_not_saved_box_for_static_bounds_or_overlap():
    project = create_project("connector")
    page = project["pages"][0]
    page["widgets"].append(
        {"id": "underlay", "type": "button", "x": 10, "y": 10, "width": 100, "height": 40,
         "props": {"text": "OK"}}
    )
    _connector(project, page, "wire", {
        "start": {"x": 20, "y": 20}, "end": {"x": 80, "y": 20}, "points": [], "strokeWidth": 2
    })

    assert _codes(project, overlap=True) == []


def test_connector_reports_malformed_props_dangling_targets_and_out_of_page_points():
    project = create_project("connector-invalid")
    page = project["pages"][0]
    _connector(project, page, "wire", {
        "start": {"x": float("nan"), "y": 10},
        "end": {"widgetId": "missing", "side": "diagonal", "offset": 2},
        "points": [{"x": page["width"] + 1, "y": 12}, {"x": "bad", "y": 0}],
        "label": 12,
        "strokeWidth": -1,
    })

    codes = _codes(project)
    assert "invalid_connector" in codes
    assert "dangling_connector" in codes
    assert "connector_out_of_bounds" in codes


def test_connector_cannot_attach_to_another_connector():
    project = create_project("connector-target")
    page = project["pages"][0]
    _connector(project, page, "first", {"start": {"x": 0, "y": 0}, "end": {"x": 10, "y": 10}})
    _connector(project, page, "second", {
        "start": {"widgetId": "first", "side": "right"}, "end": {"x": 20, "y": 20}
    })

    assert "dangling_connector" in _codes(project)


def test_duplicate_page_remaps_both_connector_endpoint_widget_references():
    project = create_project("connector-duplicate")
    page = project["pages"][0]
    page["widgets"].extend([
        {"id": "left", "type": "button", "x": 10, "y": 10, "width": 30, "height": 20,
         "props": {"text": "Left"}},
        {"id": "right", "type": "button", "x": 100, "y": 10, "width": 30, "height": 20,
         "props": {"text": "Right"}},
    ])
    _connector(project, page, "wire", {
        "start": {"widgetId": "left", "side": "right"},
        "end": {"widgetId": "right", "side": "left"},
    })

    result = duplicate_page(project, page["id"])
    cloned = next(item for item in project["pages"] if item["id"] == result["page"]["id"])
    cloned_ids = {widget["id"] for widget in cloned["widgets"]}
    cloned_wire = next(widget for widget in cloned["widgets"] if widget["type"] == "connector")
    endpoints = cloned_wire["props"]

    assert endpoints["start"]["widgetId"] != "left"
    assert endpoints["end"]["widgetId"] != "right"
    assert endpoints["start"]["widgetId"] in cloned_ids
    assert endpoints["end"]["widgetId"] in cloned_ids
    assert _codes(project) == []


def test_sync_chrome_remaps_connector_refs_to_widgets_copied_with_chrome():
    project = create_project("connector-sync")
    source = project["pages"][0]
    target_id = add_page(project, "Target")["page"]["id"]
    target = next(page for page in project["pages"] if page["id"] == target_id)
    source["widgets"].extend([
        {"id": "nav_left", "type": "button", "x": 10, "y": 10, "width": 30, "height": 20,
         "props": {"text": "Left"}},
        {"id": "nav_right", "type": "button", "x": 100, "y": 10, "width": 30, "height": 20,
         "props": {"text": "Right"}},
        {"id": "nav_wire", "type": "connector", "x": 0, "y": 0, "width": 10, "height": 10,
         "props": {"start": {"widgetId": "nav_left", "side": "right"},
                   "end": {"widgetId": "nav_right", "side": "left"}}},
    ])

    sync_chrome(project, source["id"], [target["id"]])
    copies = target["widgets"]
    copied_ids = {widget["id"] for widget in copies}
    wire = next(widget for widget in copies if widget["type"] == "connector")

    assert wire["props"]["start"]["widgetId"] in copied_ids
    assert wire["props"]["end"]["widgetId"] in copied_ids
    assert wire["props"]["start"]["widgetId"] != "nav_left"
    assert wire["props"]["end"]["widgetId"] != "nav_right"


def test_connector_endpoint_reference_must_resolve_on_same_page():
    project = create_project("connector-cross-page")
    page = project["pages"][0]
    other = {"id": "other-page-widget", "type": "button", "x": 10, "y": 10, "width": 30, "height": 20,
             "props": {"text": "Other"}}
    second_page = {"id": "other-page", "name": "Other", "width": 1440, "height": 900, "widgets": [other]}
    project["pages"].append(second_page)
    _connector(project, page, "wire", {
        "start": {"widgetId": other["id"], "side": "right"}, "end": {"x": 30, "y": 30}
    })

    assert "dangling_connector" in _codes(project)
