"""Page scaffolds and reusable blocks.

Building an admin prototype used to mean placing ~460 widgets by hand with
absolute coordinates. These scaffolds place the common skeleton once so an agent
can start from a working layout instead of pixel arithmetic.

Since v1.4 the chrome a scaffold creates is addressable: sidebar widgets use the
``nav_`` id prefix and top bar widgets ``topbar_``, and ``scaffold_admin``
returns ``navItems`` / ``chromeWidgetIds`` so a build script can wire ``goto``
navigation, add icons or copy the chrome to other pages without reading the
project JSON back by hand.

Every text box is sized with the same height formula ``validate`` uses
(:func:`_text_height` / :func:`estimated_text_height`), so a generated layout
does not report ``text_overflow`` and never clips a label.
"""

from __future__ import annotations

import unicodedata
from typing import Any, Iterable, Sequence

from cli_anything.prototype_design.core.actions import parse_action
from cli_anything.prototype_design.core.project import DocumentError, add_page, find_page, require_page
from cli_anything.prototype_design.core.validate import estimated_text_height
from cli_anything.prototype_design.core.widgets import add_widget, set_widget
from cli_anything.prototype_design.utils.node_backend import widget_defaults

NAV_BG = "#111827"
NAV_ACTIVE = "#2563eb"
NAV_TEXT = "#e5e7eb"
NAV_MUTED = "#9ca3af"
PAGE_BG = "#f5f7fb"
TOPBAR_BG = "#ffffff"
CARD_BORDER = "#e5e7eb"
MUTED_TEXT = "#6b7280"
# 与 src/utils/exportHtml.js 的 TABLE_VARIANTS 保持一致（表格描边方式）。
TABLE_VARIANTS = ("bordered", "plain", "zebra")
TEXT_COLOR = "#111827"
LABEL_COLOR = "#374151"
ERROR_COLOR = "#f56c6c"

# sync_chrome（page 命令）靠这两个前缀识别脚手架生成的母版控件。
CHROME_PREFIXES = ("nav_", "topbar_")

NAV_ROW_HEIGHT = 56
NAV_ICON_SIZE = 16
FIELD_GAP = 10
FORM_TOP_PADDING = 20

STATE_KINDS = ("empty", "loading", "error")
STATE_PRESETS: dict[str, dict[str, Any]] = {
    "empty": {
        "title": "暂无数据",
        "description": "当前筛选条件下没有记录，调整条件或新建一条。",
        "icon": "FolderOpened",
        "actionText": "新建",
        "color": "#909399",
    },
    "loading": {
        "title": "加载中",
        "description": "数据正在加载，请稍候。",
        "icon": "Loading",
        "actionText": None,
        "color": "#409eff",
    },
    "error": {
        "title": "加载失败",
        "description": "服务暂时不可用，请稍后重试。",
        "icon": "CircleCloseFilled",
        "actionText": "重试",
        "color": ERROR_COLOR,
    },
}

_DEFAULTS: dict[str, dict[str, Any]] = {}


def _defaults(kind: str) -> dict[str, Any]:
    if kind not in _DEFAULTS:
        _DEFAULTS[kind] = widget_defaults(kind)
    return _DEFAULTS[kind]


def _page(project: dict[str, Any], page_id: str | None) -> dict[str, Any]:
    return require_page(project, page_id)


def _clean(value: Any) -> str:
    return "" if value is None else str(value).strip()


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
    widget_id: str | None = None,
    action: dict[str, Any] | None = None,
    hidden: bool | None = None,
) -> str:
    widget = add_widget(
        project,
        _defaults(kind),
        x,
        y,
        props=props or {},
        style=style or {},
        action=action,
        page_id=page["id"],
        width=max(1, round(width)),
        height=max(1, round(height)),
        widget_id=widget_id,
        hidden=hidden,
    )
    if name:
        set_widget(project, widget["id"], name=name, page_id=page["id"])
    return widget["id"]


def _text_height(size: int, lines: int = 1) -> int:
    """`.w-text` 的盒高：行高 fontSize×1.5 + 4px 上下内边距（validate 用同一公式）。"""
    return round(size * 1.5 * lines) + 8


def _text_width(text: str, size: int) -> int:
    """一行不折行的自然宽度（CJK 按 1em，拉丁按 ≈0.55em，与 validate 一致）。"""
    widest = 0.0
    for paragraph in str(text).split("\n"):
        visual = sum(size if unicodedata.east_asian_width(char) in "WF" else size * 0.55 for char in paragraph)
        widest = max(widest, visual)
    return max(1, round(widest))


def _fit_height(text: str, width: float, size: int, *, minimum: int = 0) -> int:
    """足够容纳 `text` 的盒高，避免出现 text_overflow 或文字被裁切。"""
    needed = max(int(minimum), _text_height(size))
    box_width = int(width)
    if box_width > 0:
        needed = max(needed, estimated_text_height(str(text), box_width, float(size)))
    return needed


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
    widget_id: str | None = None,
    action: dict[str, Any] | None = None,
    hidden: bool | None = None,
) -> str:
    # 盒高不足会把文字裁掉或压到下一行控件上，因此按字体大小自动撑高。
    fitted = _fit_height(text, width, size, minimum=int(height))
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
        widget_id=widget_id,
        action=action,
        hidden=hidden,
    )


