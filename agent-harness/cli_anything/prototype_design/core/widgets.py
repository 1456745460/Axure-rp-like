"""Place and edit widgets using defaults supplied by the editor library."""

from __future__ import annotations

import copy
from typing import Any

from cli_anything.prototype_design.core.project import DocumentError, current_page, new_id


def list_widgets(project: dict[str, Any], page_id: str | None = None) -> list[dict[str, Any]]:
    page = _page(project, page_id)
    return [widget_summary(widget) for widget in page.get("widgets") or []]


def add_widget(
    project: dict[str, Any],
    defaults: dict[str, Any],
    x: float = 0,
    y: float = 0,
    *,
    centered: bool = False,
    props: dict[str, Any] | None = None,
    style: dict[str, Any] | None = None,
    page_id: str | None = None,
) -> dict[str, Any]:
    page = _page(project, page_id)
    size = defaults.get("defaultSize") or {}
    width = int(size.get("width") or 0)
    height = int(size.get("height") or 0)
    if width <= 0 or height <= 0:
        raise DocumentError(f"控件默认尺寸无效：{defaults.get('type')}")
    left = round(x - (width / 2 if centered else 0))
    top = round(y - (height / 2 if centered else 0))
    left = max(0, min(left, int(page["width"]) - width))
    top = max(0, min(top, int(page["height"]) - height))
    widget = {
        "id": new_id("w"),
        "type": defaults["type"],
        "name": defaults.get("label") or defaults["type"],
        "x": left,
        "y": top,
        "width": width,
        "height": height,
        "zIndex": _next_z(page),
        "props": copy.deepcopy(defaults.get("defaultProps") or {}),
        "style": dict(defaults.get("defaultStyle") or {}),
    }
    if props:
        widget["props"].update(props)
    if style:
        widget["style"].update(style)
    page.setdefault("widgets", []).append(widget)
    return widget_summary(widget)


def set_widget(
    project: dict[str, Any],
    widget_id: str,
    *,
    name: str | None = None,
    props: dict[str, Any] | None = None,
    style: dict[str, Any] | None = None,
    page_id: str | None = None,
) -> dict[str, Any]:
    widget = _require_widget(project, widget_id, page_id)
    if name is not None:
        text = name.strip()
        if not text:
            raise DocumentError("控件名称不能为空")
        widget["name"] = text
    if props:
        widget.setdefault("props", {}).update(props)
    if style:
        widget.setdefault("style", {}).update(style)
    return widget_summary(widget)


def move_widget(
    project: dict[str, Any],
    widget_id: str,
    x: float,
    y: float,
    *,
    page_id: str | None = None,
) -> dict[str, Any]:
    page = _page(project, page_id)
    widget = _require_widget(project, widget_id, page["id"])
    widget["x"] = max(0, min(round(x), int(page["width"]) - int(widget["width"])))
    widget["y"] = max(0, min(round(y), int(page["height"]) - int(widget["height"])))
    return widget_summary(widget)


def resize_widget(
    project: dict[str, Any],
    widget_id: str,
    width: float,
    height: float,
    *,
    page_id: str | None = None,
) -> dict[str, Any]:
    page = _page(project, page_id)
    widget = _require_widget(project, widget_id, page["id"])
    widget["width"] = max(1, round(width))
    widget["height"] = max(1, round(height))
    widget["x"] = max(0, min(int(widget["x"]), int(page["width"]) - int(widget["width"])))
    widget["y"] = max(0, min(int(widget["y"]), int(page["height"]) - int(widget["height"])))
    return widget_summary(widget)


def remove_widget(project: dict[str, Any], widget_id: str, *, page_id: str | None = None) -> dict[str, Any]:
    page = _page(project, page_id)
    widgets = page.get("widgets") or []
    for index, widget in enumerate(widgets):
        if widget.get("id") == widget_id:
            removed = widgets.pop(index)
            return widget_summary(removed)
    raise DocumentError(f"控件不存在：{widget_id}")


def widget_summary(widget: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": widget.get("id"),
        "type": widget.get("type"),
        "name": widget.get("name"),
        "x": widget.get("x"),
        "y": widget.get("y"),
        "width": widget.get("width"),
        "height": widget.get("height"),
        "zIndex": widget.get("zIndex"),
        "props": widget.get("props") or {},
        "style": widget.get("style") or {},
    }


def _page(project: dict[str, Any], page_id: str | None) -> dict[str, Any]:
    if page_id:
        page = next((item for item in project["pages"] if item["id"] == page_id), None)
        if not page:
            raise DocumentError(f"页面不存在：{page_id}")
        return page
    page = current_page(project)
    if not page:
        raise DocumentError("当前没有页面")
    return page


def _require_widget(project: dict[str, Any], widget_id: str, page_id: str | None) -> dict[str, Any]:
    page = _page(project, page_id)
    for widget in page.get("widgets") or []:
        if widget.get("id") == widget_id:
            return widget
    raise DocumentError(f"控件不存在：{widget_id}")


def _next_z(page: dict[str, Any]) -> int:
    values = [widget.get("zIndex") or 0 for widget in page.get("widgets") or []]
    return max([0, *values]) + 1
