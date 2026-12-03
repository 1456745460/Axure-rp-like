"""Alignment, distribution and grid helpers for an absolute-positioned canvas.

The editor GUI has snap guides and marquee alignment; the CLI had nothing, so
agents had to compute every coordinate by hand. These helpers work on widget
ids and leave the document in a valid, page-clamped state.
"""

from __future__ import annotations

import copy
from typing import Any, Iterable, Sequence

from cli_anything.prototype_design.core.project import (
    DocumentError, new_id, remap_connector_endpoints, require_page, translate_connector_points,
)

ALIGN_MODES = ("left", "center", "right", "top", "middle", "bottom")


def _page(project: dict[str, Any], page_id: str | None) -> dict[str, Any]:
    return require_page(project, page_id)


def _widgets(page: dict[str, Any], widget_ids: Sequence[str] | None) -> list[dict[str, Any]]:
    widgets = page.get("widgets") or []
    if not widget_ids:
        if not widgets:
            raise DocumentError("当前页面没有控件")
        return list(widgets)
    by_id = {widget["id"]: widget for widget in widgets}
    missing = [widget_id for widget_id in widget_ids if widget_id not in by_id]
    if missing:
        raise DocumentError(f"控件不存在：{', '.join(missing)}")
    return [by_id[widget_id] for widget_id in widget_ids]


def selection_bounds(widgets: Iterable[dict[str, Any]]) -> dict[str, int]:
    items = list(widgets)
    if not items:
        raise DocumentError("没有可计算的控件")
    left = min(int(widget["x"]) for widget in items)
    top = min(int(widget["y"]) for widget in items)
    right = max(int(widget["x"]) + int(widget["width"]) for widget in items)
    bottom = max(int(widget["y"]) + int(widget["height"]) for widget in items)
    return {"x": left, "y": top, "width": right - left, "height": bottom - top}


def _clamp(page: dict[str, Any], widget: dict[str, Any]) -> bool:
    x = max(0, min(int(widget["x"]), int(page["width"]) - int(widget["width"])))
    y = max(0, min(int(widget["y"]), int(page["height"]) - int(widget["height"])))
    changed = (x, y) != (int(widget["x"]), int(widget["y"]))
    widget["x"], widget["y"] = x, y
    return changed


def _next_z(page: dict[str, Any]) -> int:
    return max([0, *[int(widget.get("zIndex") or 0) for widget in page.get("widgets") or []]]) + 1


def duplicate_widgets(
    project: dict[str, Any],
    widget_ids: Sequence[str] | None = None,
    *,
    count: int = 1,
    dx: float = 0,
    dy: float = 24,
    page_id: str | None = None,
) -> dict[str, Any]:
    """Clone widgets N times, each copy offset one step further."""
    page = _page(project, page_id)
    sources = _widgets(page, widget_ids)
    count = max(1, int(count))
    created: list[str] = []
    copies_by_step: list[dict[str, dict[str, Any]]] = [{} for _ in range(count)]
    for source in sources:
        for step, copies in enumerate(copies_by_step, start=1):
            clone = copy.deepcopy(source)
            clone["id"] = new_id("w")
            clone["x"] = round(int(source["x"]) + dx * step)
            clone["y"] = round(int(source["y"]) + dy * step)
            clone["zIndex"] = _next_z(page)
            _clamp(page, clone)
            translate_connector_points(clone, clone["x"] - source["x"], clone["y"] - source["y"])
            page.setdefault("widgets", []).append(clone)
            copies[source["id"]] = clone
            created.append(clone["id"])
    for copies in copies_by_step:
        id_map = {source_id: clone["id"] for source_id, clone in copies.items()}
        for clone in copies.values():
            remap_connector_endpoints(clone, id_map)
    return {"page": page["id"], "source": [widget["id"] for widget in sources], "created": created}


def stack_widgets(
    project: dict[str, Any],
    widget_ids: Sequence[str] | None = None,
    axis: str = "vertical",
    *,
    gap: float = 0,
    page_id: str | None = None,
) -> dict[str, Any]:
    """Pack widgets edge-to-edge from the first one's position (unlike distribute)."""
    if axis in {"horizontal", "h", "x"}:
        key, size = "x", "width"
    elif axis in {"vertical", "v", "y"}:
        key, size = "y", "height"
    else:
        raise DocumentError("axis 只能是 horizontal 或 vertical")
    page = _page(project, page_id)
    items = _widgets(page, widget_ids)
    cursor = float(int(items[0][key]))
    for widget in items:
        widget[key] = round(cursor)
        cursor += int(widget[size]) + float(gap)
    clamped = sum(1 for widget in items if _clamp(page, widget))
    return {
        "page": page["id"],
        "axis": axis,
        "gap": gap,
        "order": [widget["id"] for widget in items],
        "clamped": clamped,
    }


