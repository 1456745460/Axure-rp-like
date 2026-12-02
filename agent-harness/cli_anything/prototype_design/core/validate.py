"""Static checks for a prototype document.

Export silently clips anything that overflows a page or a fixed-height table, so
these checks turn "looks fine in the editor" into a machine-readable report.

Every issue carries a ``severity``. ``ok`` only means "no error": a 1px text box
or an intentional layer stack is a warning, so it no longer blocks the "0 issue"
delivery gate. Behind the static pass, :func:`validate_render` runs the real
export in headless Chrome and reads back what the probe measured.
"""

from __future__ import annotations

import heapq
import html as html_module
import json
import math
import re
import shutil
import tempfile
import unicodedata
from pathlib import Path
from typing import Any, Iterable, Sequence

from cli_anything.prototype_design.core.style import camel_to_kebab, kebab_to_camel
from cli_anything.prototype_design.utils.browser import dump_dom, find_browser
from cli_anything.prototype_design.utils.node_backend import render_html

EMPTY_TEXT_TYPES = ("text", "button", "link", "tag")
CONTAINER_TYPES = ("card", "container", "dialog", "messagebox", "html")
INTERACTIVE_TYPES = frozenset({"button", "link", "input", "select", "tag"})
LAYER_BASE_TYPES = frozenset({"table", "card", "container", "html"})
# 小尺寸 icon 落在另一个控件的包围盒里是按钮/输入框的前缀图标，不是内容重叠。
DECORATION_TYPES = frozenset({"icon"})
DECORATION_MAX_SIZE = 48
DEFAULT_HEADER_HEIGHT = 34
DEFAULT_ROW_HEIGHT = 36
DEFAULT_TABLE_FONT_SIZE = 13
DEFAULT_TEXT_FONT_SIZE = 14
TEXT_PADDING_VERTICAL = 8
TEXT_LINE_HEIGHT = 1.5
# 导出 CSS：table.export-table th/td 的 padding: 8px，横向吃掉两倍。
TABLE_CELL_PADDING = 8
# 旧实现就允许 2px 误差（字体行高取整）；差值 ≤ 2px 现在降级为 warning。
TEXT_OVERFLOW_TOLERANCE = 2

ERROR_CODES = frozenset(
    {
        "out_of_bounds",
        "duplicate_id",
        "table_clipped",
        "table_overflows_page",
        "table_row_overflow",
        "dangling_action",
        "render_overflow",
    }
)
WARNING_CODES = frozenset({"empty_text", "overlapping"})


def table_required_height(props: dict[str, Any], style: dict[str, Any] | None = None) -> int:
    """表格真正需要的高度：表头（受 cellPadding 撑高）+ 行 + 边框/内边距。

    ``props.headerHeight`` 只是声明值，CSS 里 th 由 padding + 字号撑开：
    headerHeight=34 配 cellPadding=12 时真实表头 42px，导出会多出 8px。
    这里用与 ``src/utils/editor.js`` 的 ``tableHeaderHeight`` 同一套公式，
    静态校验和导出不再各算一套。
    """
    rows = props.get("rows") or []
    header = table_header_height(props, style)
    row_height = props.get("rowHeight") or DEFAULT_ROW_HEIGHT
    inset_y = style_inset(style)[1]
    return header + len(rows) * int(row_height) + 2 + int(round(inset_y))


def table_header_height(props: dict[str, Any], style: dict[str, Any] | None = None) -> int:
    declared = int(props.get("headerHeight") or DEFAULT_HEADER_HEIGHT)
    pad_y = table_cell_padding_y(props)
    font = float((style or {}).get("fontSize") or DEFAULT_TABLE_FONT_SIZE)
    return max(declared, math.ceil(pad_y * 2 + font * 1.5))


_PADDING_TOKEN = re.compile(r"-?\d*\.?\d+")


def _length_parts(value: Any) -> list[float]:
    if isinstance(value, (int, float)):
        return [float(value)]
    if value is None:
        return []
    text = str(value).strip()
    if not text or re.fullmatch(r"(?i)none|hidden|normal|initial|inherit|unset", text):
        return []
    return [float(token) for token in _PADDING_TOKEN.findall(text)]