def _icon(
    project: dict[str, Any],
    page: dict[str, Any],
    name: str,
    x: float,
    y: float,
    size: int,
    *,
    color: str = "#409eff",
    widget_id: str | None = None,
) -> str:
    return _add(
        project,
        page,
        "icon",
        x,
        y,
        size,
        size,
        props={"icon": name or "Picture"},
        style={"color": color},
        name=f"图标 {name or 'Picture'}",
        widget_id=widget_id,
    )


def _background_card(
    project: dict[str, Any],
    page: dict[str, Any],
    x: float,
    y: float,
    width: float,
    height: float,
    *,
    background: str,
    name: str,
    widget_id: str | None = None,
    border_radius: int = 0,
) -> str:
    return _add(
        project,
        page,
        "card",
        x,
        y,
        width,
        height,
        props={"title": "", "content": ""},
        style={
            "background": background,
            "border": "0",
            "borderRadius": border_radius,
            "padding": 0,
            "boxShadow": "none",
        },
        name=name,
        widget_id=widget_id,
    )


def _resolve_page_ref(project: dict[str, Any], ref: Any) -> str | None:
    """`nav_goto` 的值：页面 id 优先，其次页面名称；都找不到时返回 None。"""
    text = _clean(ref)
    if not text:
        return None
    for page in project.get("pages") or []:
        if page.get("id") == text:
            return str(page["id"])
    for page in project.get("pages") or []:
        if _clean(page.get("name")) == text:
            return str(page["id"])
    return None


def _nav_goto_targets(
    project: dict[str, Any], nav_goto: dict[str, str] | None, items: Sequence[str]
) -> tuple[dict[str, str], list[str]]:
    targets: dict[str, str] = {}
    warnings: list[str] = []
    for label, ref in (nav_goto or {}).items():
        key = _clean(label)
        if not key:
            continue
        target = _resolve_page_ref(project, ref)
        if target is None:
            # 页面还没建就静默加 action 会成为悬挂动作，交给调用方补 goto 更安全。
            warnings.append(f"nav_goto 目标页面不存在，已跳过：{key}={_clean(ref)}")
            continue
        targets[key] = target
    unknown = [label for label in targets if label not in items]
    for label in unknown:
        warnings.append(f"nav_goto 的导航项不在 nav 里：{label}")
        targets.pop(label)
    return targets, warnings


