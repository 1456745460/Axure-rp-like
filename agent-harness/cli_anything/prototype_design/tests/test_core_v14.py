"""Tests for v1.4 core contract: theme, upsert semantics, clamping, prune, delete cleanup, sync_chrome."""

from __future__ import annotations

import pytest

from cli_anything.prototype_design.core.actions import dangling_actions, parse_action
from cli_anything.prototype_design.core.batch import apply_batch
from cli_anything.prototype_design.core.project import (
    DocumentError,
    add_folder,
    add_page,
    create_project,
    delete_node,
    delete_page,
    load_project,
    save_project,
    set_theme,
    sync_chrome,
    validate_project,
)
from cli_anything.prototype_design.core.validate import estimated_text_height
from cli_anything.prototype_design.core.widgets import (
    add_widget,
    list_widgets,
    move_widget,
    resize_widget,
    upsert_widget,
    widget_summary,
)
from cli_anything.prototype_design.utils.node_backend import widget_defaults


def _add(project, page, kind, x=10, y=10, **kwargs):
    return add_widget(project, widget_defaults(kind), x, y, page_id=page["id"], **kwargs)


def _text(project, page, text, x=10, y=10, width=200, height=28, **kwargs):
    return _add(project, page, "text", x, y, props={"text": text}, width=width, height=height, **kwargs)


def _batch(project, ops, **kwargs):
    return apply_batch(project, ops, widget_defaults, **kwargs)


def _new_page(project, name="新页面", parent_id=None):
    """add_page returns a summary; tests need the live page dict to inspect widgets."""
    page_id = add_page(project, name, parent_id)["page"]["id"]
    return next(item for item in project["pages"] if item["id"] == page_id)


# ---------------------------------------------------------------- theme


def test_theme_is_optional_and_preserved_verbatim(tmp_path):
    project = create_project("theme")
    # 缺失时不自动补
    assert "theme" not in validate_project(project, "<memory>")
    assert "theme" not in create_project("bare")

    project["theme"] = {"primary": "#2563eb", "radius": 10, "font": "13px", "brand": {"logo": "x"}}
    validated = validate_project(project, "<memory>")
    # 不丢字段、不补默认、不改类型
    assert validated["theme"] == {"primary": "#2563eb", "radius": 10, "font": "13px", "brand": {"logo": "x"}}

    path = save_project(str(tmp_path / "theme.json"), project)
    loaded = load_project(path)
    assert loaded["theme"] == project["theme"]

    # null 视为没写，其它非对象直接报错
    assert "theme" not in validate_project({**project, "theme": None}, "<memory>")
    with pytest.raises(DocumentError, match="theme"):
        validate_project({**project, "theme": "blue"}, "<memory>")


def test_set_theme_shallow_merges_and_reports_changed_keys():
    project = create_project("theme")
    first = set_theme(project, {"primary": "#2563eb", "radius": "10"})
    assert first["theme"] == {"primary": "#2563eb", "radius": "10"}  # 数字/字符串原样保存
    assert first["changed"] == ["primary", "radius"]
    assert project["theme"] == {"primary": "#2563eb", "radius": "10"}

    second = set_theme(project, {"primary": "#ef4444", "success": "#67c23a"})
    assert second["theme"] == {"primary": "#ef4444", "radius": "10", "success": "#67c23a"}
    assert second["changed"] == ["primary", "success"]

    again = set_theme(project, {"primary": "#ef4444"})
    assert again["changed"] == []
    assert project["theme"]["radius"] == "10"

    empty = create_project("none")
    assert set_theme(empty, {})["theme"] == {}
    assert "theme" not in empty  # 空调用不凭空造字段
    with pytest.raises(DocumentError, match="theme"):
        set_theme(project, ["primary"])  # type: ignore[arg-type]


# ---------------------------------------------------------------- upsert coordinates


