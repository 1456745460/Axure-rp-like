"""Tests for the v1.4 scaffold contract.

Covers the review feedback from ``.thinkrail/context/fast-build/cli-anything-review.md``
§4: navigable/stable chrome ids, nav icons, breadcrumb/user/version, stats notes,
table row actions + object cells, form column spans and field states, page-level
state blocks and single fields.

Every scaffold must also survive ``validate_design(overlap=True)`` without a
single issue — a scaffold that reports ``text_overflow`` or ``overlapping`` is
not usable as a starting point.
"""

from __future__ import annotations

import pytest

from cli_anything.prototype_design.core.project import DocumentError, add_page, create_project
from cli_anything.prototype_design.core.scaffold import (
    add_field,
    add_form_block,
    add_state_block,
    add_stats,
    add_table_block,
    scaffold_admin,
)
from cli_anything.prototype_design.core.validate import estimated_text_height, validate_design

NAV = ["项目集", "服务器", "JDK", "Maven"]


def _page(project: dict, page_id: str) -> dict:
    return next(page for page in project["pages"] if page["id"] == page_id)


def _widgets(project: dict, page_id: str) -> list[dict]:
    return _page(project, page_id)["widgets"]


def _by_id(project: dict, page_id: str, widget_id: str) -> dict:
    return next(widget for widget in _widgets(project, page_id) if widget["id"] == widget_id)


def _by_text(project: dict, page_id: str, text: str) -> dict:
    return next(
        widget
        for widget in _widgets(project, page_id)
        if widget["type"] == "text" and (widget.get("props") or {}).get("text") == text
    )


def _box(widget: dict) -> tuple[int, int, int, int]:
    return (widget["x"], widget["y"], widget["width"], widget["height"])


def _intersects(first: dict, second: dict) -> bool:
    ax, ay, aw, ah = _box(first)
    bx, by, bw, bh = _box(second)
    return ax < bx + bw and ax + aw > bx and ay < by + bh and ay + ah > by


def _assert_no_clipped_text(project: dict) -> None:
    """每个文本控件都必须容得下自己的文字（validate 用同一公式判定裁切）。"""
    for page in project["pages"]:
        for widget in page["widgets"]:
            if widget["type"] != "text":
                continue
            text = str((widget.get("props") or {}).get("text") or "")
            if not text.strip():
                continue
            size = float((widget.get("style") or {}).get("fontSize") or 14)
            needed = estimated_text_height(text, widget["width"], size)
            assert widget["height"] >= needed, (page["name"], text, widget["height"], needed)


def _assert_clean(project: dict) -> None:
    report = validate_design(project, overlap=True)
    assert report["issueCount"] == 0, report["issues"]
    assert report["ok"] is True


# --------------------------------------------------------------------------- #
# scaffold_admin: navItems / chrome ids / nav_goto / icons / breadcrumb
# --------------------------------------------------------------------------- #


def test_admin_returns_nav_items_and_chrome_ids():
    project = create_project("scaffold")
    result = scaffold_admin(project, name="项目集", nav=NAV, active="服务器", version="v1.4.0")

    # 原有字段保留
    for key in ("page", "pageName", "sidebar", "topbar", "content", "activeNav"):
        assert key in result
    assert result["activeNav"] == "服务器"
    assert len(result["navItems"]) == len(NAV)

    page_id = result["page"]
    for index, item in enumerate(result["navItems"], start=1):
        assert set(item) >= {"label", "textWidgetId", "activeCardId", "iconWidgetId", "y"}
        assert item["label"] == NAV[index - 1]
        assert item["textWidgetId"] == f"nav_item_{index}"
        widget = _by_id(project, page_id, item["textWidgetId"])
        assert widget["type"] == "text"
        assert widget["props"]["text"] == item["label"]
        assert widget["id"].startswith("nav_")
        assert item["iconWidgetId"] is None  # 没给 nav_icons 就不生成图标
        assert item["activeCardId"] == (f"nav_active_{index}" if item["label"] == "服务器" else None)

    ys = [item["y"] for item in result["navItems"]]
    assert ys == sorted(ys) and len(set(ys)) == len(ys)

    # 稳定 id：所有 chrome 控件都在 nav_/topbar_ 前缀下，且都真的存在
    chrome = result["chromeWidgetIds"]
    assert chrome
    assert all(widget_id.startswith(("nav_", "topbar_")) for widget_id in chrome)
    page_ids = {widget["id"] for widget in _widgets(project, page_id)}
    assert set(chrome) <= page_ids
    assert "nav_bg" in chrome and "topbar_bg" in chrome and "nav_version" in chrome
    assert "content_bg" not in chrome  # 内容区背景不该被 sync-chrome 复制
    _assert_clean(project)


