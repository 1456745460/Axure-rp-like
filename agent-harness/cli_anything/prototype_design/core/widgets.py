"""Place and edit widgets using defaults supplied by the editor library."""

from __future__ import annotations

import copy
import json
from typing import Any

from cli_anything.prototype_design.core.actions import action_summary, validate_action
from cli_anything.prototype_design.core.project import (
    DocumentError,
    default_styles,
    new_id,
    require_page,
    translate_connector_points,
)
from cli_anything.prototype_design.core.style import prepare_style
from cli_anything.prototype_design.core.validate import estimated_text_height, text_box_metrics

# 区分“没传 action”与“显式清除 action”。
UNSET = object()


def _widget_name(name: str | None, defaults: dict[str, Any], widget_type: str) -> str:
    if name is None:
        return str(defaults.get("label") or widget_type)
    text = str(name).strip()
    if not text:
        raise DocumentError("控件名称不能为空")
    return text


def _apply_hidden(style: dict[str, Any], hidden: bool | None) -> None:
    """--hidden 落地为 style.display='none'，toggle 翻转的就是这个内联值。"""
    if hidden is None:
        return
    if hidden:
        style["display"] = "none"
    else:
        style.pop("display", None)



# 可以吃 theme.controlHeight / theme.buttonHeight 作为默认高度的控件。
CONTROL_HEIGHT_TYPES = frozenset({"input", "select", "number", "date", "time", "button"})
BUTTON_HEIGHT_TYPES = frozenset({"button"})
# --auto-height 支持的类型：text 走盒模型估算，html 走无头浏览器实测。
AUTO_HEIGHT_TYPES = frozenset({"text", "html"})


def list_widgets(project: dict[str, Any], page_id: str | None = None, brief: bool = False) -> list[dict[str, Any]]:
    page = _page(project, page_id)
    return [widget_summary(widget, brief=brief) for widget in page.get("widgets") or []]


def add_widget(
    project: dict[str, Any],
    defaults: dict[str, Any],
    x: float | None = None,
    y: float | None = None,
    *,
    centered: bool = False,
    props: dict[str, Any] | None = None,
    style: dict[str, Any] | None = None,
    action: dict[str, Any] | None = None,
    page_id: str | None = None,
    width: float | None = None,
    height: float | None = None,
    widget_id: str | None = None,
    name: str | None = None,
    hidden: bool | None = None,
    warnings: list[str] | None = None,
    auto_height: bool = False,
    grow_page: bool = False,
) -> dict[str, Any]:
    page = _page(project, page_id)
    size = defaults.get("defaultSize") or {}
    widget_type = str(defaults["type"])
    target_width = int(_dimension(width, "width")) if width is not None else int(size.get("width") or 0)
    if height is not None:
        target_height = int(_dimension(height, "height"))
    else:
        target_height = int(size.get("height") or 0)
        theme_height = _theme_height(project, widget_type)
        if theme_height:
            target_height = theme_height
    if target_width <= 0 or target_height <= 0:
        raise DocumentError(f"控件尺寸无效：{widget_type}")
    if widget_id and any(item.get("id") == widget_id for item in page.get("widgets") or []):
        raise DocumentError(f"控件 id 已存在：{widget_id}。需要覆盖时用 widget upsert")
    merged_style = dict(defaults.get("defaultStyle") or {})
    merged_style.update(_project_default_style(project, widget_type))
    merged_style.update(prepare_style(style, warnings))
    _apply_hidden(merged_style, hidden)
    merged_props = copy.deepcopy(defaults.get("defaultProps") or {})
    if props:
        merged_props.update(props)
    if auto_height:
        target_height = _auto_height(
            widget_type, merged_props, target_width, merged_style, target_height, warnings
        )
    left, top, clamped, grown = _place_on_page(
        page, x, y, target_width, target_height, centered=centered, grow_page=grow_page
    )
    widget = {
        "id": widget_id or new_id("w"),
        "type": widget_type,
        "name": _widget_name(name, defaults, widget_type),
        "x": left,
        "y": top,
        "width": target_width,
        "height": target_height,
        "zIndex": _next_z(page),
        "props": merged_props,
        "style": merged_style,
    }
    validated = validate_action(project, action)
    if validated:
        widget["action"] = validated
    page.setdefault("widgets", []).append(widget)
    return _placed(widget, clamped, grown)