def _nav_icon_map(
    nav_icons: dict[str, str] | str | None, items: Sequence[str]
) -> tuple[dict[str, str], list[str]]:
    if not nav_icons:
        return {}, []
    if isinstance(nav_icons, str):
        name = nav_icons.strip()
        return ({item: name for item in items} if name else {}), []
    icons: dict[str, str] = {}
    warnings: list[str] = []
    for label, name in nav_icons.items():
        key, icon_name = _clean(label), _clean(name)
        if not key or not icon_name:
            continue
        if key not in items:
            warnings.append(f"nav_icons 的导航项不在 nav 里：{key}")
            continue
        icons[key] = icon_name
    return icons, warnings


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
    nav_goto: dict[str, str] | None = None,
    nav_icons: dict[str, str] | str | None = None,
    breadcrumb: str | None = None,
    user: str | None = None,
    version: str | None = None,
) -> dict[str, Any]:
    """Create an admin page: dark sidebar, top bar and a content region.

    Sidebar widgets get ``nav_*`` ids and top bar widgets ``topbar_*`` ids so
    ``project sync-chrome`` can copy the chrome to other pages. ``navItems``
    reports the ids per navigation entry and ``chromeWidgetIds`` every chrome
    widget id, both stable across pages with the same nav.
    """
    brand = (_clean(brand) or _clean(project.get("name"))).strip() or "原型"
    items = [_clean(item) for item in (nav or ["项目集", "服务器", "JDK", "Maven"]) if _clean(item)]
    if not items:
        raise DocumentError("导航项不能为空")
    current = _clean(active) or items[0]
    if current not in items:
        raise DocumentError(f"active 必须是 nav 里的一项：{current}")
    sidebar, topbar = int(sidebar), int(topbar)
    if sidebar < 120:
        raise DocumentError(f"sidebar 不能小于 120：{sidebar}")
    if topbar < 40:
        raise DocumentError(f"topbar 不能小于 40：{topbar}")

    created = add_page(project, name)
    page = find_page(project, created["page"]["id"])
    width, height = int(page["width"]), int(page["height"])
    warnings: list[str] = []
    # 画布比预期小时压缩侧栏/顶栏，而不是留下一个坏页或抛错。
    max_sidebar = max(120, width - 320)
    max_topbar = max(40, height // 2)
    if sidebar > max_sidebar:
        warnings.append(f"sidebar={sidebar} 超出画布，已压缩为 {max_sidebar}")
        sidebar = max_sidebar
    if topbar > max_topbar:
        warnings.append(f"topbar={topbar} 超出画布，已压缩为 {max_topbar}")
        topbar = max_topbar
    content_width = width - sidebar
    inner = sidebar - 48

    goto_targets, goto_warnings = _nav_goto_targets(project, nav_goto, items)
    icon_names, icon_warnings = _nav_icon_map(nav_icons, items)
    warnings.extend(goto_warnings)
    warnings.extend(icon_warnings)

    chrome_ids: list[str] = []

    def chrome(widget_id: str) -> str:
        chrome_ids.append(widget_id)
        return widget_id

    # 背景与顶栏外壳（不含内容的卡片，不参与重叠检查）。
    chrome(
        _background_card(
            project, page, 0, 0, sidebar, height, background=NAV_BG, name="侧栏背景", widget_id="nav_bg"
        )
    )
    _background_card(
        project, page, sidebar, 0, content_width, height, background=PAGE_BG, name="主内容背景", widget_id="content_bg"
    )
    chrome(
        _background_card(
            project, page, sidebar, 0, content_width, topbar, background=TOPBAR_BG, name="顶栏", widget_id="topbar_bg"
        )
    )
    chrome(
        _add(
            project,
            page,
            "divider",
            sidebar,
            topbar,
            content_width,
            1,
            name="顶栏分隔线",
            widget_id="topbar_divider",
        )
    )

    # 品牌区：按文字实际高度排版，长品牌名不会压到副标题。
    cursor = 24.0
    brand_h = max(28, _fit_height(brand, inner, 18))
    chrome(
        _label(
            project, page, brand, 24, cursor, inner, brand_h, size=18, color="#ffffff", bold=True, widget_id="nav_brand"
        )
    )
    cursor += brand_h + 6
    if _clean(subtitle):
        subtitle_h = max(16, _fit_height(subtitle, inner, 8))
        chrome(
            _label(
                project,
                page,
                subtitle,
                24,
                cursor,
                inner,
                subtitle_h,
                size=8,
                color="#4b5563",
                bold=True,
                widget_id="nav_subtitle",
            )
        )
        cursor += subtitle_h + 10
    chrome(_add(project, page, "divider", 24, cursor, inner, 1, name="品牌分隔线", widget_id="nav_brand_divider"))
    cursor += 1 + 14
    section_h = max(20, _fit_height("工作台", inner, 11))
    chrome(
        _label(
            project,
            page,
            "工作台",
            24,
            cursor,
            inner,
            section_h,
            size=11,
            color="#6b7280",
            bold=True,
            widget_id="nav_section",
        )
    )
    cursor += section_h + 10

    nav_items: list[dict[str, Any]] = []
    for index, item in enumerate(items, start=1):
        is_active = item == current
        text_x = 32
        text_width = sidebar - text_x - 32
        if icon_names.get(item):
            text_x += 24
            text_width = sidebar - text_x - 32
        text_h = max(24, _fit_height(item, text_width, 14))
        card_h = max(44, text_h + 12)
        row_y = round(cursor)
        active_card_id: str | None = None
        if is_active:
            active_card_id = chrome(
                _background_card(
                    project,
                    page,
                    16,
                    row_y,
                    sidebar - 32,
                    card_h,
                    background=NAV_ACTIVE,
                    name="当前导航",
                    widget_id=f"nav_active_{index}",
                    border_radius=7,
                )
            )
        icon_id: str | None = None
        if icon_names.get(item):
            icon_id = chrome(
                _icon(
                    project,
                    page,
                    icon_names[item],
                    32,
                    row_y + round((card_h - NAV_ICON_SIZE) / 2),
                    NAV_ICON_SIZE,
                    color="#ffffff" if is_active else NAV_TEXT,
                    widget_id=f"nav_icon_{index}",
                )
            )
        action = {"type": "goto", "targetId": goto_targets[item]} if item in goto_targets else None
        text_id = chrome(
            _label(
                project,
                page,
                item,
                text_x,
                row_y + round((card_h - text_h) / 2),
                text_width,
                text_h,
                size=14,
                color="#ffffff" if is_active else NAV_TEXT,
                bold=is_active,
                widget_id=f"nav_item_{index}",
                action=action,
            )
        )
        nav_items.append(
            {
                "label": item,
                "textWidgetId": text_id,
                "activeCardId": active_card_id,
                "iconWidgetId": icon_id,
                "y": row_y,
                "action": action["type"] if action else None,
                "actionTarget": action["targetId"] if action else None,
            }
        )
        cursor += max(NAV_ROW_HEIGHT, card_h + 12)

    version_text = _clean(version)
    if version_text:
        version_h = max(16, _fit_height(version_text, inner, 9))
        version_y = height - version_h - 24
        if version_y < cursor + 8:
            version_y = round(cursor + 8)
        if version_y + version_h <= height:
            chrome(
                _label(
                    project,
                    page,
                    version_text,
                    24,
                    version_y,
                    inner,
                    version_h,
                    size=9,
                    color="#4b5563",
                    widget_id="nav_version",
                )
            )
        else:
            warnings.append("侧栏底部放不下 version，已跳过（nav 项太多或画布太矮）")

    # 顶栏右侧：头像圆点 + 用户名；左侧：面包屑。每一步都用实际文字宽度，避免压字。
    right_edge = width - 24
    if _clean(user):
        avatar_size = 28
        avatar_x = width - 24 - avatar_size
        avatar_y = round((topbar - avatar_size) / 2)
        chrome(
            _background_card(
                project,
                page,
                avatar_x,
                avatar_y,
                avatar_size,
                avatar_size,
                background=NAV_ACTIVE,
                name="用户头像",
                widget_id="topbar_avatar",
                border_radius=avatar_size // 2,
            )
        )
        user_width = max(44, _text_width(_clean(user), 13) + 6)
        user_x = avatar_x - 12 - user_width
        user_h = max(22, _fit_height(user, user_width, 13))
        chrome(
            _label(
                project,
                page,
                _clean(user),
                user_x,
                round((topbar - user_h) / 2),
                user_width,
                user_h,
                size=13,
                color=TEXT_COLOR,
                align="right",
                widget_id="topbar_user",
            )
        )
        right_edge = user_x - 16

    if _clean(breadcrumb):
        crumb_x = sidebar + 24
        crumb_width = max(60, right_edge - crumb_x)
        crumb_h = max(22, _fit_height(breadcrumb, crumb_width, 13))
        chrome(
            _label(
                project,
                page,
                _clean(breadcrumb),
                crumb_x,
                round((topbar - crumb_h) / 2),
                crumb_width,
                crumb_h,
                size=13,
                color=TEXT_COLOR,
                widget_id="topbar_breadcrumb",
            )
        )

    result: dict[str, Any] = {
        "page": page["id"],
        "pageName": page["name"],
        "sidebar": {"x": 0, "y": 0, "width": sidebar, "height": height},
        "topbar": {"x": sidebar, "y": 0, "width": content_width, "height": topbar},
        "content": {"x": sidebar, "y": topbar, "width": content_width, "height": height - topbar},
        "activeNav": current,
        "navItems": nav_items,
        "chromeWidgetIds": chrome_ids,
        "chromePrefixes": list(CHROME_PREFIXES),
    }
    if warnings:
        result["warnings"] = warnings
    return result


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
    notes: Sequence[str] | None = None,
    page_id: str | None = None,
) -> dict[str, Any]:
    """Place N metric cards in one row; ``notes`` adds a caption under each value."""
    page = _page(project, page_id)
    count = max(1, min(int(count), 8))
    labels = list(labels or [])[:count] or [f"指标 {index + 1}" for index in range(count)]
    values = list(values or [])[:count] or ["0" for _ in range(count)]
    if len(labels) < count or len(values) < count:
        raise DocumentError(f"labels 与 values 都需要 {count} 项")
    note_list = list(notes or [])[:count]
    card_width = (width - gap * (count - 1)) / count
    ids: list[str] = []
    note_ids: list[str | None] = []
    max_height = int(height)
    for index in range(count):
        left = round(x + index * (card_width + gap))
        right = round(left + card_width)
        box_width = right - left
        inner_width = box_width - 48
        label = str(labels[index])
        value = str(values[index])
        note = _clean(note_list[index]) if index < len(note_list) else ""
        label_h = max(22, _fit_height(label, inner_width, 12))
        value_h = max(36, _fit_height(value, inner_width, 25))
        note_h = max(18, _fit_height(note, inner_width, 12)) if note else 0
        # 单行内容正好 100px（旧几何）；文字换行或加副文本时按需长高，避免压出卡片。
        needed = 18 + label_h + 2 + value_h + ((4 + note_h) if note else 0) + 8
        card_height = max(int(height), needed)
        max_height = max(max_height, card_height)
        ids.append(
            _add(
                project,
                page,
                "card",
                left,
                y,
                box_width,
                card_height,
                props={"title": "", "content": ""},
                style={"background": "#ffffff", "border": f"1px solid {CARD_BORDER}", "borderRadius": 10, "padding": 0},
                name=f"指标卡 {label}",
            )
        )
        value_y = y + 18 + label_h + 2
        _label(project, page, label, left + 24, y + 18, inner_width, label_h, size=12, color=MUTED_TEXT)
        _label(project, page, value, left + 24, value_y, inner_width, value_h, size=25, color=TEXT_COLOR, bold=True)
        note_id: str | None = None
        if note:
            note_id = _label(
                project,
                page,
                note,
                left + 24,
                value_y + value_h + 4,
                inner_width,
                note_h,
                size=12,
                color=MUTED_TEXT,
            )
        note_ids.append(note_id)
    return {
        "page": page["id"],
        "widgets": ids,
        "count": count,
        "cardWidth": round(card_width),
        "cardHeight": max_height,
        "noteWidgetIds": note_ids,
    }