def test_admin_nav_goto_adds_goto_action():
    project = create_project("scaffold")
    first = scaffold_admin(project, name="项目集", nav=NAV, active="项目集")
    detail_id = add_page(project, "构建详情")["page"]["id"]
    second = scaffold_admin(
        project,
        name="服务器",
        nav=NAV,
        active="服务器",
        nav_goto={"项目集": first["page"], "JDK": "构建详情"},  # 页面 id 或页面名称都行
    )
    page_id = second["page"]
    by_label = {item["label"]: item for item in second["navItems"]}

    assert _by_id(project, page_id, by_label["项目集"]["textWidgetId"])["action"] == {
        "type": "goto",
        "targetId": first["page"],
    }
    assert by_label["项目集"]["actionTarget"] == first["page"]
    # active 也可以带 goto（契约：active 之外也可用）
    assert by_label["JDK"]["actionTarget"] == detail_id
    assert _by_id(project, page_id, by_label["JDK"]["textWidgetId"])["action"]["type"] == "goto"
    # 没给 goto 的项保持无 action
    assert "action" not in _by_id(project, page_id, by_label["Maven"]["textWidgetId"])

    # 页面还不存在时不能写出悬挂 action，只在 warnings 里提示
    third = scaffold_admin(project, name="JDK", nav=NAV, active="JDK", nav_goto={"Maven": "page_missing"})
    assert third["warnings"] and "page_missing" in third["warnings"][0]
    maven = next(item for item in third["navItems"] if item["label"] == "Maven")
    assert _by_id(project, third["page"], maven["textWidgetId"]).get("action") is None
    _assert_clean(project)


def test_admin_nav_icons_string_and_dict():
    project = create_project("scaffold")
    uniform = scaffold_admin(project, name="项目集", nav=NAV, active="项目集", nav_icons="Menu")
    for index, item in enumerate(uniform["navItems"], start=1):
        assert item["iconWidgetId"] == f"nav_icon_{index}"
        icon = _by_id(project, uniform["page"], item["iconWidgetId"])
        assert icon["type"] == "icon"
        assert icon["props"]["icon"] == "Menu"
        text = _by_id(project, uniform["page"], item["textWidgetId"])
        assert text["x"] - icon["x"] == 24  # 文字右移 24px 给图标让位
        assert not _intersects(icon, text)

    mapped = scaffold_admin(
        project,
        name="服务器",
        nav=NAV,
        active="服务器",
        nav_icons={"项目集": "FolderOpened", "服务器": "Monitor"},
    )
    by_label = {item["label"]: item for item in mapped["navItems"]}
    assert by_label["项目集"]["iconWidgetId"]
    assert _by_id(project, mapped["page"], by_label["项目集"]["iconWidgetId"])["props"]["icon"] == "FolderOpened"
    assert by_label["JDK"]["iconWidgetId"] is None
    assert by_label["Maven"]["iconWidgetId"] is None
    # 没图标的项文字仍从 32 开始，有图标的项从 56 开始
    assert _by_id(project, mapped["page"], by_label["JDK"]["textWidgetId"])["x"] == 32
    assert _by_id(project, mapped["page"], by_label["项目集"]["textWidgetId"])["x"] == 56
    _assert_clean(project)