def _expand_sides(value: Any) -> tuple[float, float, float, float] | None:
    parts = _length_parts(value)
    if not parts:
        return None
    if len(parts) == 1:
        return (parts[0],) * 4
    if len(parts) == 2:
        return (parts[0], parts[1], parts[0], parts[1])
    if len(parts) == 3:
        return (parts[0], parts[1], parts[2], parts[1])
    return tuple(parts[:4])  # type: ignore[return-value]


def style_inset(style: dict[str, Any] | None) -> tuple[float, float]:
    """style 的 border + padding → 内容盒收缩量（border-box 语义）。

    与 ``src/utils/editor.js`` 的 ``styleInset`` 对齐：表格列宽按
    ``width - inset_x`` 计算，否则 1px 边框就让 colgroup 比内容盒宽 2px。
    """
    style = style or {}
    if str(style.get("boxSizing") or style.get("box-sizing") or "").strip().lower() == "content-box":
        return 0.0, 0.0
    top = right = bottom = left = 0.0
    if "border" in style:
        parts = _length_parts(style["border"])
        size = parts[0] if parts else 0.0
        if size:
            top = right = bottom = left = size
    if "borderWidth" in style:
        sides = _expand_sides(style["borderWidth"])
        if sides:
            top, right, bottom, left = sides
    for key, index in (("borderTop", 0), ("borderRight", 1), ("borderBottom", 2), ("borderLeft", 3)):
        if key in style:
            sides = [top, right, bottom, left]
            sides[index] = (_length_parts(style[key]) or [0.0])[0]
            top, right, bottom, left = sides
    if "padding" in style:
        sides = _expand_sides(style["padding"])
        if sides:
            top, right, bottom, left = top + sides[0], right + sides[1], bottom + sides[2], left + sides[3]
    for key, index in (("paddingTop", 0), ("paddingRight", 1), ("paddingBottom", 2), ("paddingLeft", 3)):
        if key in style:
            sides = [top, right, bottom, left]
            sides[index] += (_length_parts(style[key]) or [0.0])[0]
            top, right, bottom, left = sides
    return left + right, top + bottom


def estimated_text_height(
    text: str,
    width: int,
    font_size: float,
    *,
    padding: float = TEXT_PADDING_VERTICAL,
    line_height: float = TEXT_LINE_HEIGHT,
) -> int:
    """Approximate the rendered height of a text box (CJK 1em, Latin ≈0.55em).

    ``padding`` is the vertical padding total and ``line_height`` the multiplier;
    both default to the ``.w-text`` box model but a widget that sets
    ``style.padding``/``style.lineHeight`` must be measured with its own values,
    otherwise a deliberately compact label is reported as overflowing.
    """
    if width <= 0 or font_size <= 0:
        return 0
    lines = 0
    for paragraph in str(text).split("\n"):
        visual = sum(font_size if unicodedata.east_asian_width(char) in "WF" else font_size * 0.55 for char in paragraph)
        lines += max(1, math.ceil(visual / width))
    return round(lines * font_size * line_height + padding)


def text_box_metrics(style: dict[str, Any] | None, font_size: float = DEFAULT_TEXT_FONT_SIZE) -> tuple[float, float]:
    """``(verticalPadding, lineHeightMultiplier)`` read from a widget's style.

    Falls back to the ``.w-text`` box model (4px top/bottom + 1.5 line height) when
    the widget does not override it, so static estimates follow hand-tuned boxes.
    """
    style = style or {}
    padding = _vertical_padding(style, font_size)
    if padding is None:
        padding = float(TEXT_PADDING_VERTICAL)
    line_height = _line_height(style, font_size)
    if line_height is None:
        line_height = float(TEXT_LINE_HEIGHT)
    return padding, line_height


def _vertical_padding(style: dict[str, Any], font_size: float) -> float | None:
    top = _length(_style_value(style, "paddingTop"), font_size)
    bottom = _length(_style_value(style, "paddingBottom"), font_size)
    if top is not None or bottom is not None:
        return (top or 0.0) + (bottom or 0.0)
    raw = _style_value(style, "padding")
    if raw is None:
        return None
    parts = _length_list(raw, font_size)
    if not parts:
        return None
    if len(parts) == 1:
        return parts[0] * 2
    if len(parts) >= 3:
        return parts[0] + parts[2]
    # 两值写法：上下 / 左右，纵向内边距是同一个值。
    return parts[0] * 2