def _prepare_rows(rows: Sequence[Sequence[Any]]) -> list[list[Any]]:
    """单元格可以是字符串，也可以是 `{text,color,background,bold,align,link}` 对象。"""
    prepared: list[list[Any]] = []
    for row in rows:
        cells: list[Any] = []
        for cell in row:
            if isinstance(cell, dict):
                cells.append(dict(cell))
            elif cell is None:
                cells.append("")
            else:
                cells.append(str(cell))
        prepared.append(cells)
    return prepared


def _prepare_row_actions(row_actions: Sequence[Any] | None) -> list[dict[str, Any]]:
    actions: list[dict[str, Any]] = []
    for action in row_actions or []:
        if isinstance(action, dict):
            entry = dict(action)
            text = _clean(entry.get("text")) or _clean(entry.get("label"))
            entry["text"] = text or "操作"
            entry.pop("label", None)
            actions.append(entry)
        elif isinstance(action, str) and action.strip():
            actions.append({"text": action.strip()})
        else:
            raise DocumentError("row_actions 每项必须是 {text, action} 对象或字符串")
    return actions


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
    row_actions: Sequence[dict[str, Any]] | None = None,
    variant: str | None = None,
    page_id: str | None = None,
) -> dict[str, Any]:
    """Filter bar + card + table + pagination, sized to stay uncropped.

    ``variant`` 透传给表格的 props.variant（bordered/plain/zebra），plain/zebra
    只留行分隔线，是不用退回 html 控件写表的前提。
    """
    page = _page(project, page_id)
    if not columns:
        raise DocumentError("columns 不能为空")
    if variant is not None and variant not in TABLE_VARIANTS:
        raise DocumentError(f"--variant 只能是 {'、'.join(TABLE_VARIANTS)}，收到：{variant}")
    if len(rows) > 50:
        raise DocumentError("行数超过 50，请分页后分次添加")
    prepared_rows = _prepare_rows(rows)
    prepared_actions = _prepare_row_actions(row_actions)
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
        _label(project, page, "筛选", x + 24, cursor + 14, 120, 20, size=12, bold=True, color=LABEL_COLOR)
        _add(
            project,
            page,
            "input",
            x + 24,
            cursor + 40,
            min(320, width / 3),
            38,
            props={"value": "", "placeholder": "输入关键词", "icon": "Search"},
            style={"borderRadius": 6, "fontSize": 13},
            name="搜索框",
        )
        cursor += filter_height + 24

    header_height = 34
    body_height = int(row_height) * len(prepared_rows)
    table_height = header_height + body_height + 2
    # 表格 76px 起（标题/副标题只有换行时才把它推下去）；分页在表格下留 12px，
    # 再加 12px 卡片内边距——不能压在表格末行上。rowActions 是表格最后一列里的
    # 行内小按钮，不额外占高度。
    title_text = _clean(title)
    subtitle_text = _clean(subtitle)
    title_h = max(28, _fit_height(title_text, width - 48, 16)) if title_text else 0
    subtitle_h = max(22, _fit_height(subtitle_text, width - 48, 12)) if subtitle_text else 0
    title_y = cursor + 18
    subtitle_y = (title_y + title_h) if title_text else cursor + 18
    table_offset = 76
    if title_text:
        table_offset = max(table_offset, title_y - cursor + title_h + 4)
    if subtitle_text:
        table_offset = max(table_offset, subtitle_y - cursor + subtitle_h + 4)
    card_height = table_offset + table_height + 62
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
    if title_text:
        _label(project, page, title_text, x + 24, title_y, width - 48, title_h, size=16, bold=True, color=TEXT_COLOR)
    if subtitle_text:
        _label(project, page, subtitle_text, x + 24, subtitle_y, width - 48, subtitle_h, size=12, color=MUTED_TEXT)
    table_props: dict[str, Any] = {
        "columns": list(columns),
        "rows": prepared_rows,
        "columnWidths": list(column_widths) if column_widths else None,
        "columnWidthMode": column_width_mode,
        "headerHeight": header_height,
        "rowHeight": int(row_height),
        "autoHeight": True,
    }
    if prepared_actions:
        table_props["rowActions"] = prepared_actions
    if variant:
        table_props["variant"] = variant
    table_id = _add(
        project,
        page,
        "table",
        x + 24,
        cursor + table_offset,
        width - 48,
        table_height,
        props=table_props,
        name="数据表格",
    )
    ids.append(table_id)
    if with_pagination:
        # 窄表格里别把分页甩到卡片外面：右边距 30px，宽度不够就压缩。
        pagination_width = max(120, min(420, width - 54))
        _add(
            project,
            page,
            "pagination",
            x + width - 30 - pagination_width,
            cursor + table_offset + table_height + 12,
            pagination_width,
            38,
            props={"total": len(prepared_rows), "pageSize": 10, "currentPage": 1},
            name="分页",
        )
    return {
        "page": page["id"],
        "widgets": ids,
        "tableHeight": table_height,
        "blockHeight": (cursor - y) + card_height,
        "rowActionCount": len(prepared_actions),
        "variant": variant or "bordered",
    }


