"""Page scaffolds and reusable blocks.

Building an admin prototype used to mean placing ~460 widgets by hand with
absolute coordinates. These scaffolds place the common skeleton once so an agent
can start from a working layout instead of pixel arithmetic.
"""

from __future__ import annotations

from typing import Any, Iterable, Sequence

from cli_anything.prototype_design.core.project import DocumentError, add_page, current_page, find_page
from cli_anything.prototype_design.core.widgets import add_widget, resize_widget, set_widget
from cli_anything.prototype_design.utils.node_backend import widget_defaults

NAV_BG = "#111827"
NAV_ACTIVE = "#2563eb"
NAV_TEXT = "#e5e7eb"
NAV_MUTED = "#9ca3af"
PAGE_BG = "#f5f7fb"
TOPBAR_BG = "#ffffff"
CARD_BORDER = "#e5e7eb"
MUTED_TEXT = "#6b7280"

_DEFAULTS: dict[str, dict[str, Any]] = {}


def _defaults(kind: str) -> dict[str, Any]:
    if kind not in _DEFAULTS:
        _DEFAULTS[kind] = widget_defaults(kind)
    return _DEFAULTS[kind]


def _page(project: dict[str, Any], page_id: str | None) -> dict[str, Any]:
    if page_id:
        page = find_page(project, page_id)
        if not page:
            raise DocumentError(f"页面不存在：{page_id}")
        return page
    page = current_page(project)
    if not page:
        raise DocumentError("当前没有页面")
    return page


def _add(
    project: dict[str, Any],
    page: dict[str, Any],
    kind: str,
    x: float,
    y: float,
    width: float,
    height: float,
    *,
    props: dict[str, Any] | None = None,
    style: dict[str, Any] | None = None,
    name: str | None = None,
) -> str:
    widget = add_widget(
        project,
        _defaults(kind),
        x,
        y,
        props=props or {},
        style=style or {},
        page_id=page["id"],
    )
    resize_widget(project, widget["id"], width, height, page_id=page["id"])
    if name:
        set_widget(project, widget["id"], name=name, page_id=page["id"])
    return widget["id"]


def _text_height(size: int, lines: int = 1) -> int:
    """`.w-text` 的盒高：行高 fontSize×1.5 + 4px 上下内边距（validate 用同一公式）。"""
    return round(size * 1.5 * lines) + 8


def _label(
    project: dict[str, Any],
    page: dict[str, Any],
    text: str,
    x: float,
    y: float,
    width: float,
    height: float = 22,
    *,
    size: int = 13,
    color: str = MUTED_TEXT,
    bold: bool = False,
    align: str = "left",
) -> str:
    # 盒高不足会把文字裁掉或压到下一行控件上，因此按字体大小自动撑高。
    fitted = max(int(height), _text_height(size))
    return _add(
        project,
        page,
        "text",
        x,
        y,
        width,
        fitted,
        props={"text": text},
        style={"fontSize": size, "color": color, "fontWeight": 700 if bold else 400, "textAlign": align},
        name=text,
    )


