"""Tests for v1.3: feedback fixes, actions, page ops and PNG zip export."""

from __future__ import annotations

import json
import zipfile

import pytest
from click.testing import CliRunner

from cli_anything.prototype_design.core.actions import parse_action, validate_action
from cli_anything.prototype_design.core.batch import apply_batch
from cli_anything.prototype_design.core.export import export_html, export_png_zip, page_entries
from cli_anything.prototype_design.core.session import get_session
from cli_anything.prototype_design.core.project import (
    DocumentError,
    add_folder,
    add_page,
    create_project,
    delete_node,
    delete_page,
    duplicate_page,
    list_tree,
    load_project,
    resize_page,
    save_project,
    validate_project,
)
from cli_anything.prototype_design.core.style import prepare_style
from cli_anything.prototype_design.core.scaffold import add_stats, add_table_block, scaffold_admin
from cli_anything.prototype_design.core.validate import validate_design
from cli_anything.prototype_design.core.widgets import (
    add_widget,
    clear_widget,
    order_widget,
    set_widget,
    upsert_widget,
)
from cli_anything.prototype_design.prototype_design_cli import cli
from cli_anything.prototype_design.utils import browser as browser_tools
from cli_anything.prototype_design.utils.node_backend import find_node, widget_defaults


def _text(project, page, text, x, y, width=200, height=28, **kwargs):
    return add_widget(
        project,
        widget_defaults("text"),
        x,
        y,
        props={"text": text},
        width=width,
        height=height,
        page_id=page["id"],
        **kwargs,
    )


def test_delete_last_page_refuses_instead_of_resurrecting_home():
    project = create_project("one")
    node_id = project["tree"][0]["id"]
    with pytest.raises(DocumentError, match="最后一个页面"):
        delete_node(project, node_id)
    assert len(project["pages"]) == 1
    assert project["currentPageId"] == project["pages"][0]["id"]


def test_delete_last_page_with_allow_empty_keeps_project_empty():
    project = create_project("one")
    result = delete_node(project, project["tree"][0]["id"], allow_empty=True)
    assert result["empty"] is True
    assert project["pages"] == []
    assert project["currentPageId"] is None
    validate_project(project, "<memory>")


def test_blank_project_round_trips_and_page_delete_keeps_document_valid(tmp_path):
    project = create_project("blank", blank=True)
    path = save_project(str(tmp_path / "blank.json"), project)
    assert load_project(path)["pages"] == []
    page = add_page(project, "首页")["page"]
    delete_page(project, page["id"], allow_empty=True)
    validate_project(project, "<memory>")


def test_duplicate_page_rebuilds_widget_ids_and_remaps_toggle_targets():
    project = create_project("dup")
    page = project["pages"][0]
    target = _text(project, page, "面板", 40, 40, width=200, height=80)
    button = add_widget(
        project,
        widget_defaults("button"),
        40,
        140,
        props={"text": "切换"},
        page_id=page["id"],
    )
    set_widget(project, button["id"], action={"type": "toggle", "targetId": target["id"]}, page_id=page["id"])
    result = duplicate_page(project, page["id"], "副本")
    clone = next(item for item in project["pages"] if item["id"] == result["page"]["id"])
    assert clone["widgets"][0]["id"] != target["id"]
    assert clone["widgets"][1]["action"]["targetId"] == clone["widgets"][0]["id"]
    assert list_tree(project)[1]["label"] == "副本"


def test_page_add_rejects_a_parent_that_is_not_a_folder():
    project = create_project("parent")
    with pytest.raises(DocumentError, match="父文件夹不存在"):
        add_page(project, "错挂", "node_missing")
    with pytest.raises(DocumentError, match="不是文件夹"):
        add_page(project, "错挂", project["tree"][0]["id"])


def test_page_add_and_resize_set_the_page_size():
    project = create_project("size")
    page = add_page(project, "宽屏", width=1920, height=1080)["page"]
    assert (page["width"], page["height"]) == (1920, 1080)
    resized = resize_page(project, page["id"], width=1280, height=720)
    assert (resized["width"], resized["height"]) == (1280, 720)
    with pytest.raises(DocumentError, match="至少需要"):
        resize_page(project, page["id"])


def test_style_passes_through_and_blocked_keys_warn():
    project = create_project("style")
    page = project["pages"][0]
    warnings: list[str] = []
    widget = add_widget(
        project,
        widget_defaults("card"),
        0,
        0,
        style={"padding": 0, "boxShadow": "0 2px 8px #0003", "lineHeight": 1.6, "width": 300, "bogusKey": 1},
        width=200,
        height=100,
        page_id=page["id"],
        warnings=warnings,
    )
    assert widget["style"]["padding"] == 0
    assert widget["style"]["boxShadow"] == "0 2px 8px #0003"
    assert widget["style"]["lineHeight"] == 1.6
    assert "width" not in widget["style"]
    assert any("width" in message for message in warnings)
    assert any("bogusKey" in message for message in warnings)
    assert prepare_style({"margin": 4, "zIndex": 2}) == {"margin": 4}