def _line_height(style: dict[str, Any], font_size: float) -> float | None:
    raw = _style_value(style, "lineHeight")
    if raw is None:
        return None
    text = str(raw).strip().lower()
    if not text or text in {"normal", "inherit", "initial", "unset", "auto"}:
        return None
    number = _length(raw, font_size)
    if number is None or number <= 0:
        return None
    # 无单位是倍数；px/em 换算回倍数，估算器只用倍数。
    if _has_unit(raw) and font_size > 0:
        return number / font_size
    return number


def _style_value(style: dict[str, Any], key: str) -> Any:
    """Look a CSS declaration up under its camelCase or kebab-case spelling."""
    for candidate in (key, camel_to_kebab(key), kebab_to_camel(key)):
        if candidate in style:
            return style[candidate]
    return None


def _length(value: Any, font_size: float = DEFAULT_TEXT_FONT_SIZE) -> float | None:
    """Parse a CSS length into px; ``None`` when it cannot be resolved."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().lower()
    if not text:
        return None
    match = re.match(r"^(-?\d+(?:\.\d+)?)\s*(px|em|rem|pt|%)?$", text)
    if not match:
        return None
    number = float(match.group(1))
    unit = match.group(2) or ""
    if unit in {"em", "rem"}:
        return number * font_size
    if unit == "pt":
        return number * 4 / 3
    if unit == "%":
        # 百分比内边距是相对宽度，静态估算无解：当作未设置，回退默认盒模型。
        return None
    return number


def _length_list(value: Any, font_size: float = DEFAULT_TEXT_FONT_SIZE) -> list[float]:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return [float(value)]
    parts: list[float] = []
    for piece in str(value).split():
        number = _length(piece, font_size)
        if number is None:
            return []
        parts.append(number)
    return parts


def _has_unit(value: Any) -> bool:
    if isinstance(value, (int, float)):
        return False
    return bool(re.search(r"[a-z%]", str(value).strip().lower()))


def table_cell_padding(props: dict[str, Any] | None) -> float:
    """Horizontal padding one cell eats on each side (``props.cellPadding``)."""
    props = props or {}
    raw = props.get("cellPadding")
    if raw is None:
        return float(TABLE_CELL_PADDING)
    parts = _length_list(raw)
    if not parts:
        return float(TABLE_CELL_PADDING)
    if len(parts) == 1:
        return parts[0]
    if len(parts) >= 3:
        return (parts[1] + parts[3]) / 2
    return parts[1]


def table_cell_padding_y(props: dict[str, Any] | None) -> float:
    """Vertical cell padding; ``cellPadding`` 的 2/3/4 值写法按 CSS 简写取值。"""
    props = props or {}
    raw = props.get("cellPadding")
    if raw is None:
        return float(TABLE_CELL_PADDING)
    parts = _length_list(raw)
    if not parts:
        return float(TABLE_CELL_PADDING)
    if len(parts) == 1:
        return parts[0]
    if len(parts) >= 3:
        return (parts[0] + parts[2]) / 2
    return parts[0]

def validate_design(
    project: dict[str, Any],
    *,
    overlap: bool = False,
    container_aware: bool = True,
    ignore_containers: bool = False,
    allow_layer: bool = False,
    ignore_widgets: Iterable[str] = (),
) -> dict[str, Any]:
    """Report geometry, copy, table and action problems. Never mutates the document."""
    issues: list[dict[str, Any]] = []
    ignored_overlaps = 0
    ignored_ids = _id_set(ignore_widgets)
    pages = list(project.get("pages") or [])
    page_ids = {str(page.get("id")) for page in pages}
    widget_ids = {
        str(widget.get("id"))
        for page in pages
        for widget in (page.get("widgets") or [])
    }

    def report(
        page: dict[str, Any],
        widget: dict[str, Any] | None,
        code: str,
        message: str,
        severity: str | None = None,
    ) -> None:
        entry: dict[str, Any] = {
            "page": page.get("name"),
            "pageId": page.get("id"),
            "code": code,
            "severity": severity or _default_severity(code),
            "message": message,
        }
        if widget:
            entry["widgetId"] = widget.get("id")
            entry["widgetType"] = widget.get("type")
            entry["widgetName"] = widget.get("name")
        issues.append(entry)

    for page in pages:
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
                props = widget.get("props") or {}
                # 纯图标按钮（text 为空 + icon）与默认隐藏的弹层不该报“导出后不可见”。
                if not props.get("icon") and not _is_hidden(widget):
                    report(page, widget, "empty_text", "文本类控件的 text 为空，导出后不可见")
            if widget.get("type") == "text":
                props = widget.get("props") or {}
                text = str(props.get("text") or "")
                if text.strip():
                    style = widget.get("style") or {}
                    font_size = float(style.get("fontSize") or DEFAULT_TEXT_FONT_SIZE)
                    padding, line_height = text_box_metrics(style, font_size)
                    needed = estimated_text_height(
                        text, w, font_size, padding=padding, line_height=line_height
                    )
                    if needed > h:
                        over = needed - h
                        severity = "warning" if over <= TEXT_OVERFLOW_TOLERANCE else "error"
                        detail = (
                            f"仅差 {over}px（≤{TEXT_OVERFLOW_TOLERANCE}px 容差，降级为 warning）"
                            if severity == "warning"
                            else "会与下方控件重叠"
                        )
                        report(
                            page,
                            widget,
                            "text_overflow",
                            f"文本约需 {needed}px 高（含 {padding:g}px 上下内边距与 {line_height:g} 行高），"
                            f"当前 {h}px，{detail}",
                            severity,
                        )
            if widget.get("type") == "table":
                props = widget.get("props") or {}
                need = table_required_height(props, widget.get("style"))
                if props.get("autoHeight") is False and need > h:
                    report(page, widget, "table_clipped", f"表格固定高 {h}px，内容需要 {need}px，末行会被裁掉")
                elif need > h and y + need > height:
                    report(page, widget, "table_overflows_page", f"表格撑高到 {need}px 后会超出画布底部")
                row_overflow = _table_row_overflow(widget)
                if row_overflow:
                    needed, row_index, column_index, row_height = row_overflow
                    report(
                        page,
                        widget,
                        "table_row_overflow",
                        f"第 {row_index + 1} 行第 {column_index + 1} 列的单元格折行需要 {needed}px，"
                        f"rowHeight={row_height}，末行会被裁掉",
                    )
            kind, target = _action_target(widget)
            if kind == "goto" and (not target or target not in page_ids):
                report(
                    page,
                    widget,
                    "dangling_action",
                    f"goto 目标页面不存在：{target or '（空）'}，点击后不会切页",
                )
            elif kind == "toggle":
                targets = _action_toggle_targets(widget)
                missing = [item for item in targets if item not in widget_ids]
                if not targets or missing:
                    report(
                        page,
                        widget,
                        "dangling_action",
                        f"toggle 目标控件不存在：{'、'.join(missing) or '（空）'}，点击后不会显示/隐藏",
                    )

        if overlap:
            # 隐藏控件（弹层遮罩/面板）不参与重叠：它们平时 display:none，不会互相遮挡。
            for first, second in _candidate_pairs([item for item in widgets if not _is_hidden(item)]):
                if not (_is_content(first) and _is_content(second)):
                    continue
                if first.get("id") in ignored_ids or second.get("id") in ignored_ids:
                    continue
                # 控件自己声明忽略重叠（装饰图标、刻意叠放的角标）。
                if _ignores_overlap(first) or _ignores_overlap(second):
                    ignored_overlaps += 1
                    continue
                # 小尺寸 icon 落在按钮/输入框包围盒内：它是图标，不是重叠内容。
                if _is_decoration(first, second):
                    ignored_overlaps += 1
                    continue
                if ignore_containers and (first.get("type") in CONTAINER_TYPES or second.get("type") in CONTAINER_TYPES):
                    ignored_overlaps += 1
                    continue
                # 卡片/容器/弹窗包住自己的文字是正常层级，不该报重叠。
                if container_aware and _is_containment(first, second):
                    ignored_overlaps += 1
                    continue
                # 交互控件刻意叠在表格/卡片等底板上（没有 rowActions 时的操作列做法）。
                if allow_layer and _is_layer_stack(first, second):
                    ignored_overlaps += 1
                    continue
                report(
                    page,
                    second,
                    "overlapping",
                    f"与 {first.get('id')} 重叠（内容控件之间不应叠放）",
                )

    error_count = sum(1 for issue in issues if issue["severity"] == "error")
    warning_count = sum(1 for issue in issues if issue["severity"] == "warning")
    result: dict[str, Any] = {
        "ok": error_count == 0,
        "issueCount": len(issues),
        "errorCount": error_count,
        "warningCount": warning_count,
        "issues": issues,
    }
    if overlap:
        result["ignoredOverlaps"] = ignored_overlaps
    return result


def validate_render(
    project: dict[str, Any],
    *,
    browser: str | None = None,
    timeout: float = 60.0,
) -> dict[str, Any]:
    """Export each page with the overflow probe and read measurements from headless Chrome.

    Static checks only approximate text / ``html`` widget heights; the probe
    measures ``scrollHeight`` / ``scrollWidth`` in the real export. Each page is
    rendered on its own (the probe only measures the active page), so a multi-page
    project is fully checked instead of just its first screen.

    When the probe returns nothing (old exporter, script disabled) the result is a
    warning, not an error: ``--render`` must never make a valid document fail.
    """
    engine = find_browser(browser)
    pages = project.get("pages") or []
    if not pages:
        return {
            "ok": True,
            "overflowCount": 0,
            "overflows": [],
            "method": "headless-chrome",
            "warning": "项目没有页面",
        }
    overflows: list[dict[str, Any]] = []
    probe_seen = False
    for page in pages:
        single = {
            "name": f"{project.get('name') or '原型'} · {page.get('name') or ''}",
            "tree": [],
            "pages": [page],
            "currentPageId": page["id"],
        }
        if isinstance(project.get("theme"), dict):
            single["theme"] = project["theme"]
        if isinstance(project.get("customCss"), str) and project["customCss"].strip():
            single["customCss"] = project["customCss"]
        html_text = render_html(single, {"probe": True, "bare": True})
        workdir = tempfile.mkdtemp(prefix="prototype-validate-")
        try:
            html_path = Path(workdir) / "index.html"
            html_path.write_text(html_text, encoding="utf-8")
            dom = dump_dom(engine, str(html_path), timeout)
        finally:
            shutil.rmtree(workdir, ignore_errors=True)
        parsed = parse_render_overflow(dom)
        if parsed is None:
            continue
        probe_seen = True
        for entry in parsed:
            if not entry.get("pageId"):
                entry["pageId"] = page["id"]
            overflows.append(entry)
    if not probe_seen:
        return {
            "ok": True,
            "overflowCount": 0,
            "overflows": [],
            "method": "headless-chrome",
            "warning": "探针未返回数据",
        }
    return {
        "ok": not overflows,
        "overflowCount": len(overflows),
        "overflows": overflows,
        "method": "headless-chrome",
    }


_OVERFLOW_ATTR = re.compile(
    r"""data-render-overflow\s*=\s*(?:"([^"]*)"|'([^']*)')""",
    re.IGNORECASE,
)