def _span(value: Any, columns: int) -> int:
    try:
        span = int(value)
    except (TypeError, ValueError):
        raise DocumentError(f"span 必须是 1-{columns} 的整数：{value}") from None
    if span < 1:
        raise DocumentError(f"span 必须是 1-{columns} 的整数：{value}")
    return min(span, columns)


def _form_rows(items: Sequence[dict[str, Any]], columns: int) -> list[list[tuple[dict[str, Any], int, int]]]:
    """按 span 把字段排进行：一行内 span 之和不超过 columns，超出就换行。"""
    rows: list[list[tuple[dict[str, Any], int, int]]] = []
    current: list[tuple[dict[str, Any], int, int]] = []
    offset = 0
    for item in items:
        span = _span(item.get("span", 1), columns)
        if offset and offset + span > columns:
            rows.append(current)
            current, offset = [], 0
        current.append((item, span, offset))
        offset += span
        if offset >= columns:
            rows.append(current)
            current, offset = [], 0
    if current:
        rows.append(current)
    return rows


def _field_metrics(field: dict[str, Any], width: int) -> dict[str, Any]:
    """字段的尺寸计划：label / 控件 / 提示文案三段，高度按文字实际行数算。"""
    label = _clean(field.get("label")) or "字段"
    label_text = label + (" *" if field.get("required") else "")
    kind = _clean(field.get("kind")) or "input"
    options = field.get("options")
    if options:
        kind = "select"
    state = _clean(field.get("state")) or "default"
    help_text = _clean(field.get("help"))
    error_text = _clean(field.get("error"))
    tip_is_error = bool(error_text) and (state == "error" or not help_text)
    tip = error_text if tip_is_error else help_text
    label_h = max(22, _fit_height(label_text, width, 13))
    control_h = 96 if kind == "textarea" else 38
    tip_h = max(18, _fit_height(tip, width, 11)) if tip else 0
    height = label_h + 2 + control_h + ((2 + tip_h) if tip else 0)
    return {
        "label": label,
        "labelText": label_text,
        "labelHeight": label_h,
        "kind": kind,
        "options": list(options) if options else None,
        "state": state,
        "tip": tip,
        "tipIsError": tip_is_error,
        "tipHeight": tip_h,
        "controlHeight": control_h,
        "height": height,
        "help": help_text,
        "error": error_text,
        "placeholder": _clean(field.get("placeholder")),
        "value": field.get("value"),
    }