def test_upsert_without_coordinates_keeps_the_old_position():
    project = create_project("upsert")
    page = project["pages"][0]
    first = upsert_widget(project, widget_defaults("text"), "stable", 300, 200, props={"text": "一"}, page_id=page["id"])
    assert (first["x"], first["y"]) == (300, 200)

    second = upsert_widget(project, widget_defaults("text"), "stable", props={"text": "二"}, page_id=page["id"])
    assert (second["x"], second["y"]) == (300, 200)
    assert second["props"]["text"] == "二"
    assert second["clamped"] is False
    assert second["final"] == {"x": 300, "y": 200}

    # 只改 x 时 y 不动
    third = upsert_widget(project, widget_defaults("text"), "stable", 400, page_id=page["id"])
    assert (third["x"], third["y"]) == (400, 200)

    # 新控件仍然落到 0,0
    fresh = upsert_widget(project, widget_defaults("text"), "brand_new", props={"text": "新"}, page_id=page["id"])
    assert (fresh["x"], fresh["y"]) == (0, 0)

    # batch 的 upsert 同样不传坐标就不动
    _batch(project, [{"op": "upsert", "type": "text", "id": "stable", "props": {"text": "三"}}], page_id=page["id"])
    assert next(w for w in page["widgets"] if w["id"] == "stable")["y"] == 200


def test_batch_upsert_keeps_existing_x_when_only_y_is_given():
    project = create_project("batch-upsert")
    page = project["pages"][0]
    _batch(project, [{"op": "upsert", "type": "text", "id": "t", "x": 120, "y": 60}], page_id=page["id"])
    _batch(project, [{"op": "upsert", "type": "text", "id": "t", "y": 200}], page_id=page["id"])
    widget = next(item for item in page["widgets"] if item["id"] == "t")
    assert (widget["x"], widget["y"]) == (120, 200)


# ---------------------------------------------------------------- clamped / final


def test_add_widget_reports_clamped_and_final_coordinates():
    project = create_project("clamp")
    page = project["pages"][0]
    inside = add_widget(project, widget_defaults("button"), 40, 50, page_id=page["id"])
    assert inside["clamped"] is False
    assert inside["final"] == {"x": 40, "y": 50}
    assert (inside["x"], inside["y"]) == (40, 50)

    negative = add_widget(project, widget_defaults("button"), -30, -40, page_id=page["id"])
    assert negative["clamped"] is True
    assert negative["final"] == {"x": 0, "y": 0}

    far = add_widget(project, widget_defaults("button"), 10_000, 10_000, page_id=page["id"])
    assert far["clamped"] is True
    assert far["final"] == {"x": int(page["width"]) - int(far["width"]), "y": int(page["height"]) - int(far["height"])}

    omitted = add_widget(project, widget_defaults("button"), page_id=page["id"])
    assert (omitted["x"], omitted["y"]) == (0, 0)
    assert omitted["clamped"] is False


def test_move_upsert_and_resize_report_clamped_and_final():
    project = create_project("clamp")
    page = project["pages"][0]
    widget = _add(project, page, "button", 100, 100, width=120, height=40)

    moved = move_widget(project, widget["id"], -50, -50, page_id=page["id"])
    assert moved["clamped"] is True
    assert moved["final"] == {"x": 0, "y": 0}
    assert (moved["x"], moved["y"]) == (0, 0)

    moved_ok = move_widget(project, widget["id"], 200, 220, page_id=page["id"])
    assert moved_ok["clamped"] is False
    assert moved_ok["final"] == {"x": 200, "y": 220}

    # 放大到比画布还宽：x 没有可夹空间，保持原位（不再被挤到 0），因此不算 clamped。
    pushed = resize_widget(project, widget["id"], int(page["width"]) * 2, 40, page_id=page["id"])
    assert pushed["clamped"] is False
    assert pushed["final"] == {"x": 200, "y": 220}

    # 控件已经比画布宽：x 没有可夹空间，保留请求值（越界由 validate 报告），只有 y 被夹。
    upserted = upsert_widget(project, widget_defaults("button"), widget["id"], 10_000, 10_000, page_id=page["id"])
    assert upserted["clamped"] is True
    assert upserted["final"] == {"x": 10_000, "y": 860}


# ---------------------------------------------------------------- prune / quiet / autoHeight


