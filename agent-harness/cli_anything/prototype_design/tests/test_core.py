"""Unit tests for the project document. No Node, no installed CLI."""

import json
import os

import pytest

from cli_anything.prototype_design.core.project import (
    DocumentError,
    add_folder,
    add_page,
    create_project,
    delete_node,
    load_project,
    move_node,
    rename_node,
    rename_page,
    save_project,
    switch_page,
)
from cli_anything.prototype_design.core.session import Session, session_file_for
from cli_anything.prototype_design.core.widgets import add_widget, move_widget, remove_widget, set_widget


def test_create_project_matches_editor_start():
    project = create_project("登录稿")
    assert set(project) == {"name", "tree", "pages", "currentPageId"}
    assert project["name"] == "登录稿"
    assert len(project["pages"]) == 1
    page = project["pages"][0]
    assert page["name"] == "首页"
    assert page["width"] == 1440
    assert page["height"] == 900
    assert page["widgets"] == []
    assert project["currentPageId"] == page["id"]
    node = project["tree"][0]
    assert node["type"] == "page"
    assert node["label"] == "首页"
    assert node["pageId"] == page["id"]


def test_blank_name_falls_back():
    assert create_project("   ")["name"] == "未命名项目"


def test_save_and_load_round_trip(tmp_path):
    project = create_project()
    path = tmp_path / "demo.json"
    save_project(str(path), project)
    loaded = load_project(str(path))
    assert loaded == project
    text = path.read_text(encoding="utf-8")
    assert "selectedWidgetId" not in text


def test_save_refuses_overwrite(tmp_path):
    path = tmp_path / "demo.json"
    save_project(str(path), create_project())
    with pytest.raises(DocumentError, match="拒绝覆盖"):
        save_project(str(path), create_project("另一个"))
    save_project(str(path), create_project("另一个"), overwrite=True)
    assert load_project(str(path))["name"] == "另一个"


def test_load_missing_and_bad_json(tmp_path):
    missing = tmp_path / "nope.json"
    with pytest.raises(DocumentError, match="不存在"):
        load_project(str(missing))
    bad = tmp_path / "bad.json"
    bad.write_text("{", encoding="utf-8")
    with pytest.raises(DocumentError, match="不是合法 JSON"):
        load_project(str(bad))


def test_load_rejects_wrong_shape(tmp_path):
    path = tmp_path / "shape.json"
    path.write_text(json.dumps({"name": "x", "tree": [], "pages": []}), encoding="utf-8")
    with pytest.raises(DocumentError, match="currentPageId"):
        load_project(str(path))


def test_add_rename_switch_page():
    project = create_project()
    added = add_page(project, "列表")
    assert project["currentPageId"] == added["page"]["id"]
    assert added["page"]["name"] == "列表"
    renamed = rename_page(project, "列表", "订单列表")
    assert renamed["name"] == "订单列表"
    node = next(item for item in project["tree"] if item["pageId"] == added["page"]["id"])
    assert node["label"] == "订单列表"
    home_id = project["pages"][0]["id"]
    switched = switch_page(project, "首页")
    assert switched["current"] is True
    assert project["currentPageId"] == home_id
    same_name_id = add_page(project, "首页")["page"]["id"]
    with pytest.raises(DocumentError, match=f"名称不唯一.*{home_id}.*{same_name_id}"):
        switch_page(project, "首页")
    assert switch_page(project, home_id)["id"] == home_id


def test_folder_and_move():
    project = create_project()
    folder = add_folder(project, "后台")
    page = add_page(project, "详情", parent_id=folder["id"])
    assert project["tree"][-1]["id"] == folder["id"]
    assert project["tree"][-1]["children"][-1]["pageId"] == page["page"]["id"]
    home = project["tree"][0]
    moved = move_node(project, page["node"]["id"], home["id"], "after")
    assert moved["id"] == page["node"]["id"]
    assert [item["id"] for item in project["tree"][:2]] == [home["id"], page["node"]["id"]]
    with pytest.raises(DocumentError, match="inner"):
        move_node(project, folder["id"], home["id"], "inner")