def test_admin_breadcrumb_user_and_version():
    project = create_project("scaffold")
    result = scaffold_admin(
        project,
        name="服务器",
        nav=NAV,
        active="服务器",
        breadcrumb="项目集 / 服务器",
        user="王冰冰",
        version="v1.4.0",
    )
    page_id = result["page"]
    topbar = result["topbar"]
    content = result["content"]

    crumb = _by_text(project, page_id, "项目集 / 服务器")
    assert crumb["id"] == "topbar_breadcrumb"
    assert crumb["x"] >= topbar["x"]
    assert crumb["y"] >= 0 and crumb["y"] + crumb["height"] <= topbar["height"]

    user = _by_text(project, page_id, "王冰冰")
    assert user["id"] == "topbar_user"
    assert user["style"]["textAlign"] == "right"
    assert user["y"] + user["height"] <= topbar["height"]
    avatar = _by_id(project, page_id, "topbar_avatar")
    assert avatar["width"] == avatar["height"] == 28
    assert user["x"] + user["width"] <= avatar["x"]
    assert not _intersects(crumb, user)

    version = _by_text(project, page_id, "v1.4.0")
    assert version["id"] == "nav_version"
    assert version["x"] + version["width"] <= topbar["x"]  # 侧栏里
    assert version["y"] + version["height"] <= _page(project, page_id)["height"]
    last_nav = result["navItems"][-1]
    assert version["y"] >= last_nav["y"] + 44
    assert set(result["chromeWidgetIds"]) >= {
        "topbar_breadcrumb",
        "topbar_user",
        "topbar_avatar",
        "nav_version",
    }
    assert content["y"] == topbar["height"]
    _assert_no_clipped_text(project)
    _assert_clean(project)


def test_admin_accepts_custom_nav_and_rejects_unknown_active():
    project = create_project("scaffold")
    result = scaffold_admin(project, name="项目集", nav=["A", "B"], active="B")
    assert [item["label"] for item in result["navItems"]] == ["A", "B"]
    with pytest.raises(DocumentError):
        scaffold_admin(project, name="坏页", nav=["A"], active="Z")
    # 空 nav 视为没给，回落到默认导航
    fallback = scaffold_admin(project, name="默认导航", nav=[], active="项目集")
    assert [item["label"] for item in fallback["navItems"]] == NAV


# --------------------------------------------------------------------------- #
# stats
# --------------------------------------------------------------------------- #


def test_stats_notes_add_caption_under_value():
    project = create_project("stats")
    page_id = project["pages"][0]["id"]
    result = add_stats(
        project,
        x=40,
        y=40,
        width=900,
        count=2,
        labels=["全部项目", "运行中"],
        values=["128", "96"],
        notes=["较上周 +12", "占比 75%"],
        page_id=page_id,
    )
    assert result["count"] == 2 and len(result["widgets"]) == 2
    card_height = result["cardHeight"]
    assert card_height > 100  # 100px 的旧默认高度放不下副文本

    for index, card_id in enumerate(result["widgets"]):
        card = _by_id(project, page_id, card_id)
        assert card["height"] == card_height
        note = _by_id(project, page_id, result["noteWidgetIds"][index])
        assert note["props"]["text"] == ["较上周 +12", "占比 75%"][index]
        assert note["style"]["fontSize"] == 12
        assert card["x"] <= note["x"] and note["x"] + note["width"] <= card["x"] + card["width"]
        assert note["y"] >= card["y"] + 46  # 数值下方
        assert note["y"] + note["height"] <= card["y"] + card["height"]
    _assert_no_clipped_text(project)
    _assert_clean(project)


def test_stats_without_notes_keeps_legacy_geometry():
    project = create_project("stats")
    page_id = project["pages"][0]["id"]
    result = add_stats(project, x=40, y=40, width=900, count=2, labels=["A", "B"], values=["1", "2"], page_id=page_id)
    card = _by_id(project, page_id, result["widgets"][0])
    assert card["height"] == 100
    assert result["cardHeight"] == 100
    assert result["noteWidgetIds"] == [None, None]
    with pytest.raises(DocumentError):
        add_stats(project, x=40, y=200, count=3, labels=["只有一项"], values=["1"], page_id=page_id)