def test_upsert_replace_and_clear_drop_stale_patch():
    project = create_project("replace")
    page = project["pages"][0]
    defaults = widget_defaults("card")
    upsert_widget(project, defaults, "card", 0, 0, props={"title": "旧", "content": "旧内容"}, page_id=page["id"])
    widget = upsert_widget(
        project, defaults, "card", 0, 0, props={"title": "新"}, replace=True, page_id=page["id"]
    )
    assert widget["props"] == {"title": "新", "content": "这里是卡片内容描述。"}
    upsert_widget(project, defaults, "card", 0, 0, props={"subtitle": "x"}, page_id=page["id"])
    cleared = clear_widget(project, "card", page_id=page["id"])
    assert cleared["props"] == {}
    assert cleared["cleared"] == ["props", "style"]


def test_overlap_is_container_aware_and_text_overflow_is_reported():
    project = create_project("overlap")
    page = project["pages"][0]
    add_widget(
        project,
        widget_defaults("card"),
        200,
        100,
        props={"title": "指标", "content": "4 个"},
        width=300,
        height=160,
        page_id=page["id"],
    )
    _text(project, page, "全部项目", 208, 108)
    report = validate_design(project, overlap=True)
    # 1px 级文本溢出现在是 warning，不阻断交付；errorCount 才是门槛。
    assert report["errorCount"] == 0, report["issues"]
    assert report["ignoredOverlaps"] == 1
    _text(project, page, "另一个浮层", 240, 130, width=120, height=24)
    floating = validate_design(project, overlap=True, ignore_containers=True)
    assert any(issue["code"] == "overlapping" for issue in floating["issues"])

    narrow = create_project("text")
    narrow_page = narrow["pages"][0]
    _text(narrow, narrow_page, "很长的一段说明文字" * 4, 10, 10, width=80, height=20)
    codes = [issue["code"] for issue in validate_design(narrow)["issues"]]
    assert "text_overflow" in codes


def test_scaffolded_page_passes_container_aware_overlap():
    project = create_project("scaffold")
    result = scaffold_admin(project, name="项目集", nav=["项目集", "服务器"], active="项目集")
    page = next(item for item in project["pages"] if item["id"] == result["page"])
    add_stats(project, x=256, y=184, width=1136, count=2, labels=["全部", "运行中"], values=["4", "2"], page_id=page["id"])
    add_table_block(
        project,
        x=256,
        y=416,
        width=1136,
        columns=["名称", "类型"],
        rows=[["fast-web", "Vite"], ["api", "Spring Boot"]],
        column_widths=[200, 120],
        page_id=page["id"],
    )
    report = validate_design(project, overlap=True)
    assert report["issueCount"] == 0, report["issues"]


def test_batch_supports_replace_clear_and_order():
    project = create_project("batch")
    page = project["pages"][0]
    report = apply_batch(
        project,
        [
            {"op": "upsert", "type": "card", "id": "bg", "x": 0, "y": 0, "width": 200, "height": 200,
             "props": {"title": "旧", "content": "旧"}},
            {"op": "upsert", "type": "card", "id": "bg", "x": 0, "y": 0, "width": 200, "height": 200,
             "props": {"title": "新"}, "replace": True},
            {"op": "upsert", "type": "text", "id": "t", "x": 10, "y": 10, "props": {"text": "hi"}},
            {"op": "order", "id": "t", "mode": "front"},
            {"op": "clear", "id": "bg", "style": True, "props": True},
        ],
        widget_defaults,
        page_id=page["id"],
    )
    assert report["applied"] == 5
    background = next(item for item in page["widgets"] if item["id"] == "bg")
    assert background["props"] == {}
    assert background["style"] == {}
    assert report["results"][3]["widget"]["stack"][-1] == "t"


def test_actions_parse_validate_and_reach_the_exported_html(tmp_path):
    project = create_project("actions")
    page = project["pages"][0]
    second = add_page(project, "项目集")["page"]
    button = add_widget(
        project,
        widget_defaults("button"),
        20,
        20,
        props={"text": "新增项目"},
        width=120,
        height=40,
        action=parse_action(f"goto:{second['id']}"),
        page_id=page["id"],
    )
    assert button["action"] == {"type": "goto", "targetId": second["id"]}
    assert parse_action("back") == {"type": "back"}
    assert parse_action("url:https://example.com") == {"type": "url", "url": "https://example.com"}
    with pytest.raises(DocumentError, match="goto 目标页面不存在"):
        validate_action(project, {"type": "goto", "targetId": "page_missing"})
    add_widget(
        project,
        widget_defaults("card"),
        200,
        20,
        props={"title": "", "content": ""},
        width=200,
        height=100,
        page_id=page["id"],
    )
    html = export_html(project, str(tmp_path / "actions.html"))
    source = open(html["output"], encoding="utf-8").read()
    assert 'data-action="goto"' in source
    assert 'data-action-target=' in source
    assert "hashchange" in source
    assert "widgetById" in source
    # title/content 都是 "" 的卡片不再回退成占位文案
    assert "卡片标题" not in source
    assert "这里是卡片内容描述。" not in source