def parse_render_overflow(dom: str) -> list[dict[str, Any]] | None:
    """Read ``<body data-render-overflow="[...]">`` from ``--dump-dom`` output.

    Returns ``None`` when the attribute is absent (probe did not run), ``[]``
    when the probe ran and found no overflow.
    """
    match = _OVERFLOW_ATTR.search(dom or "")
    if not match:
        return None
    raw = match.group(1) if match.group(1) is not None else match.group(2)
    try:
        rows = json.loads(html_module.unescape(raw))
    except (TypeError, ValueError):
        return None
    if not isinstance(rows, list):
        return None
    overflows: list[dict[str, Any]] = []
    seen: dict[tuple[str, str], dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        widget_id = row.get("id") or row.get("widgetId")
        page_id = row.get("pageId")
        entry = {
            "pageId": page_id,
            "widgetId": widget_id,
            "dy": _number(row.get("dy")),
            "dx": _number(row.get("dx")),
            "severity": "error",
            "code": "render_overflow",
        }
        cells = row.get("cells")
        if isinstance(cells, list) and cells:
            entry["cells"] = cells[:3]
        key = (str(page_id or ""), str(widget_id or ""))
        previous = seen.get(key)
        if previous is not None:
            # 同一个控件可能被多个选择器命中：保留最大的溢出量，不重复报。
            previous["dy"] = max(previous["dy"], entry["dy"])
            previous["dx"] = max(previous["dx"], entry["dx"])
            continue
        seen[key] = entry
        overflows.append(entry)
    # 与静态 text_overflow 的 2px 容差保持一致：亚像素/缩放取整不算溢出。
    return [item for item in overflows if abs(item["dy"]) > 2 or abs(item["dx"]) > 1]


def _default_severity(code: str) -> str:
    if code in ERROR_CODES:
        return "error"
    if code in WARNING_CODES:
        return "warning"
    # 未知 code 按 error 处理，新的校验项不会因为忘了登记而悄悄放行。
    return "error"


def _id_set(values: Any) -> set[str]:
    if not values:
        return set()
    if isinstance(values, str):
        return {values}
    return {str(value) for value in values if value}


def _number(value: Any, default: float = 0) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return int(number) if number.is_integer() else number


def _action_toggle_targets(widget: dict[str, Any]) -> list[str]:
    """All toggle targets; multi-target actions store ``targetIds``, old files ``targetId``."""
    action = widget.get("action")
    if isinstance(action, dict):
        raw = action.get("targetIds")
        if isinstance(raw, (list, tuple)) and raw:
            return [str(item).strip() for item in raw if str(item).strip()]
        target = action.get("targetId")
        return [part.strip() for part in str(target).split(",") if part.strip()] if target else []
    if isinstance(action, str) and ":" in action:
        kind, target = action.split(":", 1)
        if kind.strip().lower() == "toggle":
            return [part.strip() for part in target.split(",") if part.strip()]
    return []


def _action_target(widget: dict[str, Any]) -> tuple[str, str]:
    """Return ``(type, targetId)`` for a widget action, tolerating the string form."""
    action = widget.get("action")
    if isinstance(action, dict):
        kind = str(action.get("type") or "").strip().lower()
        target = action.get("targetId")
        return kind, str(target).strip() if target else ""
    if isinstance(action, str) and ":" in action:
        kind, target = action.split(":", 1)
        return kind.strip().lower(), target.strip()
    return "", ""


def _z_index(widget: dict[str, Any]) -> float:
    try:
        return float(widget.get("zIndex") or 0)
    except (TypeError, ValueError):
        return 0.0


def _is_layer_stack(first: dict[str, Any], second: dict[str, Any]) -> bool:
    """True when an interactive widget deliberately sits above a background block."""
    first_type, second_type = first.get("type"), second.get("type")
    if first_type in INTERACTIVE_TYPES and second_type in LAYER_BASE_TYPES:
        return _z_index(first) - _z_index(second) >= 1
    if second_type in INTERACTIVE_TYPES and first_type in LAYER_BASE_TYPES:
        return _z_index(second) - _z_index(first) >= 1
    return False


def _candidate_pairs(widgets: Sequence[dict[str, Any]]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """Every intersecting pair, in the same order the old O(n²) double loop produced.

    A sorted sweep on the x axis keeps only widgets whose right edge is still to
    the right of the current left edge ("active set"), so a page of 500 widgets
    costs roughly the number of real candidates instead of 125k comparisons.
    """
    positioned: list[tuple[int, int, int, dict[str, Any]]] = []
    for index, widget in enumerate(widgets):
        x = int(widget.get("x") or 0)
        positioned.append((index, x, x + int(widget.get("width") or 0), widget))
    positioned.sort(key=lambda item: (item[1], item[0]))

    active: dict[int, dict[str, Any]] = {}
    right_edges: list[tuple[int, int]] = []
    pairs: list[tuple[int, int]] = []
    for index, x, right, widget in positioned:
        while right_edges and right_edges[0][0] <= x:
            _, expired = heapq.heappop(right_edges)
            active.pop(expired, None)
        for other_index, other in active.items():
            if _intersects(widget, other):
                pairs.append((other_index, index) if other_index < index else (index, other_index))
        active[index] = widget
        heapq.heappush(right_edges, (right, index))
    pairs.sort()
    return [(widgets[first], widgets[second]) for first, second in pairs]


def _table_row_overflow(widget: dict[str, Any]) -> tuple[int, int, int, int] | None:
    """Worst cell wrap for a table: ``(neededHeight, rowIndex, columnIndex, rowHeight)``.

    ``rowHeight`` is fixed but cell text is not: a 45-character path wraps into
    2-3 lines and the flow grows past the computed table height, so the last row
    gets clipped by the card around it. ``estimated_text_height`` is the same
    estimator the editor uses for text boxes.
    """
    props = widget.get("props") or {}
    rows = props.get("rows") or []
    if not rows:
        return None
    widths = _table_column_widths(widget)
    if not widths:
        return None
    row_height = int(props.get("rowHeight") or DEFAULT_ROW_HEIGHT)
    font_size = float((widget.get("style") or {}).get("fontSize") or DEFAULT_TABLE_FONT_SIZE)
    cell_padding = table_cell_padding(props)
    limit = row_height + 1
    worst: tuple[int, int, int, int] | None = None
    for row_index, row in enumerate(rows):
        if not isinstance(row, (list, tuple)):
            continue
        for column_index, cell in enumerate(row):
            text = _cell_text(cell)
            if not text.strip():
                continue
            column_width = widths[column_index] if column_index < len(widths) else widths[-1]
            usable = int(max(1.0, float(column_width) - cell_padding * 2))
            needed = estimated_text_height(text, usable, font_size)
            if needed > limit and (worst is None or needed > worst[0]):
                worst = (needed, row_index, column_index, row_height)
    return worst


def _table_column_widths(widget: dict[str, Any]) -> list[float]:
    props = widget.get("props") or {}
    columns = props.get("columns") or []
    rows = props.get("rows") or []
    count = max(
        len(columns),
        max((len(row) for row in rows if isinstance(row, (list, tuple))), default=0),
    )
    if count <= 0:
        return []
    table_width = float(widget.get("width") or 0)
    if table_width <= 0:
        table_width = float(count * 120)
    else:
        table_width = max(1.0, table_width - style_inset(widget.get("style"))[0])
    declared = props.get("columnWidths") or []
    mode = str(props.get("columnWidthMode") or "").strip().lower()
    if mode in {"%", "percent", "percentage"}:
        # 百分比列宽：值按表宽的百分数换算，缺省列平分 100%。
        values = [_positive_number(declared, index) for index in range(count)]
        return [
            table_width * (value if value is not None else 100.0 / count) / 100.0
            for value in values
        ]
    if mode == "px":
        values = [_positive_number(declared, index) for index in range(count)]
        widths = [value if value is not None else table_width / count for value in values]
        total = sum(widths)
        if total > 0:
            if total <= table_width:
                # 与编辑器一致：px 模式剩余宽度补给最后一列。
                widths[-1] += table_width - total
            else:
                widths = [value * table_width / total for value in widths]
        return widths
    # 默认 weight 模式（或未声明列宽）：按平均列宽估算。
    return [table_width / count] * count


def _positive_number(values: Sequence[Any], index: int) -> float | None:
    if index >= len(values):
        return None
    try:
        number = float(values[index])
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _cell_text(cell: Any) -> str:
    if isinstance(cell, dict):
        return str(cell.get("text") or "")
    return "" if cell is None else str(cell)


def _is_hidden(widget: dict[str, Any]) -> bool:
    """``display:none`` is how a modal/overlay waits off-canvas; it must not count as visible."""
    style = widget.get("style") or {}
    return str(style.get("display") or "").strip().lower() == "none"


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


def _is_decoration(first: dict[str, Any], second: dict[str, Any]) -> bool:
    """A small icon inside another widget's box is that widget's icon.

    Building a search box as ``input`` + a separate ``icon`` widget is the only
    way to get an icon into a field without ``props.icon``; the icon sits fully
    inside the input's bounding box, which is decoration, not an overlap.
    """
    for inner, outer in ((first, second), (second, first)):
        if inner.get("type") not in DECORATION_TYPES:
            continue
        width, height = int(inner.get("width") or 0), int(inner.get("height") or 0)
        if width <= 0 or height <= 0:
            continue
        if width > DECORATION_MAX_SIZE or height > DECORATION_MAX_SIZE:
            continue
        if _contains(outer, inner):
            return True
    return False


def _ignores_overlap(widget: dict[str, Any]) -> bool:
    """``ignoreOverlap`` on the widget or in its props opts out of overlap checks."""
    props = widget.get("props") or {}
    return bool(widget.get("ignoreOverlap") or props.get("ignoreOverlap"))


def _is_content(widget: dict[str, Any]) -> bool:
    """Background blocks legitimately sit under everything, so skip them."""
    props = widget.get("props") or {}
    if widget.get("type") == "card" and not str(props.get("title") or "").strip() and not str(props.get("content") or "").strip():
        return False
    if widget.get("type") == "text" and not str(props.get("text") or "").strip():
        return False
    return widget.get("type") not in {"divider"}
