"""Static checks for a prototype document.

Export silently clips anything that overflows a page or a fixed-height table, so
these checks turn "looks fine in the editor" into a machine-readable report.
"""

from __future__ import annotations

import math
import unicodedata
from typing import Any

EMPTY_TEXT_TYPES = ("text", "button", "link", "tag")
CONTAINER_TYPES = ("card", "container", "dialog", "messagebox", "html")
DEFAULT_HEADER_HEIGHT = 34
DEFAULT_ROW_HEIGHT = 36
TEXT_PADDING_VERTICAL = 8
TEXT_LINE_HEIGHT = 1.5


def table_required_height(props: dict[str, Any]) -> int:
    rows = props.get("rows") or []
    header = props.get("headerHeight") or DEFAULT_HEADER_HEIGHT
    row_height = props.get("rowHeight") or DEFAULT_ROW_HEIGHT
    return int(header) + len(rows) * int(row_height) + 2


def estimated_text_height(text: str, width: int, font_size: float) -> int:
    """Approximate the rendered height of a text box (CJK 1em, Latin ≈0.55em)."""
    if width <= 0 or font_size <= 0:
        return 0
    lines = 0
    for paragraph in str(text).split("\n"):
        visual = sum(font_size if unicodedata.east_asian_width(char) in "WF" else font_size * 0.55 for char in paragraph)
        lines += max(1, math.ceil(visual / width))
    return round(lines * font_size * TEXT_LINE_HEIGHT + TEXT_PADDING_VERTICAL)


def validate_design(
    project: dict[str, Any],
    *,
    overlap: bool = False,
    container_aware: bool = True,
    ignore_containers: bool = False,
) -> dict[str, Any]:
    """Report geometry, copy and table problems. Never mutates the document."""
    issues: list[dict[str, Any]] = []
    ignored_overlaps = 0

    def report(page: dict[str, Any], widget: dict[str, Any] | None, code: str, message: str) -> None:
        entry: dict[str, Any] = {"page": page.get("name"), "pageId": page.get("id"), "code": code, "message": message}
        if widget:
            entry["widgetId"] = widget.get("id")
            entry["widgetType"] = widget.get("type")
            entry["widgetName"] = widget.get("name")
        issues.append(entry)

    for page in project.get("pages") or []:
        width, height = int(page.get("width") or 0), int(page.get("height") or 0)
        seen: set[str] = set()
        widgets = page.get("widgets") or []
        for widget in widgets:
            widget_id = widget.get("id")
            if widget_id in seen:
                report(page, widget, "duplicate_id", f"控件 id 重复：{widget_id}")
            seen.add(widget_id)
            x, y = int(widget.get("x") or 0), int(widget.get("y") or 0)
            w, h = int(widget.get("width") or 0), int(widget.get("height") or 0)
            if x < 0 or y < 0 or x + w > width or y + h > height:
                report(
                    page,
                    widget,
                    "out_of_bounds",
                    f"控件超出画布：x={x} y={y} w={w} h={h}，画布 {width}×{height}",
                )
            if widget.get("type") in EMPTY_TEXT_TYPES and not str((widget.get("props") or {}).get("text", "")).strip():
                report(page, widget, "empty_text", "文本类控件的 text 为空，导出后不可见")
            if widget.get("type") == "text":
                props = widget.get("props") or {}
                text = str(props.get("text") or "")
                if text.strip():
                    font_size = float((widget.get("style") or {}).get("fontSize") or 14)
                    needed = estimated_text_height(text, w, font_size)
                    if needed > h + 2:
                        report(
                            page,
                            widget,
                            "text_overflow",
                            f"文本约需 {needed}px 高（含 4px 上下内边距与 1.5 行高），当前 {h}px，会与下方控件重叠",
                        )
            if widget.get("type") == "table":
                props = widget.get("props") or {}
                need = table_required_height(props)
                if props.get("autoHeight") is False and need > h:
                    report(page, widget, "table_clipped", f"表格固定高 {h}px，内容需要 {need}px，末行会被裁掉")
                elif need > h and y + need > height:
                    report(page, widget, "table_overflows_page", f"表格撑高到 {need}px 后会超出画布底部")

        if overlap:
            for index, first in enumerate(widgets):
                for second in widgets[index + 1 :]:
                    if not (_intersects(first, second) and _is_content(first) and _is_content(second)):
                        continue
                    if ignore_containers and (
                        first.get("type") in CONTAINER_TYPES or second.get("type") in CONTAINER_TYPES
                    ):
                        ignored_overlaps += 1
                        continue
                    # 卡片/容器/弹窗包住自己的文字是正常层级，不该报重叠。
                    if container_aware and _is_containment(first, second):
                        ignored_overlaps += 1
                        continue
                    report(
                        page,
                        second,
                        "overlapping",
                        f"与 {first.get('id')} 重叠（内容控件之间不应叠放）",
                    )

    return {
        "ok": not issues,
        "issueCount": len(issues),
        "issues": issues,
        **({"ignoredOverlaps": ignored_overlaps} if overlap else {}),
    }


def _intersects(first: dict[str, Any], second: dict[str, Any]) -> bool:
    ax, ay = int(first.get("x") or 0), int(first.get("y") or 0)
    aw, ah = int(first.get("width") or 0), int(first.get("height") or 0)
    bx, by = int(second.get("x") or 0), int(second.get("y") or 0)
    bw, bh = int(second.get("width") or 0), int(second.get("height") or 0)
    return ax < bx + bw and ax + aw > bx and ay < by + bh and ay + ah > by


def _contains(outer: dict[str, Any], inner: dict[str, Any]) -> bool:
    ox, oy = int(outer.get("x") or 0), int(outer.get("y") or 0)
    ow, oh = int(outer.get("width") or 0), int(outer.get("height") or 0)
    ix, iy = int(inner.get("x") or 0), int(inner.get("y") or 0)
    iw, ih = int(inner.get("width") or 0), int(inner.get("height") or 0)
    return ox <= ix and oy <= iy and ix + iw <= ox + ow and iy + ih <= oy + oh


def _is_containment(first: dict[str, Any], second: dict[str, Any]) -> bool:
    """True when one of the two is a container widget that fully holds the other."""
    if first.get("type") in CONTAINER_TYPES and _contains(first, second):
        return True
    return second.get("type") in CONTAINER_TYPES and _contains(second, first)


def _is_content(widget: dict[str, Any]) -> bool:
    """Background blocks legitimately sit under everything, so skip them."""
    props = widget.get("props") or {}
    if widget.get("type") == "card" and not str(props.get("title") or "").strip() and not str(props.get("content") or "").strip():
        return False
    if widget.get("type") == "text" and not str(props.get("text") or "").strip():
        return False
    return widget.get("type") not in {"divider"}