def _place_field(
    project: dict[str, Any],
    page: dict[str, Any],
    metrics: dict[str, Any],
    *,
    left: int,
    top: int,
    width: int,
) -> dict[str, Any]:
    label_id = _label(
        project,
        page,
        metrics["labelText"],
        left,
        top,
        width,
        metrics["labelHeight"],
        size=13,
        color=LABEL_COLOR,
        bold=True,
    )
    value = metrics["value"]
    props: dict[str, Any] = {"value": "" if value is None else value}
    placeholder = metrics["placeholder"] or (str(value) if _clean(value) else metrics["label"])
    props["placeholder"] = placeholder
    if metrics["options"]:
        props["options"] = metrics["options"]
    if metrics["state"] != "default":
        props["state"] = metrics["state"]
    if metrics["help"]:
        props["help"] = metrics["help"]
    if metrics["error"]:
        props["error"] = metrics["error"]
    control_top = top + metrics["labelHeight"] + 2
    field_id = _add(
        project,
        page,
        metrics["kind"],
        left,
        control_top,
        width,
        metrics["controlHeight"],
        props=props,
        style={"borderRadius": 6, "fontSize": 14},
        name=metrics["label"],
    )
    tip_id: str | None = None
    if metrics["tip"]:
        tip_id = _label(
            project,
            page,
            metrics["tip"],
            left,
            control_top + metrics["controlHeight"] + 2,
            width,
            metrics["tipHeight"],
            size=11,
            color=ERROR_COLOR if metrics["tipIsError"] else MUTED_TEXT,
        )
    return {"label": label_id, "field": field_id, "tip": tip_id, "height": metrics["height"]}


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
    """Labelled form rows: each field is a label plus an input/select/number.

    ``fields`` entries accept ``span`` (1-4, 跨列), ``state`` / ``help`` /
    ``error`` / ``placeholder`` in addition to label/kind/value/options/required.
    """
    page = _page(project, page_id)
    items = [dict(item) for item in fields if item]
    if not items:
        raise DocumentError("fields 不能为空")
    columns = max(1, min(int(columns), 4))
    inner_width = width - 48
    base_width = (inner_width - gap * (columns - 1)) / columns
    title_text = _clean(title)
    title_h = max(28, _fit_height(title_text, inner_width, 16)) if title_text else 0
    content_top = y + (FORM_TOP_PADDING + title_h + 8) if title_text else y + 24

    plan: list[tuple[dict[str, Any], dict[str, Any], int, int, int]] = []
    layout = _form_rows(items, columns)
    cursor = content_top
    for row in layout:
        row_heights: list[int] = []
        for item, span, offset in row:
            field_width = round(base_width * span + gap * (span - 1))
            left = round(x + 24 + offset * (base_width + gap))
            metrics = _field_metrics(item, field_width)
            plan.append((item, metrics, left, round(cursor), field_width))
            row_heights.append(metrics["height"])
        cursor += max(row_heights) + FIELD_GAP
    block_height = round(cursor - FIELD_GAP + 16 - y)

    card_id = _add(
        project,
        page,
        "card",
        x,
        y,
        width,
        block_height,
        props={"title": "", "content": ""},
        style={"background": "#ffffff", "border": f"1px solid {CARD_BORDER}", "borderRadius": 10, "padding": 0},
        name=f"表单卡 {title_text or '表单'}",
    )
    if title_text:
        _label(
            project,
            page,
            title_text,
            x + 24,
            y + FORM_TOP_PADDING,
            inner_width,
            title_h,
            size=16,
            bold=True,
            color=TEXT_COLOR,
        )
    ids: list[str] = []
    tip_ids: list[str | None] = []
    for _item, metrics, left, top, field_width in plan:
        placed = _place_field(project, page, metrics, left=left, top=top, width=field_width)
        ids.append(placed["field"])
        tip_ids.append(placed["tip"])
    return {
        "page": page["id"],
        "widgets": ids,
        "blockHeight": block_height,
        "columns": columns,
        "rows": len(layout),
        "cardId": card_id,
        "tipWidgetIds": tip_ids,
    }