def test_batch_prune_drops_prefix_leftovers_but_keeps_this_batch_writes():
    project = create_project("prune")
    page = project["pages"][0]
    _batch(
        project,
        [
            {"op": "upsert", "type": "text", "id": "kpi_1", "x": 10, "y": 10, "props": {"text": "一"}},
            {"op": "upsert", "type": "text", "id": "kpi_2", "x": 10, "y": 50, "props": {"text": "二"}},
            {"op": "upsert", "type": "text", "id": "kpi_3", "x": 10, "y": 90, "props": {"text": "三"}},
            {"op": "upsert", "type": "text", "id": "keep_me", "x": 10, "y": 130, "props": {"text": "留"}},
        ],
        page_id=page["id"],
    )
    report = _batch(
        project,
        [
            {"op": "upsert", "type": "text", "id": "kpi_1", "x": 10, "y": 10, "props": {"text": "一改"}},
            {"op": "add", "type": "text", "id": "kpi_new", "x": 10, "y": 200, "props": {"text": "新"}},
        ],
        page_id=page["id"],
        prune=["kpi_"],
    )
    ids = [widget["id"] for widget in page["widgets"]]
    assert report["pruned"] == ["kpi_2", "kpi_3"]
    assert ids == ["kpi_1", "keep_me", "kpi_new"]
    # pruned 不混进 results
    assert [item["op"] for item in report["results"]] == ["upsert", "add"]
    assert "prune" not in {item.get("op") for item in report["results"]}

    # 字符串前缀（含逗号）同样支持，且没匹配到就是空
    another = _batch(project, [], page_id=page["id"], prune="nothing_,still_nothing")
    assert another["pruned"] == []
    assert len(page["widgets"]) == 3


def test_batch_quiet_keeps_only_index_op_id_ok():
    project = create_project("quiet")
    page = project["pages"][0]
    report = _batch(
        project,
        [
            {"op": "upsert", "type": "text", "id": "title", "x": 10, "y": 10, "props": {"text": "标题"}},
            {"op": "set", "id": "title", "props": {"text": "新标题"}},
            {"op": "set"},
            {"op": "add", "type": "text", "x": 10, "y": 80, "props": {"text": "生成 id"}},
        ],
        page_id=page["id"],
        continue_on_error=True,
        quiet=True,
    )
    assert report["applied"] == 3 and report["failed"] == 1
    assert [set(item) for item in report["results"]] == [
        {"index", "op", "id", "ok"},
        {"index", "op", "id", "ok"},
        {"index", "op", "id", "ok", "error"},
        {"index", "op", "id", "ok"},
    ]
    assert report["results"][0]["id"] == "title"
    assert report["results"][2]["id"] is None
    assert report["results"][2]["ok"] is False
    assert report["results"][3]["id"]  # add 的生成 id 会回填
    assert "widget" not in report["results"][0]

    verbose = _batch(project, [{"op": "set", "id": "title", "props": {"text": "x"}}], page_id=page["id"])
    assert "widget" in verbose["results"][0]


def test_auto_height_grows_text_boxes_by_estimated_height():
    project = create_project("auto")
    page = project["pages"][0]
    text = "很长的一段说明文字" * 3
    widget = _add(project, page, "text", props={"text": text}, width=120, height=20, auto_height=True)
    assert widget["height"] == estimated_text_height(text, 120, 14)
    assert widget["height"] > 20

    # 已经够高时不会被压回去
    tall = _add(project, page, "text", props={"text": "短"}, width=120, height=200, auto_height=True)
    assert tall["height"] == 200

    # 不传 auto_height 保持旧行为
    plain = _add(project, page, "text", props={"text": text}, width=120, height=20)
    assert plain["height"] == 20

    # 批量 op 也支持 autoHeight
    report = _batch(
        project,
        [{"op": "add", "type": "text", "id": "auto_batch", "x": 10, "y": 300, "width": 120, "height": 20,
          "props": {"text": text}, "autoHeight": True}],
        page_id=page["id"],
    )
    assert report["results"][0]["widget"]["height"] == estimated_text_height(text, 120, 14)


# ---------------------------------------------------------------- delete cleanup


def _dangling_project():
    project = create_project("dangling")
    home = project["pages"][0]
    second = _new_page(project, "项目集")
    button = _add(project, home, "button", props={"text": "去项目集"}, action=parse_action(f"goto:{second['id']}"))
    panel = _add(project, second, "card", props={"title": "面板", "content": "内容"}, width=200, height=120)
    toggle_btn = _add(
        project,
        home,
        "button",
        10,
        80,
        props={"text": "开关"},
        action=parse_action(f"toggle:{panel['id']}"),
    )
    return project, home, second, button, panel, toggle_btn


