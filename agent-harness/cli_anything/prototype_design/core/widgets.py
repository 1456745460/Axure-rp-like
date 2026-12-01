"""Place and edit widgets using defaults supplied by the editor library."""

from __future__ import annotations

import copy
import json
from typing import Any

from cli_anything.prototype_design.core.actions import action_summary, validate_action
from cli_anything.prototype_design.core.project import DocumentError, current_page, new_id
from cli_anything.prototype_design.core.style import prepare_style

# 区分“没传 action”与“显式清除 action”。
UNSET = object()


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
    action: dict[str, Any] | None = None,
    page_id: str | None = None,
    width: float | None = None,
    height: float | None = None,
    widget_id: str | None = None,
    warnings: list[str] | None = None,
) -> dict[str, Any]:
    page = _page(project, page_id)
    size = defaults.get("defaultSize") or {}
    target_width = int(width) if width is not None else int(size.get("width") or 0)
    target_height = int(height) if height is not None else int(size.get("height") or 0)
    if target_width <= 0 or target_height <= 0:
        raise DocumentError(f"控件尺寸无效：{defaults.get('type')}")
    if widget_id and any(item.get("id") == widget_id for item in page.get("widgets") or []):
        raise DocumentError(f"控件 id 已存在：{widget_id}。需要覆盖时用 widget upsert")
    left = round(x - (target_width / 2 if centered else 0))
    top = round(y - (target_height / 2 if centered else 0))
    left = max(0, min(left, int(page["width"]) - target_width))
    top = max(0, min(top, int(page["height"]) - target_height))
    merged_style = dict(defaults.get("defaultStyle") or {})
    merged_style.update(prepare_style(style, warnings))
    widget = {
        "id": widget_id or new_id("w"),
        "type": defaults["type"],
        "name": defaults.get("label") or defaults["type"],
        "x": left,
        "y": top,
        "width": target_width,
        "height": target_height,
        "zIndex": _next_z(page),
        "props": copy.deepcopy(defaults.get("defaultProps") or {}),
        "style": merged_style,
    }
    if props:
        widget["props"].update(props)
    validated = validate_action(project, action)
    if validated:
        widget["action"] = validated
    page.setdefault("widgets", []).append(widget)
    return widget_summary(widget)


def set_widget(
    project: dict[str, Any],
    widget_id: str,
    *,
    name: str | None = None,
    props: dict[str, Any] | None = None,
    style: dict[str, Any] | None = None,
    action: Any = UNSET,
    page_id: str | None = None,
    warnings: list[str] | None = None,
) -> dict[str, Any]:
    widget = _require_widget(project, widget_id, page_id)
    if name is not None:
        text = name.strip()
        if not text:
            raise DocumentError("控件名称不能为空")
        widget["name"] = text
    if props:
        widget.setdefault("props", {}).update(props)
    prepared = prepare_style(style, warnings)
    if prepared:
        widget.setdefault("style", {}).update(prepared)
    if action is not UNSET:
        validated = validate_action(project, action)
        if validated:
            widget["action"] = validated
        else:
            widget.pop("action", None)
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


def find_widgets(
    project: dict[str, Any],
    *,
    text: str | None = None,
    type: str | None = None,
    page_id: str | None = None,
) -> list[dict[str, Any]]:
    """Search the current page by widget type and/or any text inside it."""
    page = _page(project, page_id)
    needle = (text or "").strip().lower()
    matches: list[dict[str, Any]] = []
    for widget in page.get("widgets") or []:
        if type and widget.get("type") != type:
            continue
        if needle:
            haystack = " ".join(
                [
                    str(widget.get("name") or ""),
                    str(widget.get("type") or ""),
                    json.dumps(widget.get("props") or {}, ensure_ascii=False),
                ]
            ).lower()
            if needle not in haystack:
                continue
        matches.append(widget_summary(widget))
    return matches