def add_field(
    project: dict[str, Any],
    *,
    x: float = 0,
    y: float = 0,
    width: float = 560,
    label: str,
    kind: str = "input",
    value: Any = "",
    options: Sequence[str] | None = None,
    required: bool = False,
    span: int = 1,
    state: str = "default",
    help: str | None = None,
    error: str | None = None,
    placeholder: str | None = None,
    page_id: str | None = None,
) -> dict[str, Any]:
    """One label + control + hint line, for a single field outside a form card."""
    page = _page(project, page_id)
    box_width = max(40, round(width))
    metrics = _field_metrics(
        {
            "label": label,
            "kind": kind,
            "value": value,
            "options": options,
            "required": required,
            "state": state,
            "help": help,
            "error": error,
            "placeholder": placeholder,
        },
        box_width,
    )
    placed = _place_field(project, page, metrics, left=round(x), top=round(y), width=box_width)
    return {
        "page": page["id"],
        "labelWidgetId": placed["label"],
        "fieldWidgetId": placed["field"],
        "tipWidgetId": placed["tip"],
        "height": placed["height"],
        "span": _span(span, 4),
        "state": metrics["state"],
    }


def add_state_block(
    project: dict[str, Any],
    *,
    kind: str = "empty",
    x: float = 0,
    y: float = 0,
    width: float = 560,
    height: float = 320,
    title: str | None = None,
    description: str | None = None,
    action_text: str | None = None,
    page_id: str | None = None,
) -> dict[str, Any]:
    """Centred placeholder for an empty / loading / failed page region."""
    preset = STATE_PRESETS.get(_clean(kind).lower())
    if preset is None:
        raise DocumentError(f"kind 只能是 {'、'.join(STATE_KINDS)}，收到：{kind}")
    page = _page(project, page_id)
    page_height = int(page["height"])
    title_text = _clean(title) or str(preset["title"])
    description_text = _clean(description) or str(preset["description"])
    action = str(preset["actionText"] or "") if action_text is None else _clean(action_text)
    color = str(preset["color"])

    inner_width = max(80, round(width) - 48)
    icon_size = 48
    title_size, description_size = 16, 13
    title_h = max(28, _fit_height(title_text, inner_width, title_size))
    description_h = max(22, _fit_height(description_text, inner_width, description_size))
    button_h = 38 if action else 0
    stack = icon_size + 14 + title_h + 8 + description_h + ((18 + button_h) if action else 0)

    block_height = max(int(height), stack + 32)
    block_height = min(block_height, max(1, page_height - round(y)))
    top = max(round(y), round(y + (block_height - stack) / 2))

    card_id = _add(
        project,
        page,
        "card",
        x,
        y,
        width,
        block_height,
        props={"title": "", "content": ""},
        style={"background": "#ffffff", "border": f"1px solid {CARD_BORDER}", "borderRadius": 10, "padding": 0},
        name=f"{_clean(kind).lower()} 状态块",
    )
    ids = [card_id]
    icon_id = _icon(
        project,
        page,
        str(preset["icon"]),
        round(x + (width - icon_size) / 2),
        top,
        icon_size,
        color=color,
    )
    ids.append(icon_id)
    ids.append(
        _label(
            project,
            page,
            title_text,
            x + 24,
            top + icon_size + 14,
            inner_width,
            title_h,
            size=title_size,
            color=TEXT_COLOR,
            bold=True,
            align="center",
        )
    )
    ids.append(
        _label(
            project,
            page,
            description_text,
            x + 24,
            top + icon_size + 14 + title_h + 8,
            inner_width,
            description_h,
            size=description_size,
            color=MUTED_TEXT,
            align="center",
        )
    )
    button_id: str | None = None
    if action:
        button_width = max(96, min(inner_width, _text_width(action, 13) + 40))
        button_id = _add(
            project,
            page,
            "button",
            round(x + (width - button_width) / 2),
            top + icon_size + 14 + title_h + 8 + description_h + 18,
            button_width,
            button_h,
            props={"text": action},
            style={
                "background": ERROR_COLOR if _clean(kind).lower() == "error" else NAV_ACTIVE,
                "color": "#ffffff",
                "borderRadius": 6,
                "fontSize": 13,
                "textAlign": "center",
            },
            name=action,
        )
        ids.append(button_id)
    return {
        "page": page["id"],
        "widgets": ids,
        "blockHeight": block_height,
        "kind": _clean(kind).lower(),
        "iconWidgetId": icon_id,
        "buttonWidgetId": button_id,
    }