# --------------------------------------------------------------------------- #
# table: rowActions + object cells
# --------------------------------------------------------------------------- #


def test_table_row_actions_and_object_cells():
    project = create_project("table")
    first = scaffold_admin(project, name="项目集", nav=NAV, active="项目集")
    detail_page = scaffold_admin(project, name="详情", nav=NAV, active="项目集")["page"]
    page_id = first["page"]
    rows = [
        ["fast-web", {"text": "运行中", "color": "#67c23a", "bold": True}, "2 分钟前"],
        [
            "api",
            {"text": "构建失败", "color": "#f56c6c", "background": "#fef0f0", "align": "center"},
            {"text": "详情", "link": f"#page-{detail_page}"},
        ],
    ]
    result = add_table_block(
        project,
        x=256,
        y=112,
        width=1136,
        columns=["名称", "状态", "操作"],
        rows=rows,
        column_widths=[420, 300, 268],
        row_actions=[
            {"text": "编辑", "action": f"goto:{detail_page}"},
            {"text": "构建", "action": "url:https://ci.example.com"},
            {"text": "删除"},
        ],
        page_id=page_id,
    )
    table = _by_id(project, page_id, result["widgets"][-1])
    props = table["props"]
    assert props["columns"] == ["名称", "状态", "操作"]
    # 字符串单元格保持字符串，对象单元格原样透传
    assert props["rows"][0][0] == "fast-web"
    assert props["rows"][0][1] == {"text": "运行中", "color": "#67c23a", "bold": True}
    assert props["rows"][1][1]["background"] == "#fef0f0"
    assert props["rows"][1][2] == {"text": "详情", "link": f"#page-{detail_page}"}
    assert props["columnWidths"] == [420, 300, 268]
    assert props["columnWidthMode"] == "px"
    assert props["rowActions"] == [
        {"text": "编辑", "action": f"goto:{detail_page}"},
        {"text": "构建", "action": "url:https://ci.example.com"},
        {"text": "删除"},
    ]
    assert result["rowActionCount"] == 3
    # 卡片高度仍按表格高度 + 分页留位（rowActions 是表格最后一列里的行内按钮，不额外占高）
    assert result["tableHeight"] == props["headerHeight"] + props["rowHeight"] * len(rows) + 2
    card = _by_id(project, page_id, result["widgets"][0])
    assert card["height"] == result["tableHeight"] + 138
    assert table["y"] + table["height"] <= card["y"] + card["height"]
    _assert_clean(project)


def test_table_row_actions_accept_strings_and_label_alias():
    project = create_project("table")
    page_id = project["pages"][0]["id"]
    result = add_table_block(
        project,
        x=10,
        y=10,
        width=800,
        columns=["名称"],
        rows=[["fast-web"]],
        row_actions=["编辑", {"label": "构建", "action": "goto:page_x"}],
        with_filters=False,
        with_pagination=False,
        page_id=page_id,
    )
    table = _by_id(project, page_id, result["widgets"][-1])
    assert table["props"]["rowActions"] == [{"text": "编辑"}, {"text": "构建", "action": "goto:page_x"}]
    assert "rowActions" not in add_table_block(
        project, x=10, y=400, width=800, columns=["名称"], rows=[["a"]], page_id=page_id
    )
    with pytest.raises(DocumentError):
        add_table_block(project, x=10, y=700, width=800, columns=["名称"], rows=[["a"]], row_actions=[42], page_id=page_id)


# --------------------------------------------------------------------------- #
# form: span / state / help / error / placeholder
# --------------------------------------------------------------------------- #