def scaffold_admin(
    project: dict[str, Any],
    *,
    name: str = "首页",
    nav: Sequence[str] | None = None,
    active: str | None = None,
    brand: str | None = None,
    subtitle: str = "BUILD · DEPLOY · MANAGE",
    sidebar: int = 224,
    topbar: int = 72,
) -> dict[str, Any]:
    """Create an admin page: dark sidebar, top bar and a content region."""
    brand = (brand or str(project.get("name") or "")).strip() or "原型"
    items = [str(item).strip() for item in (nav or ["项目集", "服务器", "JDK", "Maven"]) if str(item).strip()]
    if not items:
        raise DocumentError("导航项不能为空")
    current = (active or items[0]).strip()
    if current not in items:
        raise DocumentError(f"active 必须是 nav 里的一项：{current}")

    created = add_page(project, name)
    page = find_page(project, created["page"]["id"])
    width, height = int(page["width"]), int(page["height"])
    content_width = width - sidebar

    _add(
        project,
        page,
        "card",
        0,
        0,
        sidebar,
        height,
        props={"title": "", "content": ""},
        style={"background": NAV_BG, "border": "0", "borderRadius": 0, "padding": 0, "boxShadow": "none"},
        name="侧栏背景",
    )
    _add(
        project,
        page,
        "card",
        sidebar,
        0,
        content_width,
        height,
        props={"title": "", "content": ""},
        style={"background": PAGE_BG, "border": "0", "borderRadius": 0, "padding": 0, "boxShadow": "none"},
        name="主内容背景",
    )
    _add(
        project,
        page,
        "card",
        sidebar,
        0,
        content_width,
        topbar,
        props={"title": "", "content": ""},
        style={"background": TOPBAR_BG, "border": "0", "borderRadius": 0, "padding": 0, "boxShadow": "none"},
        name="顶栏",
    )
    _add(project, page, "divider", sidebar, topbar, content_width, 1, name="顶栏分隔线")

    _label(project, page, brand, 24, 24, sidebar - 48, 28, size=18, color="#ffffff", bold=True)
    _label(project, page, subtitle, 24, 61, sidebar - 48, 16, size=8, color="#4b5563", bold=True)
    _add(project, page, "divider", 24, 88, sidebar - 48, 1, name="品牌分隔线")
    _label(project, page, "工作台", 24, 108, sidebar - 48, 20, size=11, color="#6b7280", bold=True)

    y = 144
    for item in items:
        is_active = item == current
        if is_active:
            _add(
                project,
                page,
                "card",
                16,
                y,
                sidebar - 32,
                44,
                props={"title": "", "content": ""},
                style={"background": NAV_ACTIVE, "border": "0", "borderRadius": 7, "padding": 0, "boxShadow": "none"},
                name="当前导航",
            )
        _label(
            project,
            page,
            item,
            32,
            y + 11,
            sidebar - 64,
            24,
            size=14,
            color="#ffffff" if is_active else NAV_TEXT,
            bold=is_active,
        )
        y += 56

    return {
        "page": page["id"],
        "pageName": page["name"],
        "sidebar": {"x": 0, "y": 0, "width": sidebar, "height": height},
        "topbar": {"x": sidebar, "y": 0, "width": content_width, "height": topbar},
        "content": {"x": sidebar, "y": topbar, "width": content_width, "height": height - topbar},
        "activeNav": current,
    }


def add_stats(
    project: dict[str, Any],
    *,
    x: float,
    y: float,
    width: float = 1136,
    count: int = 4,
    gap: float = 24,
    height: float = 100,
    labels: Sequence[str] | None = None,
    values: Sequence[str] | None = None,
    page_id: str | None = None,
) -> dict[str, Any]:
    """Place N metric cards in one row."""
    page = _page(project, page_id)
    count = max(1, min(int(count), 8))
    labels = list(labels or [])[:count] or [f"指标 {index + 1}" for index in range(count)]
    values = list(values or [])[:count] or ["0" for _ in range(count)]
    if len(labels) < count or len(values) < count:
        raise DocumentError(f"labels 与 values 都需要 {count} 项")
    card_width = (width - gap * (count - 1)) / count
    ids: list[str] = []
    for index in range(count):
        left = x + index * (card_width + gap)
        ids.append(
            _add(
                project,
                page,
                "card",
                round(left),
                y,
                round(card_width),
                height,
                props={"title": "", "content": ""},
                style={"background": "#ffffff", "border": f"1px solid {CARD_BORDER}", "borderRadius": 10, "padding": 0},
                name=f"指标卡 {labels[index]}",
            )
        )
        _label(project, page, labels[index], round(left) + 24, y + 18, round(card_width) - 48, 22, size=12, color=MUTED_TEXT)
        _label(project, page, str(values[index]), round(left) + 24, y + 46, round(card_width) - 48, 36, size=25, color="#111827", bold=True)
    return {"page": page["id"], "widgets": ids, "count": count, "cardWidth": round(card_width)}