def add_modal(
    project: dict[str, Any],
    *,
    title: str = "确认操作",
    text: str = "这个操作会立即生效，确定继续吗？",
    confirm_text: str = "确定",
    cancel_text: str = "取消",
    width: float = 480,
    height: float | None = None,
    page_id: str | None = None,
) -> dict[str, Any]:
    """A ready-to-open modal: dim overlay + panel + title/body/buttons, all hidden.

    Widgets are siblings on the canvas, so hiding the panel card does not hide the
    text and buttons drawn on top of it. The returned ``triggerAction``
    (``toggle:id1,id2,…``) shows/hides the whole set at once; every button inside
    the modal uses the same action to close it.
    """
    page = _page(project, page_id)
    page_width, page_height = int(page["width"]), int(page["height"])
    title_text = _clean(title) or "确认操作"
    body_text = _clean(text)
    panel_width = max(280, round(width))
    body_h = _fit_height(body_text, panel_width - 56, 13, minimum=22) if body_text else 0
    panel_height = round(height) if height else max(196, 28 + 30 + 12 + body_h + 28 + 38 + 28)
    panel_height = min(panel_height, page_height - 40)
    panel_x = round((page_width - panel_width) / 2)
    panel_y = round((page_height - panel_height) / 2)

    overlay_id = _add(
        project,
        page,
        "card",
        0,
        0,
        page_width,
        page_height,
        props={"title": "", "content": ""},
        style={
            "background": "rgba(15,23,42,.45)",
            "border": "0",
            "borderRadius": 0,
            "padding": 0,
            "boxShadow": "none",
        },
        name=f"{title_text} 遮罩",
        hidden=True,
    )
    panel_id = _add(
        project,
        page,
        "card",
        panel_x,
        panel_y,
        panel_width,
        panel_height,
        props={"title": "", "content": ""},
        style={
            "background": "#ffffff",
            "border": "1px solid #e5e7eb",
            "borderRadius": 16,
            "padding": 0,
            "boxShadow": "0 24px 64px rgba(15,23,42,.28)",
        },
        name=f"{title_text} 面板",
        hidden=True,
    )
    ids = [overlay_id, panel_id]
    ids.append(
        _label(
            project,
            page,
            title_text,
            panel_x + 28,
            panel_y + 26,
            panel_width - 56,
            _text_height(16),
            size=16,
            color=TEXT_COLOR,
            bold=True,
            hidden=True,
        )
    )
    if body_text:
        ids.append(
            _label(
                project,
                page,
                body_text,
                panel_x + 28,
                panel_y + 64,
                panel_width - 56,
                max(22, body_h),
                size=13,
                color=MUTED_TEXT,
                hidden=True,
            )
        )
    button_y = panel_y + panel_height - 28 - 38
    confirm_width = max(76, _text_width(confirm_text, 13) + 32)
    cancel_width = max(68, _text_width(cancel_text, 13) + 30)
    confirm_id = _add(
        project,
        page,
        "button",
        panel_x + panel_width - 28 - confirm_width,
        button_y,
        confirm_width,
        38,
        props={"text": confirm_text},
        style={
            "background": "#2563eb",
            "border": "1px solid #2563eb",
            "color": "#ffffff",
            "borderRadius": 8,
        },
        name=f"{title_text} 确定",
        hidden=True,
    )
    ids.append(confirm_id)
    cancel_id = _add(
        project,
        page,
        "button",
        panel_x + panel_width - 28 - confirm_width - 10 - cancel_width,
        button_y,
        cancel_width,
        38,
        props={"text": cancel_text},
        style={
            "background": "#ffffff",
            "border": "1px solid #d1d5db",
            "color": "#374151",
            "borderRadius": 8,
        },
        name=f"{title_text} 取消",
        hidden=True,
    )
    ids.append(cancel_id)

    full_toggle = "toggle:" + ",".join(ids)
    for widget_id in (confirm_id, cancel_id):
        set_widget(project, widget_id, action=parse_action(full_toggle), page_id=page["id"])
    return {
        "page": page["id"],
        "overlayId": overlay_id,
        "panelId": panel_id,
        "widgetIds": ids,
        "triggerAction": full_toggle,
        "closeAction": full_toggle,
        "note": f"触发弹层：--action {full_toggle}",
    }