def test_delete_page_clears_goto_and_toggle_and_reports_dangling_actions():
    project, home, second, button, panel, toggle_btn = _dangling_project()
    assert dangling_actions(project) == []

    result = delete_page(project, second["id"])
    snapshot = result["danglingActions"]
    assert {(item["widgetId"], item["action"]["type"]) for item in snapshot} == {
        (button["id"], "goto"),
        (toggle_btn["id"], "toggle"),
    }
    assert all(set(item) == {"pageId", "widgetId", "action"} for item in snapshot)
    assert all(item["pageId"] == home["id"] for item in snapshot)

    # 文档里已经没有指向被删页/被删控件的动作
    assert dangling_actions(project) == []
    for widget in home["widgets"]:
        assert "action" not in widget
    validate_project(project, "<memory>")


def test_delete_node_clears_actions_pointing_into_the_folder():
    project = create_project("dangling-node")
    home = project["pages"][0]
    folder = add_folder(project, "项目集")
    inner = _new_page(project, "列表", folder["id"])
    button = _add(project, home, "button", props={"text": "去列表"}, action=parse_action(f"goto:{inner['id']}"))
    result = delete_node(project, folder["id"])
    assert [item["widgetId"] for item in result["danglingActions"]] == [button["id"]]
    assert result["danglingActions"][0]["action"] == {"type": "goto", "targetId": inner["id"]}
    assert dangling_actions(project) == []
    assert "action" not in home["widgets"][0]


def test_dangling_actions_reports_but_does_not_mutate():
    project = create_project("dangling-report")
    home = project["pages"][0]
    other = _new_page(project, "其它")
    button = _add(project, home, "button", props={"text": "去"}, action=parse_action(f"goto:{other['id']}"))
    project["pages"] = [home]  # 模拟手工删页（绕过 delete_page 的清理）
    rows = dangling_actions(project)
    assert rows == [
        {
            "pageId": home["id"],
            "pageName": home["name"],
            "widgetId": button["id"],
            "type": "goto",
            "targetId": other["id"],
        }
    ]
    assert home["widgets"][0]["action"]["type"] == "goto"


# ---------------------------------------------------------------- sync chrome


def _chrome_project():
    project = create_project("chrome")
    source = project["pages"][0]
    source["name"] = "项目集"
    nav = _add(
        project,
        source,
        "button",
        -5,
        60,
        props={"text": "项目集"},
        width=200,
        height=40,
        widget_id="nav_item_1",
        action=parse_action(f"goto:{source['id']}"),
        style={"background": "#111827", "fontSize": 13},
    )
    brand = _add(
        project,
        source,
        "text",
        10,
        10,
        props={"text": "Fast Build"},
        width=180,
        height=22,
        widget_id="topbar_brand",
    )
    body = _text(project, source, "页面正文", 260, 120, widget_id="content_body")
    second = _new_page(project, "服务器")
    _add(project, second, "button", 0, 0, props={"text": "旧导航"}, width=200, height=40, widget_id="nav_old")
    _text(project, second, "服务器正文", 260, 120, widget_id="content_server")
    return project, source, second, nav, brand, body


def test_sync_chrome_copies_only_prefixed_widgets_with_fresh_ids():
    project, source, second, nav, brand, body = _chrome_project()
    report = sync_chrome(project, source["id"])
    assert report["source"] == source["id"]
    assert report["totalCopied"] == 2
    assert report["pages"] == [
        {"pageId": second["id"], "removed": 1, "copied": 2},
    ]

    widgets = second["widgets"]
    ids = [widget["id"] for widget in widgets]
    assert "nav_old" not in ids
    assert nav["id"] not in ids and brand["id"] not in ids
    assert "content_server" in ids
    assert not any(widget_id == body["id"] for widget_id in ids)

    nav_copy = next(widget for widget in widgets if widget["id"].startswith("nav_"))
    brand_copy = next(widget for widget in widgets if widget["id"].startswith("topbar_"))
    assert nav_copy["props"]["text"] == "项目集"
    assert (nav_copy["x"], nav_copy["y"]) == (0, 60)  # 源页 x=-5 已被 add_widget 夹到 0
    assert nav_copy["style"]["background"] == "#111827"
    # 导航 goto 保持原样（首页仍指向母版页），不因复制到其它页而改成目标页自身。
    assert nav_copy["action"] == {"type": "goto", "targetId": source["id"]}
    assert brand_copy["props"]["text"] == "Fast Build"
    # goto 源页 -> 目标页
    assert dangling_actions(project) == []