def test_form_span_layout_has_no_overlap():
    project = create_project("form")
    page_id = project["pages"][0]["id"]
    fields = [
        {"label": "项目名称", "kind": "input", "span": 2, "value": "fast-web"},
        {"label": "运行环境", "kind": "select", "options": ["生产", "预发"]},
        {"label": "启动命令", "kind": "textarea", "span": 3, "help": "支持多行，逐行执行"},
        {"label": "负责人", "kind": "input", "span": 2, "required": True},
        {"label": "端口", "kind": "number", "value": 8080},
    ]
    result = add_form_block(project, x=40, y=40, width=1000, title="新建项目", columns=3, fields=fields, page_id=page_id)
    assert result["columns"] == 3 and result["rows"] == 3 and len(result["widgets"]) == len(fields)

    inner_left = 40 + 24
    inner_right = 40 + 1000 - 24
    by_label = {(_by_id(project, page_id, widget_id)["name"]): widget_id for widget_id in result["widgets"]}
    controls = [_by_id(project, page_id, by_label[label]) for label in ["项目名称", "运行环境", "启动命令", "负责人", "端口"]]

    # 同一行内不重叠、留出 gap，且都不越过卡片内边距
    for first, second in zip(controls, controls[1:]):
        if first["y"] == second["y"]:
            assert first["x"] + first["width"] <= second["x"]
            assert second["x"] - (first["x"] + first["width"]) >= 23
    for widget in controls:
        assert inner_left <= widget["x"]
        assert widget["x"] + widget["width"] <= inner_right
    # span=2 的字段占两列（宽于单列字段），span=3 的 textarea 独占一行
    single = _by_id(project, page_id, by_label["端口"])
    double = _by_id(project, page_id, by_label["项目名称"])
    full = _by_id(project, page_id, by_label["启动命令"])
    assert double["width"] > single["width"]
    assert full["width"] >= inner_right - inner_left
    assert full["height"] == 96
    assert full["y"] > double["y"] and single["y"] > full["y"]  # 换行正确

    for first, second in zip(controls, controls[1:]):
        assert not _intersects(first, second)

    card = _by_id(project, page_id, result["cardId"])
    assert all(card["y"] <= widget["y"] and widget["y"] + widget["height"] <= card["y"] + card["height"] for widget in controls)
    _assert_no_clipped_text(project)
    _assert_clean(project)


def test_form_field_state_help_error_and_placeholder():
    project = create_project("form")
    page_id = project["pages"][0]["id"]
    fields = [
        {"label": "负责人", "kind": "input", "required": True, "state": "error", "error": "负责人不能为空"},
        {"label": "邮箱", "kind": "input", "help": "用于接收构建通知", "placeholder": "name@example.com"},
        {"label": "备注", "kind": "input", "state": "disabled"},
    ]
    result = add_form_block(project, x=40, y=40, width=1000, columns=3, fields=fields, page_id=page_id)
    controls = [_by_id(project, page_id, widget_id) for widget_id in result["widgets"]]

    error_control = controls[0]
    assert error_control["props"]["state"] == "error"
    assert error_control["props"]["error"] == "负责人不能为空"
    help_control = controls[1]
    assert help_control["props"]["help"] == "用于接收构建通知"
    assert help_control["props"]["placeholder"] == "name@example.com"
    assert "state" not in help_control["props"]  # default 态不写冗余 props
    assert controls[2]["props"]["state"] == "disabled"

    # 必填星号在 label 里
    assert _by_text(project, page_id, "负责人 *")
    # 提示文案在控件下方且不与下一个控件重叠
    tip = _by_text(project, page_id, "负责人不能为空")
    assert tip["y"] >= error_control["y"] + error_control["height"]
    assert tip["props"]["text"] in {"负责人不能为空"}
    assert any(widget_id for widget_id in result["tipWidgetIds"])
    _assert_no_clipped_text(project)
    _assert_clean(project)