def set_widget(
    project: dict[str, Any],
    widget_id: str,
    *,
    name: str | None = None,
    props: dict[str, Any] | None = None,
    style: dict[str, Any] | None = None,
    action: Any = UNSET,
    page_id: str | None = None,
    hidden: bool | None = None,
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
    _apply_hidden(widget.setdefault("style", {}), hidden)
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
    left, top, clamped, _ = _place_on_page(page, x, y, int(widget["width"]), int(widget["height"]))
    translate_connector_points(widget, left - widget["x"], top - widget["y"])
    widget["x"], widget["y"] = left, top
    return _placed(widget, clamped)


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
    old_x, old_y = int(widget["x"]), int(widget["y"])
    raw_width, raw_height = _dimension(width, "width"), _dimension(height, "height")
    target_width = max(1, round(raw_width))
    target_height = max(1, round(raw_height))
    widget["width"] = target_width
    widget["height"] = target_height
    left, top, moved, _ = _place_on_page(page, old_x, old_y, target_width, target_height)
    widget["x"], widget["y"] = left, top
    clamped = moved or (target_width, target_height) != (round(raw_width), round(raw_height))
    return _placed(widget, clamped)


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
    x: float | None = None,
    y: float | None = None,
    *,
    props: dict[str, Any] | None = None,
    style: dict[str, Any] | None = None,
    action: dict[str, Any] | None = None,
    replace: bool = False,
    width: float | None = None,
    height: float | None = None,
    page_id: str | None = None,
    name: str | None = None,
    hidden: bool | None = None,
    warnings: list[str] | None = None,
    auto_height: bool = False,
    grow_page: bool = False,
) -> dict[str, Any]:
    """Create the widget if the id is new, otherwise update it in place.

    Re-running a build script no longer has to delete the whole page: give each
    widget a stable id and the second run becomes an idempotent update.
    ``replace`` discards props/style the new call did not mention (reset to the
    component defaults first), so an old build's leftovers can be cleared.
    ``x``/``y`` omitted (``None``) keeps the old coordinates, so a style-only
    re-run never snaps every widget back to the top-left corner. A widget that
    outgrows the page keeps its coordinate on that axis unless ``grow_page``
    grows the canvas instead.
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
            name=name,
            hidden=hidden,
            warnings=warnings,
            auto_height=auto_height,
            grow_page=grow_page,
        )
    if name is not None:
        existing["name"] = _widget_name(name, defaults, str(existing.get("type") or defaults["type"]))
    if width is not None:
        existing["width"] = max(1, round(_dimension(width, "width")))
    if height is not None:
        existing["height"] = max(1, round(_dimension(height, "height")))
    prepared = prepare_style(style, warnings)
    if replace:
        existing["props"] = copy.deepcopy(defaults.get("defaultProps") or {})
        if props:
            existing["props"].update(props)
        existing["style"] = dict(defaults.get("defaultStyle") or {})
        existing["style"].update(_project_default_style(project, str(existing.get("type") or defaults["type"])))
        existing["style"].update(prepared)
    else:
        if props:
            existing.setdefault("props", {}).update(props)
        if prepared:
            existing.setdefault("style", {}).update(prepared)
    _apply_hidden(existing.setdefault("style", {}), hidden)
    if auto_height:
        existing["height"] = _auto_height(
            str(existing.get("type") or defaults["type"]),
            existing.get("props") or {},
            int(existing["width"]),
            existing.get("style") or {},
            int(existing["height"]),
            warnings,
        )
    validated = validate_action(project, action)
    if validated:
        existing["action"] = validated
    target_x = int(existing["x"]) if x is None else round(_dimension(x, "x"))
    target_y = int(existing["y"]) if y is None else round(_dimension(y, "y"))
    left, top, clamped, grown = _place_on_page(
        page, target_x, target_y, int(existing["width"]), int(existing["height"]), grow_page=grow_page
    )
    existing["x"], existing["y"] = left, top
    return _placed(existing, clamped, grown)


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


def widget_summary(widget: dict[str, Any], brief: bool = False) -> dict[str, Any]:
    summary = {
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
    if brief:
        # 47 个 op 的批量输出有几十 KB；脚本只需要盒子与动作。
        return {key: summary[key] for key in ("id", "type", "name", "x", "y", "width", "height", "action")}
    return summary


def _placed(
    widget: dict[str, Any], clamped: bool, grown: dict[str, int] | None = None
) -> dict[str, Any]:
    """Summary plus the two fields every writer needs: was I clamped, where did I land."""
    result = {**widget_summary(widget), "clamped": bool(clamped), "final": {"x": widget.get("x"), "y": widget.get("y")}}
    if grown:
        result["pageGrown"] = grown
    return result


def _place_on_page(
    page: dict[str, Any],
    x: float | None,
    y: float | None,
    width: int,
    height: int,
    *,
    centered: bool = False,
    grow_page: bool = False,
) -> tuple[int, int, bool, dict[str, int] | None]:
    """Land a widget on the page, keeping coordinates when the box is bigger than the canvas.

    A box taller/wider than the page used to clamp to 0 on that axis (``min(y, page-h)``
    goes negative, then ``max(0, …)`` wins), which silently moved a long ``html`` card to
    the top-left corner after ``--auto-height``. Such a box has no room to slide in:
    keep the requested coordinate and let ``validate`` report ``out_of_bounds``.
    ``grow_page`` instead expands the canvas to ``x + width`` / ``y + height``.
    """
    raw_x = 0.0 if x is None else float(_dimension(x, "x"))
    raw_y = 0.0 if y is None else float(_dimension(y, "y"))
    left = round(raw_x - (width / 2 if centered else 0))
    top = round(raw_y - (height / 2 if centered else 0))
    page_width, page_height = int(page["width"]), int(page["height"])
    if grow_page:
        final_x, final_y = max(0, left), max(0, top)
        grown = None
        if final_x + width > page_width or final_y + height > page_height:
            page_width = max(page_width, final_x + width)
            page_height = max(page_height, final_y + height)
            page["width"], page["height"] = page_width, page_height
            grown = {"width": page_width, "height": page_height}
        return final_x, final_y, (final_x != left or final_y != top), grown
    if width > page_width:
        final_x = max(0, left)
    else:
        final_x = max(0, min(left, page_width - width))
    if height > page_height:
        final_y = max(0, top)
    else:
        final_y = max(0, min(top, page_height - height))
    return final_x, final_y, (final_x != left or final_y != top), None


def _dimension(value: Any, field: str) -> float:
    """Numbers may arrive as ``"120"`` from JSON ops; anything else is a clear error.

    Without this, a batch op with ``height: "生产 A · 10.20.31.11"`` raised a raw
    ``ValueError`` that escaped the CLI's ``DocumentError`` contract.
    """
    if isinstance(value, bool) or value is None:
        raise DocumentError(f"{field} 必须是数字，收到：{value!r}")
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    try:
        return float(text)
    except ValueError as exc:
        raise DocumentError(f"{field} 必须是数字，收到：{value!r}") from exc


def _project_default_style(project: dict[str, Any], widget_type: str) -> dict[str, Any]:
    """Project-level per-type style baseline (``project.defaultStyles``)."""
    stored = default_styles(project).get(widget_type)
    if not stored:
        return {}
    return prepare_style(stored)


def _theme_height(project: dict[str, Any], widget_type: str) -> int | None:
    """``theme.buttonHeight`` / ``theme.controlHeight`` as the default height."""
    if widget_type not in CONTROL_HEIGHT_TYPES:
        return None
    theme = project.get("theme")
    if not isinstance(theme, dict):
        return None
    tokens = ("buttonHeight", "controlHeight") if widget_type in BUTTON_HEIGHT_TYPES else ("controlHeight",)
    for token in tokens:
        raw = theme.get(token)
        if raw in (None, ""):
            continue
        try:
            value = int(round(float(str(raw).strip().removesuffix("px"))))
        except ValueError:
            continue
        if value > 0:
            return value
    return None


def _auto_height(
    widget_type: str,
    props: dict[str, Any],
    width: int,
    style: dict[str, Any],
    height: int,
    warnings: list[str] | None = None,
) -> int:
    """Grow the box so the copy is not clipped (same formula validate uses)."""
    if widget_type == "html":
        fragment = props.get("html")
        if not isinstance(fragment, str) or not fragment.strip():
            return height
        from cli_anything.prototype_design.utils.browser import measure_html_height

        try:
            needed = measure_html_height(fragment, max(1, int(width)), style)
        except DocumentError as exc:
            _warn(warnings, f"html 的 --auto-height 未生效：{exc}")
            return height
        return max(int(height), int(needed))
    text = props.get("text")
    if not isinstance(text, str) or not text.strip():
        return height
    font_size = float(style.get("fontSize") or 14)
    padding, line_height = text_box_metrics(style, font_size)
    needed = estimated_text_height(
        text, max(1, int(width)), font_size, padding=padding, line_height=line_height
    )
    return max(int(height), int(needed))


def _warn(warnings: list[str] | None, message: str) -> None:
    if warnings is not None and message not in warnings:
        warnings.append(message)


def _stack(page: dict[str, Any]) -> list[str]:
    return [
        str(widget.get("id"))
        for widget in sorted(page.get("widgets") or [], key=lambda item: int(item.get("zIndex") or 0))
    ]


def _page(project: dict[str, Any], page_id: str | None) -> dict[str, Any]:
    return require_page(project, page_id)


def _require_widget(project: dict[str, Any], widget_id: str, page_id: str | None) -> dict[str, Any]:
    page = _page(project, page_id)
    for widget in page.get("widgets") or []:
        if widget.get("id") == widget_id:
            return widget
    raise DocumentError(f"控件不存在：{widget_id}")


def _next_z(page: dict[str, Any]) -> int:
    values = [widget.get("zIndex") or 0 for widget in page.get("widgets") or []]
    return max([0, *values]) + 1