def add_table_block(
    project: dict[str, Any],
    *,
    x: float,
    y: float,
    width: float = 1136,
    title: str = "数据列表",
    subtitle: str = "",
    columns: Sequence[str],
    rows: Sequence[Sequence[Any]],
    column_widths: Sequence[float] | None = None,
    column_width_mode: str = "px",
    row_height: int = 44,
    with_filters: bool = True,
    with_pagination: bool = True,
    page_id: str | None = None,
) -> dict[str, Any]:
    """Filter bar + card + table + pagination, sized to stay uncropped."""
    page = _page(project, page_id)
    if not columns:
        raise DocumentError("columns 不能为空")
    if len(rows) > 50:
        raise DocumentError("行数超过 50，请分页后分次添加")
    cursor = y
    ids: list[str] = []
    if with_filters:
        filter_height = 88
        _add(
            project,
            page,
            "card",
            x,
            cursor,
            width,
            filter_height,
            props={"title": "", "content": ""},
            style={"background": "#ffffff", "border": f"1px solid {CARD_BORDER}", "borderRadius": 10, "padding": 0},
            name="筛选区",
        )
        _label(project, page, "筛选", x + 24, cursor + 14, 120, 20, size=12, bold=True, color="#374151")
        _add(
            project,
            page,
            "input",
            x + 24,
            cursor + 40,
            min(320, width / 3),
            38,
            props={"value": "", "placeholder": "输入关键词"},
            style={"borderRadius": 6, "fontSize": 13},
            name="搜索框",
        )
        cursor += filter_height + 24

    header_height = 34
    body_height = int(row_height) * len(rows)
    table_height = header_height + body_height + 2
    # 表格 76px 起，分页在表格下留 12px，再加 12px 卡片内边距——不能压在表格末行上。
    card_height = table_height + 138
    card_id = _add(
        project,
        page,
        "card",
        x,
        cursor,
        width,
        card_height,
        props={"title": "", "content": ""},
        style={"background": "#ffffff", "border": f"1px solid {CARD_BORDER}", "borderRadius": 10, "padding": 0},
        name="表格卡",
    )
    ids.append(card_id)
    _label(project, page, title, x + 24, cursor + 18, width - 48, 28, size=16, bold=True, color="#111827")
    if subtitle:
        _label(project, page, subtitle, x + 24, cursor + 50, width - 48, 22, size=12, color=MUTED_TEXT)
    table_id = _add(
        project,
        page,
        "table",
        x + 24,
        cursor + 76,
        width - 48,
        table_height,
        props={
            "columns": list(columns),
            "rows": [list(row) for row in rows],
            "columnWidths": list(column_widths) if column_widths else None,
            "columnWidthMode": column_width_mode,
            "headerHeight": header_height,
            "rowHeight": int(row_height),
            "autoHeight": True,
        },
        name="数据表格",
    )
    ids.append(table_id)
    if with_pagination:
        _add(
            project,
            page,
            "pagination",
            x + width - 450,
            cursor + 76 + table_height + 12,
            420,
            38,
            props={"total": len(rows), "pageSize": 10, "currentPage": 1},
            name="分页",
        )
    return {
        "page": page["id"],
        "widgets": ids,
        "tableHeight": table_height,
        "blockHeight": (cursor - y) + card_height,
    }


def add_form_block(
    project: dict[str, Any],
    *,
    x: float,
    y: float,
    width: float = 1136,
    title: str = "基本信息",
    fields: Iterable[dict[str, Any]],
    columns: int = 3,
    gap: float = 24,
    page_id: str | None = None,
) -> dict[str, Any]:
    """Labelled form rows: each field is a label plus an input/select/number."""
    page = _page(project, page_id)
    items = list(fields)
    if not items:
        raise DocumentError("fields 不能为空")
    columns = max(1, min(int(columns), 4))
    column_width = (width - gap * (columns - 1)) / columns
    row_height = 78
    rows = (len(items) + columns - 1) // columns
    block_height = 56 + rows * row_height
    _add(
        project,
        page,
        "card",
        x,
        y,
        width,
        block_height,
        props={"title": "", "content": ""},
        style={"background": "#ffffff", "border": f"1px solid {CARD_BORDER}", "borderRadius": 10, "padding": 0},
        name=f"表单卡 {title}",
    )
    _label(project, page, title, x + 24, y + 20, width - 48, 28, size=16, bold=True, color="#111827")
    ids: list[str] = []
    for index, field in enumerate(items):
        column = index % columns
        row = index // columns
        left = round(x + 24 + column * (column_width + gap))
        top = round(y + 60 + row * row_height)
        label = str(field.get("label") or f"字段 {index + 1}")
        kind = str(field.get("kind") or "input")
        required = bool(field.get("required"))
        _label(project, page, label + (" *" if required else ""), left, top, round(column_width) - 24, 22, size=13, color="#374151", bold=True)
        props: dict[str, Any] = {"value": field.get("value") or "", "placeholder": field.get("placeholder") or field.get("value") or label}
        if field.get("options"):
            kind = "select"
            props["options"] = list(field["options"])
        ids.append(
            _add(
                project,
                page,
                kind,
                left,
                top + 30,
                round(column_width) - 24,
                38 if kind != "textarea" else 96,
                props=props,
                style={"borderRadius": 6, "fontSize": 14},
                name=label,
            )
        )
    return {"page": page["id"], "widgets": ids, "blockHeight": block_height, "columns": columns}