def test_form_span_wraps_instead_of_overlapping():
    project = create_project("form")
    page_id = project["pages"][0]["id"]
    result = add_form_block(
        project,
        x=40,
        y=40,
        width=600,
        columns=2,
        fields=[{"label": "宽字段", "span": 2}, {"label": "左"}, {"label": "右"}],
        page_id=page_id,
    )
    controls = [_by_id(project, page_id, widget_id) for widget_id in result["widgets"]]
    assert controls[0]["y"] < controls[1]["y"]  # span 撑满后换行
    assert controls[1]["y"] == controls[2]["y"]
    assert controls[1]["x"] + controls[1]["width"] <= controls[2]["x"]
    with pytest.raises(DocumentError):
        add_form_block(project, x=40, y=400, width=600, columns=2, fields=[{"label": "X", "span": 0}], page_id=page_id)


# --------------------------------------------------------------------------- #
# state block + single field
# --------------------------------------------------------------------------- #


def test_state_block_empty_is_centered_and_has_button():
    project = create_project("state")
    page_id = project["pages"][0]["id"]
    result = add_state_block(project, kind="empty", x=200, y=120, width=760, height=320, page_id=page_id)
    assert result["kind"] == "empty"
    assert result["blockHeight"] >= 320
    card, icon, title, description, button = [_by_id(project, page_id, widget_id) for widget_id in result["widgets"]]

    assert card["type"] == "card"
    assert icon["type"] == "icon"
    assert icon["id"] == result["iconWidgetId"]
    assert icon["props"]["icon"] == "FolderOpened"
    assert title["props"]["text"] == "暂无数据"
    assert title["style"]["textAlign"] == "center"
    assert description["type"] == "text" and description["style"]["textAlign"] == "center"
    assert button["type"] == "button" and button["props"]["text"] == "新建"
    assert button["id"] == result["buttonWidgetId"]

    center = card["x"] + card["width"] / 2
    assert abs(icon["x"] + icon["width"] / 2 - center) <= 1
    assert abs(button["x"] + button["width"] / 2 - center) <= 1
    for widget in (icon, title, description, button):
        assert card["x"] <= widget["x"] and widget["x"] + widget["width"] <= card["x"] + card["width"]
        assert card["y"] <= widget["y"] and widget["y"] + widget["height"] <= card["y"] + card["height"]
    assert title["y"] >= icon["y"] + icon["height"]
    assert description["y"] >= title["y"] + title["height"]
    assert button["y"] >= description["y"] + description["height"]
    _assert_no_clipped_text(project)
    _assert_clean(project)


def test_state_block_error_and_loading_variants():
    project = create_project("state")
    page_id = project["pages"][0]["id"]
    failed = add_state_block(
        project,
        kind="error",
        x=40,
        y=40,
        width=520,
        height=300,
        title="构建失败",
        description="日志显示依赖下载超时，请重试。",
        action_text="重试",
        page_id=page_id,
    )
    button = _by_id(project, page_id, failed["buttonWidgetId"])
    assert button["props"]["text"] == "重试"
    assert button["style"]["background"] == "#f56c6c"  # error 用 danger 色
    assert _by_text(project, page_id, "构建失败")
    assert _by_text(project, page_id, "日志显示依赖下载超时，请重试。")

    loading = add_state_block(project, kind="loading", x=600, y=40, width=520, height=300, page_id=page_id)
    assert loading["buttonWidgetId"] is None  # loading 默认没有主按钮
    assert _by_text(project, page_id, "加载中")

    # action_text="" 可以显式去掉按钮
    assert add_state_block(project, kind="empty", x=600, y=400, width=520, height=200, action_text="", page_id=page_id)[
        "buttonWidgetId"
    ] is None

    with pytest.raises(DocumentError):
        add_state_block(project, kind="nope", x=40, y=700, width=400, height=200, page_id=page_id)
    _assert_clean(project)