def test_move_into_self_fails():
    project = create_project()
    folder = add_folder(project, "组")
    child = add_folder(project, "子组", parent_id=folder["id"])
    with pytest.raises(DocumentError, match="自己"):
        move_node(project, folder["id"], child["id"], "inner")


def test_delete_last_page_requires_allow_empty():
    project = create_project()
    only = project["tree"][0]["id"]
    with pytest.raises(DocumentError, match="最后一个页面"):
        delete_node(project, only)
    assert len(project["pages"]) == 1

    result = delete_node(project, only, allow_empty=True)
    assert result["empty"] is True
    assert project["pages"] == []
    assert project["currentPageId"] is None


def test_rename_node_syncs_page_name():
    project = create_project()
    node_id = project["tree"][0]["id"]
    rename_node(project, node_id, "封面")
    assert project["pages"][0]["name"] == "封面"
    assert project["tree"][0]["label"] == "封面"


def test_save_is_utf8(tmp_path):
    path = tmp_path / "中文.json"
    save_project(str(path), create_project("原型"))
    assert "原型" in path.read_text(encoding="utf-8")
    assert os.path.isfile(path)


BUTTON = {
    "type": "button",
    "label": "按钮",
    "defaultProps": {"text": "按钮"},
    "defaultSize": {"width": 96, "height": 36},
    "defaultStyle": {"background": "#409eff", "color": "#ffffff"},
}


def test_add_widget_uses_library_defaults_and_clamps():
    project = create_project()
    added = add_widget(project, BUTTON, -20, 10, props={"text": "保存"})
    widget = project["pages"][0]["widgets"][0]
    assert added["id"] == widget["id"]
    assert widget["x"] == 0
    assert widget["y"] == 10
    assert widget["props"]["text"] == "保存"
    assert widget["style"]["background"] == "#409eff"
    assert widget["zIndex"] == 1
    second = add_widget(project, BUTTON, 40, 40)
    assert project["pages"][0]["widgets"][1]["zIndex"] == 2
    assert second["props"]["text"] == "按钮"


def test_set_move_remove_widget():
    project = create_project()
    added = add_widget(project, BUTTON, 10, 10)
    set_widget(project, added["id"], name="主按钮", props={"text": "提交"})
    moved = move_widget(project, added["id"], 80, 90)
    assert moved["x"] == 80
    assert moved["y"] == 90
    assert project["pages"][0]["widgets"][0]["name"] == "主按钮"
    remove_widget(project, added["id"])
    assert project["pages"][0]["widgets"] == []
    with pytest.raises(DocumentError, match="控件不存在"):
        remove_widget(project, added["id"])


def test_session_undo_redo_and_history_file(tmp_path):
    path = tmp_path / "demo.json"
    sess = Session()
    sess.set_project(create_project("稿"), str(path), reset_history=True)
    home_id = sess.project["currentPageId"]
    sess.mutate(lambda project: add_page(project, "列表"))
    assert sess.project["pages"][1]["name"] == "列表"
    sess.undo()
    assert sess.project["currentPageId"] == home_id
    assert len(sess.project["pages"]) == 1
    sess.redo()
    assert sess.project["pages"][1]["name"] == "列表"
    sess.save_session()
    loaded = json.loads(path.read_text(encoding="utf-8"))
    assert set(loaded) == {"name", "tree", "pages", "currentPageId"}
    history = json.loads(session_file_for(str(path)).read_text(encoding="utf-8"))
    assert history["past"]
    assert path.parent not in session_file_for(str(path)).parents or session_file_for(str(path)).parent != path.parent
    assert session_file_for(str(path)).parent != path.parent


def test_session_dry_history_cap():
    sess = Session()
    sess.set_project(create_project(), "/tmp/cap.json", reset_history=True)
    for index in range(65):
        sess.mutate(lambda project, i=index: rename_page(project, project["currentPageId"], f"p{i}"))
    assert len(sess._past) == 60
    with pytest.raises(DocumentError, match="没有可重做"):
        sess.redo()