def test_export_html_options_and_open_exported_html(tmp_path):
    project = create_project("export")
    page = project["pages"][0]
    _text(project, page, "标题", 10, 10)
    full = export_html(project, str(tmp_path / "full.html"))
    full_source = open(full["output"], encoding="utf-8").read()
    assert 'class="sidebar"' in full_source
    assert '<div class="page-title">' in full_source

    bare = export_html(
        project,
        str(tmp_path / "bare.html"),
        options={"showOutline": False, "showPageTitle": False, "fit": False},
    )
    bare_source = open(bare["output"], encoding="utf-8").read()
    assert 'class="sidebar"' not in bare_source
    assert '<div class="page-title">' not in bare_source

    reopened = load_project(full["output"])
    assert reopened["name"] == "export"
    assert len(reopened["pages"]) == 1


def test_page_entries_mirror_the_folder_tree():
    project = create_project("tree")
    folder = add_folder(project, "项目集")
    page = add_page(project, "项目列表", folder["id"])["page"]
    first = project["pages"][0]
    entries = page_entries(project)
    assert entries[0][0] == "首页"
    assert any(path == "项目集/项目列表" and item["id"] == page["id"] for path, item in entries)
    assert first["id"] != page["id"]


def test_export_png_zip_layout(tmp_path):
    find_node()
    if not _browser_available():
        pytest.skip("没有可用的无头浏览器")
    project = create_project("png")
    page = project["pages"][0]
    page["width"], page["height"] = 320, 240
    add_widget(project, widget_defaults("card"), 20, 20, width=200, height=100, page_id=page["id"])
    folder = add_folder(project, "项目集")
    nested = add_page(project, "子页", folder["id"], width=320, height=240)["page"]
    output = tmp_path / "bundle.zip"
    result = export_png_zip(project, str(output))
    assert result["format"] == "png-zip"
    names = set(zipfile.ZipFile(output).namelist())
    assert "index.html" in names
    assert "manifest.json" in names
    assert "pages/项目集/子页/index.html" in names
    assert "pages/项目集/子页/子页.png" in names
    manifest = json.loads(zipfile.ZipFile(output).read("manifest.json"))
    assert [item["pageId"] for item in manifest["pages"]] == [page["id"], nested["id"]]


def test_subcommand_accepts_project_option_after_it(tmp_path):
    runner = CliRunner()
    target = tmp_path / "app.json"
    created = runner.invoke(cli, ["--json", "project", "new", "-o", str(target), "--name", "cli"])
    assert created.exit_code == 0, created.output
    result = runner.invoke(cli, ["--json", "page", "add", "第二页", "--project", str(target)])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["projectPath"] == str(target)
    assert payload["page"]["name"] == "第二页"


def test_misplaced_global_option_explains_the_position():
    runner = CliRunner()
    result = runner.invoke(cli, ["tree", "add-folder", "工作台", "--strict-project"])
    assert result.exit_code != 0
    assert "全局选项" in result.output


def test_clear_page_and_order_helpers():
    project = create_project("order")
    page = project["pages"][0]
    first = _text(project, page, "A", 0, 0)
    _text(project, page, "B", 0, 40)
    ordered = order_widget(project, first["id"], mode="front", page_id=page["id"])
    assert ordered["stack"][-1] == first["id"]
    assert ordered["stack"].index(first["id"]) == 1


def _browser_available() -> bool:
    try:
        browser_tools.find_browser()
    except DocumentError:
        return False
    return True


def test_opening_exported_html_saves_to_a_sibling_json(tmp_path):
    project = create_project("html-open")
    page = project["pages"][0]
    add_widget(project, widget_defaults("button"), 10, 10, props={"text": "保存"}, page_id=page["id"])
    html = export_html(project, str(tmp_path / "src.html"))
    sess = get_session()
    sess.open_path(html["output"])
    assert sess.project_path and sess.project_path.endswith("src.json")
    assert sess.source_path and sess.source_path.endswith("src.html")
    sess.mutate(lambda doc: add_page(doc, "第二页"))
    sess.save_session()
    assert "<!DOCTYPE html>" in (tmp_path / "src.html").read_text(encoding="utf-8")
    saved = json.loads((tmp_path / "src.json").read_text(encoding="utf-8"))
    assert len(saved["pages"]) == 2


def test_trailing_dry_run_does_not_create_the_project_file(tmp_path):
    runner = CliRunner()
    target = tmp_path / "dry.json"
    result = runner.invoke(cli, ["--json", "project", "new", "-o", str(target), "--dry-run"])
    assert result.exit_code == 0, result.output
    assert not target.exists()