def test_add_field_returns_ids_and_writes_state_props():
    project = create_project("field")
    page_id = project["pages"][0]["id"]
    result = add_field(
        project,
        x=40,
        y=40,
        width=360,
        label="负责人",
        kind="input",
        value="",
        required=True,
        state="error",
        help="用于接收构建通知",
        error="负责人不能为空",
        placeholder="填写姓名",
        page_id=page_id,
    )
    assert set(result) >= {"page", "labelWidgetId", "fieldWidgetId"}
    label = _by_id(project, page_id, result["labelWidgetId"])
    control = _by_id(project, page_id, result["fieldWidgetId"])
    assert label["props"]["text"] == "负责人 *"
    assert control["type"] == "input"
    assert control["props"]["state"] == "error"
    assert control["props"]["help"] == "用于接收构建通知"
    assert control["props"]["error"] == "负责人不能为空"
    assert control["props"]["placeholder"] == "填写姓名"
    assert label["y"] + label["height"] <= control["y"]

    tip = _by_id(project, page_id, result["tipWidgetId"])
    assert tip["props"]["text"] == "负责人不能为空"  # error 优先于 help
    assert tip["style"]["color"] == "#f56c6c"
    assert tip["y"] >= control["y"] + control["height"]
    assert result["height"] >= control["y"] + control["height"] - 40

    # 只给 help 时提示走灰色
    plain = add_field(project, x=40, y=result["height"] + 80, width=360, label="邮箱", help="用于接收通知", page_id=page_id)
    plain_tip = _by_id(project, page_id, plain["tipWidgetId"])
    assert plain_tip["style"]["color"] == "#6b7280"
    assert plain["span"] == 1
    _assert_no_clipped_text(project)
    _assert_clean(project)


def test_add_field_span_is_reported_and_clamped():
    project = create_project("field")
    page_id = project["pages"][0]["id"]
    result = add_field(project, x=40, y=40, width=360, label="地址", span=9, page_id=page_id)
    assert result["span"] == 4
    with pytest.raises(DocumentError):
        add_field(project, x=40, y=200, width=360, label="X", span="wide", page_id=page_id)


# --------------------------------------------------------------------------- #
# 多页骨架整体校验
# --------------------------------------------------------------------------- #


def test_multi_page_admin_skeleton_validates_with_zero_issues():
    project = create_project("后台原型")
    first = scaffold_admin(
        project, name="项目集", nav=NAV, active="项目集", brand="项目管理台", subtitle="BUILD · DEPLOY · MANAGE"
    )
    first_id = first["page"]
    second = scaffold_admin(
        project,
        name="服务器",
        nav=NAV,
        active="服务器",
        brand="项目管理台",
        nav_goto={"项目集": first_id},
        nav_icons="Menu",
        breadcrumb="项目集 / 服务器",
        user="王冰冰",
        version="v1.4.0",
    )
    second_id = second["page"]
    third = scaffold_admin(
        project,
        name="JDK",
        nav=NAV,
        active="JDK",
        brand="项目管理台",
        nav_goto={"项目集": first_id, "服务器": second_id},
        nav_icons={"项目集": "FolderOpened", "服务器": "Monitor", "JDK": "Box"},
        breadcrumb="项目集 / JDK",
        user="王冰冰",
        version="v1.4.0",
    )
    third_id = third["page"]

    stats = add_stats(
        project,
        x=256,
        y=112,
        width=1136,
        count=3,
        labels=["全部项目", "运行中", "构建失败"],
        values=["128", "96", "4"],
        notes=["较上周 +12", "占比 75%", "需处理"],
        page_id=first_id,
    )
    table = add_table_block(
        project,
        x=256,
        y=112 + stats["cardHeight"] + 24,
        width=1136,
        title="项目列表",
        subtitle="最近 7 天有构建记录的项目",
        columns=["名称", "类型", "状态", "最近构建"],
        rows=[
            ["fast-web", "Vite", {"text": "运行中", "color": "#67c23a"}, "2 分钟前"],
            ["api", "Spring Boot", {"text": "构建失败", "color": "#f56c6c"}, "12 分钟前"],
        ],
        column_widths=[380, 260, 180, 268],
        row_actions=[{"text": "编辑", "action": f"goto:{second_id}"}, {"text": "构建", "action": "url:https://ci.example.com"}],
        page_id=first_id,
    )

    form = add_form_block(
        project,
        x=256,
        y=112,
        width=1136,
        title="新建项目",
        columns=3,
        fields=[
            {"label": "项目名称", "kind": "input", "value": "fast-web", "required": True, "span": 2},
            {"label": "运行环境", "kind": "select", "options": ["生产", "预发"]},
            {"label": "启动命令", "kind": "textarea", "span": 3, "help": "支持多行，逐行执行"},
            {"label": "负责人", "kind": "input", "required": True, "state": "error", "error": "负责人不能为空"},
            {"label": "端口", "kind": "number", "value": 8080},
        ],
        page_id=second_id,
    )
    add_field(
        project,
        x=256,
        y=112 + form["blockHeight"] + 24,
        width=360,
        label="备注",
        kind="textarea",
        help="最多 200 字",
        page_id=second_id,
    )

    add_state_block(
        project,
        kind="empty",
        x=256,
        y=112,
        width=720,
        height=340,
        title="还没有构建记录",
        description="创建第一个项目后即可查看构建记录。",
        page_id=third_id,
    )
    add_state_block(project, kind="error", x=1000, y=112, width=392, height=340, page_id=third_id)
    add_state_block(project, kind="loading", x=256, y=476, width=392, height=220, page_id=third_id)

    assert table["rowActionCount"] == 2
    assert [page["id"] for page in project["pages"]][1:] == [first_id, second_id, third_id]
    for page_id in (first_id, second_id, third_id):
        assert _widgets(project, page_id)
    _assert_no_clipped_text(project)
    report = validate_design(project, overlap=True)
    assert report["issueCount"] == 0, report["issues"]
    assert report["ok"] is True
    # 不带 overlap 的静态校验也要干净
    assert validate_design(project)["ok"] is True