def upsert_widget(
    project: dict[str, Any],
    defaults: dict[str, Any],
    widget_id: str,
    x: float = 0,
    y: float = 0,
    *,
    props: dict[str, Any] | None = None,
    style: dict[str, Any] | None = None,
    action: dict[str, Any] | None = None,
    replace: bool = False,
    width: float | None = None,
    height: float | None = None,
    page_id: str | None = None,
    warnings: list[str] | None = None,
) -> dict[str, Any]:
    """Create the widget if the id is new, otherwise update it in place.

    Re-running a build script no longer has to delete the whole page: give each
    widget a stable id and the second run becomes an idempotent update.
    ``replace`` discards props/style the new call did not mention (reset to the
    component defaults first), so an old build's leftovers can be cleared.
    """
    page = _page(project, page_id)
    existing = next((item for item in page.get("widgets") or [] if item.get("id") == widget_id), None)
    if existing is None:
        return add_widget(
            project,
            defaults,
            x,
            y,
            props=props,
            style=style,
            action=action,
            page_id=page["id"],
            width=width,
            height=height,
            widget_id=widget_id,
            warnings=warnings,
        )
    existing["x"] = round(x)
    existing["y"] = round(y)
    if width is not None:
        existing["width"] = max(1, round(width))
    if height is not None:
        existing["height"] = max(1, round(height))
    prepared = prepare_style(style, warnings)
    if replace:
        existing["props"] = copy.deepcopy(defaults.get("defaultProps") or {})
        if props:
            existing["props"].update(props)
        existing["style"] = dict(defaults.get("defaultStyle") or {})
        existing["style"].update(prepared)
    else:
        if props:
            existing.setdefault("props", {}).update(props)
        if prepared:
            existing.setdefault("style", {}).update(prepared)
    validated = validate_action(project, action)
    if validated:
        existing["action"] = validated
    existing["x"] = max(0, min(int(existing["x"]), int(page["width"]) - int(existing["width"])))
    existing["y"] = max(0, min(int(existing["y"]), int(page["height"]) - int(existing["height"])))
    return widget_summary(existing)


def clear_widget(
    project: dict[str, Any],
    widget_id: str,
    *,
    props: bool = True,
    style: bool = True,
    action: bool = False,
    page_id: str | None = None,
) -> dict[str, Any]:
    """Reset a widget patch to empty instead of merging into the old build."""
    widget = _require_widget(project, widget_id, page_id)
    if not props and not style and not action:
        raise DocumentError("widget clear 至少需要清理 props、style 或 action 之一")
    cleared: list[str] = []
    if props:
        widget["props"] = {}
        cleared.append("props")
    if style:
        widget["style"] = {}
        cleared.append("style")
    if action:
        widget.pop("action", None)
        cleared.append("action")
    return {**widget_summary(widget), "cleared": cleared}


ORDER_MODES = ("front", "back", "forward", "backward")


def order_widget(
    project: dict[str, Any],
    widget_id: str,
    *,
    mode: str | None = None,
    z: int | None = None,
    page_id: str | None = None,
) -> dict[str, Any]:
    """Change stacking order without relying on insertion order."""
    page = _page(project, page_id)
    widget = _require_widget(project, widget_id, page["id"])
    stack = sorted(page.get("widgets") or [], key=lambda item: int(item.get("zIndex") or 0))
    if z is not None:
        widget["zIndex"] = int(z)
    elif mode in ORDER_MODES:
        values = [int(item.get("zIndex") or 0) for item in stack]
        if mode == "front":
            widget["zIndex"] = max(values, default=0) + 1
        elif mode == "back":
            widget["zIndex"] = min(values, default=0) - 1
        else:
            index = next(i for i, item in enumerate(stack) if item is widget)
            swap_with = index + 1 if mode == "forward" else index - 1
            if 0 <= swap_with < len(stack):
                other = stack[swap_with]
                widget["zIndex"], other["zIndex"] = int(other.get("zIndex") or 0), int(widget.get("zIndex") or 0)
    else:
        raise DocumentError("order 需要 --front/--back/--forward/--backward 或 --z N")
    return {"widget": widget_summary(widget), "stack": _stack(page)}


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
        "action": action_summary(widget.get("action")),
    }


def _stack(page: dict[str, Any]) -> list[str]:
    return [
        str(widget.get("id"))
        for widget in sorted(page.get("widgets") or [], key=lambda item: int(item.get("zIndex") or 0))
    ]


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