def align_widgets(
    project: dict[str, Any],
    widget_ids: Sequence[str] | None = None,
    mode: str = "left",
    *,
    page_id: str | None = None,
    reference: str = "selection",
) -> dict[str, Any]:
    """Align widgets to the selection bounding box (default) or the page."""
    if mode not in ALIGN_MODES:
        raise DocumentError(f"对齐方式只能是 {'、'.join(ALIGN_MODES)}")
    if reference not in {"selection", "page"}:
        raise DocumentError("reference 只能是 selection 或 page")
    page = _page(project, page_id)
    items = _widgets(page, widget_ids)
    anchor = (
        {"x": 0, "y": 0, "width": int(page["width"]), "height": int(page["height"])}
        if reference == "page"
        else selection_bounds(items)
    )
    moved: list[str] = []
    clamped = 0
    for widget in items:
        before = (int(widget["x"]), int(widget["y"]))
        if mode == "left":
            widget["x"] = anchor["x"]
        elif mode == "center":
            widget["x"] = round(anchor["x"] + (anchor["width"] - int(widget["width"])) / 2)
        elif mode == "right":
            widget["x"] = anchor["x"] + anchor["width"] - int(widget["width"])
        elif mode == "top":
            widget["y"] = anchor["y"]
        elif mode == "middle":
            widget["y"] = round(anchor["y"] + (anchor["height"] - int(widget["height"])) / 2)
        else:
            widget["y"] = anchor["y"] + anchor["height"] - int(widget["height"])
        if _clamp(page, widget):
            clamped += 1
        if (int(widget["x"]), int(widget["y"])) != before:
            moved.append(widget["id"])
    return {"page": page["id"], "mode": mode, "reference": reference, "anchor": anchor, "moved": moved, "clamped": clamped}


def distribute_widgets(
    project: dict[str, Any],
    widget_ids: Sequence[str] | None = None,
    axis: str = "horizontal",
    *,
    page_id: str | None = None,
    gap: float | None = None,
) -> dict[str, Any]:
    """Even out spacing between widgets.

    Without ``gap`` the first and last widget keep their positions and the space
    between them is divided evenly (the usual "distribute" action). With ``gap``
    the widgets are packed from the first one at that exact spacing.
    """
    if axis in {"horizontal", "h", "x"}:
        key, size = "x", "width"
    elif axis in {"vertical", "v", "y"}:
        key, size = "y", "height"
    else:
        raise DocumentError("axis 只能是 horizontal 或 vertical")
    page = _page(project, page_id)
    items = _widgets(page, widget_ids)
    if len(items) < 2:
        raise DocumentError("至少需要 2 个控件才能分布")
    ordered = sorted(items, key=lambda widget: int(widget[key]))
    cursor = float(int(ordered[0][key]))
    if gap is None:
        span = (int(ordered[-1][key]) + int(ordered[-1][size])) - int(ordered[0][key])
        free = span - sum(int(widget[size]) for widget in ordered)
        step = free / (len(ordered) - 1)
        for widget in ordered:
            widget[key] = round(cursor)
            cursor += int(widget[size]) + step
    else:
        for widget in ordered:
            widget[key] = round(cursor)
            cursor += int(widget[size]) + float(gap)
    clamped = sum(1 for widget in ordered if _clamp(page, widget))
    return {
        "page": page["id"],
        "axis": axis,
        "gap": gap,
        "order": [widget["id"] for widget in ordered],
        "clamped": clamped,
    }


def grid_widgets(
    project: dict[str, Any],
    widget_ids: Sequence[str] | None = None,
    columns: int = 2,
    *,
    page_id: str | None = None,
    gap: float = 24,
    area: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Lay widgets out in equal-width columns inside ``area`` (default: the page)."""
    page = _page(project, page_id)
    items = _widgets(page, widget_ids)
    columns = max(1, int(columns))
    anchor = area or {"x": 0, "y": 0, "width": int(page["width"]), "height": int(page["height"])}
    cell = (int(anchor["width"]) - gap * (columns - 1)) / columns
    if cell <= 0:
        raise DocumentError("列数或间距过大，放不下内容宽度")
    y = float(int(anchor["y"]))
    row_height = 0
    for index, widget in enumerate(items):
        column = index % columns
        if column == 0 and index:
            y += row_height + gap
            row_height = 0
        widget["x"] = round(int(anchor["x"]) + column * (cell + gap))
        widget["y"] = round(y)
        widget["width"] = round(cell)
        row_height = max(row_height, int(widget["height"]))
    clamped = sum(1 for widget in items if _clamp(page, widget))
    return {
        "page": page["id"],
        "columns": columns,
        "gap": gap,
        "area": anchor,
        "cellWidth": round(cell),
        "widgets": [widget["id"] for widget in items],
        "clamped": clamped,
    }