def test_sync_chrome_is_idempotent_and_stable_when_repeated():
    project, source, second, *_ = _chrome_project()
    sync_chrome(project, source["id"])
    first_ids = [widget["id"] for widget in second["widgets"] if widget["id"].startswith(("nav_", "topbar_"))]
    assert len(first_ids) == 2

    again = sync_chrome(project, source["id"])
    assert again["pages"][0]["removed"] == 2
    assert again["pages"][0]["copied"] == 2
    ids = [widget["id"] for widget in second["widgets"]]
    assert len(ids) == 3  # 2 chrome 副本 + 1 正文，重复同步不会堆积
    assert ids[0].startswith("nav_") and ids[1].startswith("topbar_")
    assert ids[2] == "content_server"
    assert not set(first_ids) & set(ids)


def test_sync_chrome_targets_are_explicit_and_validated():
    project, source, second, *_ = _chrome_project()
    third = _new_page(project, "配置")
    report = sync_chrome(project, source["id"], page_ids=[third["id"]])
    assert [item["pageId"] for item in report["pages"]] == [third["id"]]
    assert len(third["widgets"]) == 2
    # 未点名的页保持原样（旧 chrome 仍在）
    assert [widget["id"] for widget in second["widgets"]] == ["nav_old", "content_server"]

    comma = sync_chrome(project, source["id"], f"{third['id']},{second['id']}")
    assert [item["pageId"] for item in comma["pages"]] == [third["id"], second["id"]]
    assert comma["totalCopied"] == 4

    # CLI 的 multiple=True 会把 --to 传成元组/列表
    other = _new_page(project, "其它")
    as_tuple = sync_chrome(project, source["id"], (other["id"],))
    assert [item["pageId"] for item in as_tuple["pages"]] == [other["id"]]
    as_str = sync_chrome(project, source["id"], page_ids=other["id"])
    assert [item["pageId"] for item in as_str["pages"]] == [other["id"]]

    with pytest.raises(DocumentError, match="页面不存在"):
        sync_chrome(project, source["id"], "page_missing")
    with pytest.raises(DocumentError, match="页面不存在"):
        sync_chrome(project, "page_missing")
    # 源页没有可同步的母版控件时报错，而不是静默复制 0 个（自定义侧栏要 --prefix/--id）
    empty = create_project("empty")
    with pytest.raises(DocumentError, match="没有可同步的母版控件"):
        sync_chrome(empty, empty["pages"][0]["id"])


def test_sync_chrome_remaps_toggle_targets_inside_the_chrome():
    project = create_project("chrome-toggle")
    source = project["pages"][0]
    panel = _add(project, source, "card", 10, 60, props={"title": "菜单", "content": ""}, width=180, height=120,
                 widget_id="nav_panel")
    _add(
        project,
        source,
        "button",
        10,
        10,
        props={"text": "菜单"},
        width=180,
        height=40,
        widget_id="nav_toggle",
        action=parse_action(f"toggle:{panel['id']}"),
    )
    second = _new_page(project, "目标")
    sync_chrome(project, source["id"])
    toggle = next(widget for widget in second["widgets"] if widget["id"].startswith("nav_") and widget.get("action"))
    copied_panel = next(
        widget for widget in second["widgets"] if widget["id"].startswith("nav_") and widget is not toggle
    )
    assert toggle["action"] == {"type": "toggle", "targetId": copied_panel["id"]}
    assert dangling_actions(project) == []


# ---------------------------------------------------------------- brief summaries


def test_widget_summary_and_list_widgets_support_brief():
    project = create_project("brief")
    page = project["pages"][0]
    widget = _add(
        project,
        page,
        "text",
        12,
        34,
        props={"text": "标题"},
        width=180,
        height=40,
        style={"fontSize": 16},
        action=parse_action("back"),
    )
    raw = next(item for item in page["widgets"] if item["id"] == widget["id"])
    brief = widget_summary(raw, brief=True)
    assert set(brief) == {"id", "type", "name", "x", "y", "width", "height", "action"}
    assert brief["action"] == {"type": "back"}
    assert brief["id"] == widget["id"]

    full = widget_summary(raw)
    assert set(full) == {"id", "type", "name", "x", "y", "width", "height", "zIndex", "props", "style", "action"}
    assert full["props"]["text"] == "标题"

    assert set(list_widgets(project, page["id"], brief=True)[0]) == set(brief)
    assert "props" in list_widgets(project, page["id"])[0]