def test_long_copy_narrow_blocks_never_clip_or_overlap():
    """长标题/窄卡片也要自撑高：不能裁字，也不能压到表格/分页上。"""
    project = create_project("长文案")
    long_title = "最近 7 天内有构建记录的项目汇总" * 3
    long_subtitle = "按环境分组统计，包含成功与失败的构建次数" * 2
    table = add_table_block(
        project,
        x=40,
        y=40,
        width=420,
        title=long_title,
        subtitle=long_subtitle,
        columns=["名称", "状态"],
        rows=[["fast-web", "运行中"], ["api", "构建失败"]],
        row_actions=[{"text": "编辑"}, {"text": "构建"}],
        page_id=project["pages"][0]["id"],
    )
    page_id = project["pages"][0]["id"]
    table_widget = _by_id(project, page_id, table["widgets"][-1])
    subtitle = _by_text(project, page_id, long_subtitle)
    card = _by_id(project, page_id, table["widgets"][0])
    assert subtitle["y"] + subtitle["height"] <= table_widget["y"]  # 副标题换行后把表格推下去
    assert table_widget["y"] + table_widget["height"] <= card["y"] + card["height"]
    pagination = next(widget for widget in _widgets(project, page_id) if widget["type"] == "pagination")
    assert card["x"] + 24 <= pagination["x"]
    assert pagination["x"] + pagination["width"] <= card["x"] + card["width"]
    _assert_no_clipped_text(project)
    _assert_clean(project)

    # 窄侧栏 + 长导航项：行高按文字撑开，图标/文字不叠
    long_nav = ["项目集总览与构建记录", "服务器"]
    narrow = scaffold_admin(
        project,
        name="窄侧栏",
        nav=long_nav,
        active=long_nav[0],
        sidebar=180,
        nav_icons="Menu",
        breadcrumb="项目集总览与构建记录 / 服务器",
        user="王冰冰",
        version="v1.4.0",
    )
    for item in narrow["navItems"]:
        text = _by_id(project, narrow["page"], item["textWidgetId"])
        icon = _by_id(project, narrow["page"], item["iconWidgetId"])
        assert not _intersects(icon, text)
        assert icon["y"] + icon["height"] <= text["y"] + text["height"]
    _assert_no_clipped_text(project)
    _assert_clean(project)
