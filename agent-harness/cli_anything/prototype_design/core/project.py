"""Read and write the editor's project document.

The on-disk file is exactly the document the editor saves:
``name``, ``tree``, ``pages``, ``currentPageId``. Session state never
lands in this file.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import time
from typing import Any, Sequence

DOCUMENT_KEYS = ("name", "tree", "pages", "currentPageId")
# 可选顶层字段：缺失时不自动补，存在时原样保留（不认识的子键也不丢）。
# defaultStyles：按控件类型预置 style，add/upsert 时作为基线合并（免得每页重复同一条样式）。
OPTIONAL_DOCUMENT_KEYS = ("theme", "defaultStyles", "customCss")
# 侧栏（nav_）/ 顶栏（topbar_）的 chrome 控件前缀，scaffold admin 与 sync-chrome 共享。
CHROME_PREFIXES = ("nav_", "topbar_")
DEFAULT_PAGE_SIZE = {"width": 1440, "height": 900}
MIN_PAGE_WIDTH = 320
MIN_PAGE_HEIGHT = 240
_HTML_PROJECT = re.compile(r"<script\b[^>]*\bid=[\"']prototype-project[\"'][^>]*>([\s\S]*?)</script>", re.IGNORECASE)


class DocumentError(Exception):
    """A project file or document mutation failed. Message is for agents."""


def new_id(prefix: str) -> str:
    millis = int(time.time() * 1000)
    return f"{prefix}_{millis:x}_{secrets.token_hex(3)}"


def create_project(name: str = "未命名项目", *, blank: bool = False) -> dict[str, Any]:
    document: dict[str, Any] = {
        "name": (name or "").strip() or "未命名项目",
        "tree": [],
        "pages": [],
        "currentPageId": None,
    }
    if blank:
        # 空项目只给 CLI 用：先建目录/页面，避免默认「首页」被反复重建。
        return document
    page_id = new_id("page")
    page = _page(page_id, "首页")
    document["tree"] = [_page_node(page)]
    document["pages"] = [page]
    document["currentPageId"] = page_id
    return document


def load_project(path: str) -> dict[str, Any]:
    document, _ = load_project_with_kind(path)
    return document


def load_project_with_kind(path: str) -> tuple[dict[str, Any], bool]:
    """Return the document and whether it came from an exported HTML file."""
    if not os.path.isfile(path):
        raise DocumentError(f"项目文件不存在：{path}")
    try:
        with open(path, encoding="utf-8") as handle:
            text = handle.read().lstrip("\ufeff")
    except OSError as exc:
        raise DocumentError(f"无法读取项目文件：{path}（{exc}）") from exc
    stripped = text.lstrip()
    is_html = stripped.startswith("<") or stripped.lower().startswith("<!doctype")
    return validate_project(_parse_document(text, path), path), is_html


def derived_json_path(source_path: str) -> str:
    """HTML is a read-only source: edits are saved to a sibling .json, never back into the HTML."""
    stem = os.path.splitext(os.path.abspath(source_path))[0]
    candidate = f"{stem}.json"
    index = 2
    while os.path.exists(candidate):
        candidate = f"{stem}-{index}.json"
        index += 1
    return candidate


def _parse_document(text: str, path: str) -> Any:
    """Accept both the project JSON and an exported HTML that embeds it."""
    stripped = text.lstrip()
    if stripped.startswith("<") or stripped.lower().startswith("<!doctype"):
        match = _HTML_PROJECT.search(text)
        if not match:
            raise DocumentError(
                f"此 HTML 不含可编辑的项目数据：{path}（需用本工具或 CLI 新导出的 HTML，内嵌 #prototype-project）"
            )
        text = match.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise DocumentError(f"项目文件不是合法 JSON：{path}（{exc}）") from exc


def save_project(path: str, project: dict[str, Any], *, overwrite: bool = False) -> str:
    path = os.path.abspath(path)
    if os.path.exists(path) and not overwrite:
        raise DocumentError(f"文件已存在，拒绝覆盖：{path}。需要覆盖时请加 --overwrite")
    document = validate_project(project, path)
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    temporary = f"{path}.{os.getpid()}.tmp"
    try:
        with open(temporary, "w", encoding="utf-8") as handle:
            json.dump(document, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(temporary, path)
    except OSError as exc:
        raise DocumentError(f"无法写入项目文件：{path}（{exc}）") from exc
    finally:
        if os.path.exists(temporary):
            try:
                os.remove(temporary)
            except OSError:
                pass
    return path


def validate_project(data: Any, source: str = "<memory>") -> dict[str, Any]:
    if not isinstance(data, dict):
        raise DocumentError(f"项目必须是 JSON 对象：{source}")
    missing = [key for key in DOCUMENT_KEYS if key not in data]
    if missing:
        raise DocumentError(f"项目缺少字段 {', '.join(missing)}：{source}")
    name = data["name"]
    tree = data["tree"]
    pages = data["pages"]
    current = data["currentPageId"]
    if not isinstance(name, str) or not name.strip():
        raise DocumentError(f"name 必须是非空字符串：{source}")
    if not isinstance(tree, list):
        raise DocumentError(f"tree 必须是数组：{source}")
    if not isinstance(pages, list):
        raise DocumentError(f"pages 必须是数组：{source}")
    page_ids: list[str] = []
    for index, page in enumerate(pages):
        page_ids.append(_validate_page(page, source, index))
    if len(page_ids) != len(set(page_ids)):
        raise DocumentError(f"pages 里有重复 id：{source}")
    if not page_ids:
        # --allow-empty / project new --blank 产出的空项目；currentPageId 用 null 表示无当前页。
        if current not in (None, ""):
            raise DocumentError(f"pages 为空时 currentPageId 必须是 null：{source}")
        current = None
    else:
        if not isinstance(current, str) or not current:
            raise DocumentError(f"currentPageId 必须是非空字符串：{source}")
        if current not in page_ids:
            raise DocumentError(f"currentPageId 不在 pages 中：{current}")
    _validate_tree(tree, set(page_ids), source, seen=set())
    document: dict[str, Any] = {
        "name": name,
        "tree": tree,
        "pages": pages,
        "currentPageId": current,
    }
    if "theme" in data:
        theme = data["theme"]
        # theme 是可选的：null 视为没写；写了就必须是对象，且全部字段原样保留。
        if theme is not None:
            if not isinstance(theme, dict):
                raise DocumentError(f"theme 必须是键值对象：{source}")
            document["theme"] = theme
    if "defaultStyles" in data:
        styles = data["defaultStyles"]
        if styles is not None:
            if not isinstance(styles, dict):
                raise DocumentError(f"defaultStyles 必须是 {{控件类型: style 对象}}：{source}")
            for widget_type, style in styles.items():
                if style is not None and not isinstance(style, dict):
                    raise DocumentError(f"defaultStyles.{widget_type} 必须是对象：{source}")
            document["defaultStyles"] = styles
    if "customCss" in data:
        css = data["customCss"]
        if css is not None:
            if not isinstance(css, str):
                raise DocumentError(f"customCss 必须是字符串：{source}")
            if css.strip():
                document["customCss"] = css
    return document


def set_theme(project: dict[str, Any], values: dict[str, Any]) -> dict[str, Any]:
    """浅合并设计令牌，数字/字符串原样保存（导出层负责补 px）。"""
    if not isinstance(values, dict):
        raise DocumentError("theme 必须是键值对象，例如 {\"primary\": \"#2563eb\"}")
    existing = project.get("theme")
    theme: dict[str, Any] = dict(existing) if isinstance(existing, dict) else {}
    changed: list[str] = []
    for key, value in values.items():
        name = str(key)
        if name not in theme or theme[name] != value:
            changed.append(name)
        theme[name] = value
    if not theme:
        return {"theme": {}, "changed": changed}
    project["theme"] = theme
    return {"theme": dict(theme), "changed": changed}


def set_custom_css(project: dict[str, Any], css: str | None) -> str:
    """Store project-level CSS (``customCss``), or drop it when empty.

    Sang the same tune as ``theme``/``defaultStyles``: the GUI preserves it but
    does not inject it into the design canvas, so the editor UI cannot be broken
    by project CSS. Export HTML, the preview iframe and PNG runs use it.
    """
    text = (css or "").strip()
    if text:
        project["customCss"] = text
    else:
        project.pop("customCss", None)
    return text


def project_info(project: dict[str, Any]) -> dict[str, Any]:
    current = current_page(project)
    return {
        "name": project["name"],
        "pageCount": len(project["pages"]),
        "currentPageId": project["currentPageId"],
        "currentPageName": current["name"] if current else None,
        "pages": list_pages(project),
    }


def default_styles(project: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Per-type style baseline stored on the project (``{}`` when unset)."""
    styles = project.get("defaultStyles")
    if not isinstance(styles, dict):
        return {}
    return {
        str(widget_type): dict(style)
        for widget_type, style in styles.items()
        if isinstance(style, dict) and style
    }


def set_default_style(
    project: dict[str, Any],
    widget_type: str,
    values: dict[str, Any],
    *,
    replace: bool = False,
) -> dict[str, Any]:
    """Merge (or replace) the per-type style baseline used by ``widget add/upsert``."""
    from cli_anything.prototype_design.core.style import prepare_style

    name = str(widget_type or "").strip()
    if not name:
        raise DocumentError("--for 需要控件类型，例如 --for button")
    styles = default_styles(project)
    warnings: list[str] = []
    prepared = prepare_style(values or {}, warnings)
    if replace:
        styles[name] = prepared
    else:
        styles.setdefault(name, {}).update(prepared)
    if not styles[name]:
        styles.pop(name, None)
    _store_default_styles(project, styles)
    return {"type": name, "style": styles.get(name, {}), "defaultStyles": styles, "warnings": warnings}


def clear_default_style(project: dict[str, Any], widget_type: str | None = None) -> dict[str, Any]:
    """Drop one type's baseline, or every baseline when ``widget_type`` is omitted."""
    styles = default_styles(project)
    removed: list[str] = []
    if widget_type:
        name = str(widget_type).strip()
        if name in styles:
            styles.pop(name)
            removed.append(name)
    else:
        removed = sorted(styles)
        styles = {}
    _store_default_styles(project, styles)
    return {"removed": removed, "defaultStyles": styles}


def _store_default_styles(project: dict[str, Any], styles: dict[str, dict[str, Any]]) -> None:
    if styles:
        project["defaultStyles"] = styles
    else:
        project.pop("defaultStyles", None)


def resolve_page_id(project: dict[str, Any], value: str, *, label: str = "页面") -> str:
    """Accept a page id or a page name and return the id (names must be unique).

    ``--page``/``--action goto:`` take ids in the docs, but typing the page name
    is what a human does; the id is what the document stores.
    """
    wanted = str(value or "").strip()
    if not wanted:
        raise DocumentError("需要一个页面 id 或页面名称")
    if find_page(project, wanted):
        return wanted
    matches = [page for page in project.get("pages") or [] if str(page.get("name") or "").strip() == wanted]
    if not matches:
        matches = [
            page
            for page in project.get("pages") or []
            if str(page.get("name") or "").strip().lower() == wanted.lower()
        ]
    if len(matches) == 1:
        return str(matches[0]["id"])
    if len(matches) > 1:
        ids = "、".join(str(page["id"]) for page in matches)
        raise DocumentError(f"{label}名称不唯一：{wanted}（{ids}），请改用 page id")
    raise DocumentError(f"{label}不存在：{wanted}。用 page list 查看页面 id 或名称")


def require_page(project: dict[str, Any], page_id: str | None = None) -> dict[str, Any]:
    """Resolve ``--page`` (or the current page) with an actionable error message."""
    if page_id:
        page = find_page(project, resolve_page_id(project, page_id))
        if page is None:
            # resolve_page_id 已保证存在，这里只是把“找不到”的异常路径写清楚。
            raise DocumentError(f"页面不存在：{page_id}")
        return page
    page = current_page(project)
    if not page:
        raise DocumentError(
            "当前没有页面：先执行 page add 新页面 NAME 建一页（或用 project new 不带 --blank 自带「首页」），"
            "再用 --page PAGE_ID 指定已有页面。"
        )
    return page


def list_pages(project: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "id": page["id"],
            "name": page["name"],
            "width": page["width"],
            "height": page["height"],
            "widgetCount": len(page.get("widgets") or []),
            "current": page["id"] == project["currentPageId"],
        }
        for page in project["pages"]
    ]


def list_tree(project: dict[str, Any]) -> list[dict[str, Any]]:
    """Flatten the folder tree so an agent can see node ids without parsing JSON."""
    rows: list[dict[str, Any]] = []
    pages = {page["id"]: page for page in project["pages"]}

    def walk(nodes: list[dict[str, Any]], depth: int, path: str) -> None:
        for node in nodes:
            label = str(node.get("label") or "")
            here = f"{path}/{label}" if path else label
            row: dict[str, Any] = {
                "id": node.get("id"),
                "type": node.get("type"),
                "label": label,
                "pageId": node.get("pageId"),
                "depth": depth,
                "path": here,
                "childCount": len(node.get("children") or []),
            }
            page = pages.get(node.get("pageId")) if node.get("type") == "page" else None
            if page:
                row["width"] = page["width"]
                row["height"] = page["height"]
                row["widgetCount"] = len(page.get("widgets") or [])
            rows.append(row)
            walk(node.get("children") or [], depth + 1, here)

    walk(project.get("tree") or [], 0, "")
    return rows


def current_page(project: dict[str, Any]) -> dict[str, Any] | None:
    return find_page(project, project["currentPageId"])


def find_page(project: dict[str, Any], page_id: str) -> dict[str, Any] | None:
    return next((page for page in project["pages"] if page["id"] == page_id), None)


def add_page(
    project: dict[str, Any],
    name: str = "新页面",
    parent_id: str | None = None,
    *,
    width: float | None = None,
    height: float | None = None,
) -> dict[str, Any]:
    page = _page(new_id("page"), name.strip() or "新页面", width=width, height=height)
    node = _page_node(page)
    project["pages"].append(page)
    _insert_node(project, node, parent_id)
    project["currentPageId"] = page["id"]
    return {"page": _page_summary(project, page), "node": _node_summary(node)}


def duplicate_page(
    project: dict[str, Any],
    page_id: str,
    name: str | None = None,
    *,
    switch: bool = True,
) -> dict[str, Any]:
    """Clone a page with fresh ids, right after the original in the tree.

    原型里重复的侧栏/顶栏不必再逐页重建；控件级动作里指向原页控件的 toggle
    目标会同时重映射到副本，避免副本上的按钮去开关原页的控件。
    """
    source = _require_page(project, page_id)
    page_id = source["id"]
    clone = json.loads(json.dumps(source))
    clone["id"] = new_id("page")
    clone["name"] = (name or "").strip() or f"{source['name']} 副本"
    id_map: dict[str, str] = {}
    widgets: list[dict[str, Any]] = []
    for widget in clone.get("widgets") or []:
        old_id = widget.get("id")
        widget["id"] = new_id("w")
        if old_id:
            id_map[old_id] = widget["id"]
        widgets.append(widget)
    clone["widgets"] = widgets
    for widget in widgets:
        _remap_toggle_targets(widget.get("action"), id_map)
        remap_connector_endpoints(widget, id_map)
    project["pages"].append(clone)
    node = _page_node(clone)
    source_node = find_page_node(project["tree"], page_id)
    if source_node:
        siblings = _siblings_of(project["tree"], source_node["id"])
        index = next(i for i, item in enumerate(siblings) if item["id"] == source_node["id"])
        siblings.insert(index + 1, node)
    else:
        project["tree"].append(node)
    if switch:
        project["currentPageId"] = clone["id"]
    return {
        "page": _page_summary(project, clone),
        "node": _node_summary(node),
        "widgetCount": len(widgets),
        "sourcePageId": page_id,
    }


def delete_page(project: dict[str, Any], page_id: str, *, allow_empty: bool = False) -> dict[str, Any]:
    page = _require_page(project, page_id)
    page_id = page["id"]
    remaining = [item for item in project["pages"] if item["id"] != page_id]
    if not remaining and not allow_empty:
        raise DocumentError(
            "不能删除最后一个页面：项目至少要有一页。需要空项目时加 --allow-empty（或用 project new --blank 新建）。"
        )
    project["pages"] = remaining
    node = find_page_node(project["tree"], page_id)
    if node:
        _remove_node(project["tree"], node["id"])
    if project["currentPageId"] == page_id:
        project["currentPageId"] = remaining[0]["id"] if remaining else None
    return {
        "deletedPage": {"id": page["id"], "name": page["name"], "widgetCount": len(page.get("widgets") or [])},
        "currentPageId": project["currentPageId"],
        "empty": not remaining,
        "danglingActions": _clear_dangling_actions(project),
    }


def resize_page(
    project: dict[str, Any], page_id: str, *, width: float | None = None, height: float | None = None
) -> dict[str, Any]:
    page = _require_page(project, page_id)
    if width is None and height is None:
        raise DocumentError("page resize 至少需要 --width 或 --height")
    target_width = int(width) if width is not None else int(page["width"])
    target_height = int(height) if height is not None else int(page["height"])
    if target_width < MIN_PAGE_WIDTH or target_height < MIN_PAGE_HEIGHT:
        raise DocumentError(f"页面尺寸不能小于 {MIN_PAGE_WIDTH}×{MIN_PAGE_HEIGHT}")
    page["width"], page["height"] = target_width, target_height
    overflow = [
        widget.get("id")
        for widget in page.get("widgets") or []
        if int(widget.get("x") or 0) + int(widget.get("width") or 0) > target_width
        or int(widget.get("y") or 0) + int(widget.get("height") or 0) > target_height
    ]
    return {**_page_summary(project, page), "outOfBounds": overflow}


def clear_page(project: dict[str, Any], page_id: str) -> dict[str, Any]:
    page = _require_page(project, page_id)
    removed = len(page.get("widgets") or [])
    page["widgets"] = []
    return {"page": _page_summary(project, page), "removed": removed}


def rename_page(project: dict[str, Any], page_id: str, name: str) -> dict[str, Any]:
    page = _require_page(project, page_id)
    label = name.strip()
    if not label:
        raise DocumentError("页面名称不能为空")
    page["name"] = label
    node = find_page_node(project["tree"], page["id"])
    if node:
        node["label"] = label
    return _page_summary(project, page)


def switch_page(project: dict[str, Any], page_id: str) -> dict[str, Any]:
    page = _require_page(project, page_id)
    project["currentPageId"] = page["id"]
    return _page_summary(project, page)


def add_folder(project: dict[str, Any], label: str = "新建文件夹", parent_id: str | None = None) -> dict[str, Any]:
    node = {
        "id": new_id("node"),
        "type": "folder",
        "label": label.strip() or "新建文件夹",
        "children": [],
    }
    _insert_node(project, node, parent_id)
    return _node_summary(node)


def rename_node(project: dict[str, Any], node_id: str, label: str) -> dict[str, Any]:
    node = _require_node(project, node_id)
    text = label.strip()
    if not text:
        raise DocumentError("名称不能为空")
    node["label"] = text
    if node.get("type") == "page" and node.get("pageId"):
        page = find_page(project, node["pageId"])
        if page:
            page["name"] = text
    return _node_summary(node)


def move_node(project: dict[str, Any], node_id: str, target_id: str, position: str = "inner") -> dict[str, Any]:
    if position not in {"inner", "before", "after"}:
        raise DocumentError("position 只能是 inner、before 或 after")
    node = _require_node(project, node_id)
    target = _require_node(project, target_id)
    if node is target or find_node(node.get("children") or [], target_id):
        raise DocumentError("不能把节点移动到自己或自己的子节点里")
    if position == "inner" and target.get("type") != "folder":
        raise DocumentError("只有文件夹可以接收 inner 移动")
    removed = _remove_node(project["tree"], node_id)
    if removed is None:
        raise DocumentError(f"节点不存在：{node_id}")
    if position == "inner":
        target.setdefault("children", []).append(removed)
    else:
        siblings = _siblings_of(project["tree"], target_id)
        index = next(i for i, item in enumerate(siblings) if item["id"] == target_id)
        siblings.insert(index + (1 if position == "after" else 0), removed)
    return _node_summary(removed)


def delete_node(project: dict[str, Any], node_id: str, *, allow_empty: bool = False) -> dict[str, Any]:
    node = _require_node(project, node_id)
    page_ids = set(_collect_page_ids(node))
    remaining = [page for page in project["pages"] if page["id"] not in page_ids]
    if page_ids and not remaining and not allow_empty:
        # 先拦再改：否则删完再报错，project 已经少了一页（只是没写盘）。
        raise DocumentError(
            "不能删除最后一个页面：项目至少要有一页。需要空项目时加 --allow-empty（或用 project new --blank 新建）。"
        )
    removed = _remove_node(project["tree"], node_id)
    if page_ids:
        project["pages"] = remaining
    if project["currentPageId"] not in {page["id"] for page in project["pages"]}:
        project["currentPageId"] = project["pages"][0]["id"] if project["pages"] else None
    return {
        "deleted": _node_summary(removed or node),
        "created": None,
        "empty": not project["pages"],
        "pageCount": len(project["pages"]),
        "danglingActions": _clear_dangling_actions(project),
    }


def sync_chrome(
    project: dict[str, Any],
    source_page_id: str,
    targets: str | Sequence[str] = "all",
    *,
    page_ids: Sequence[str] | str | None = None,
    prefixes: Sequence[str] | str | None = None,
    ids: Sequence[str] | str | None = None,
) -> dict[str, Any]:
    """Copy the source page's sidebar/topbar to other pages (a poor man's master page).

    By default only ``nav_``/``topbar_`` widgets travel; ``prefixes`` adds custom
    prefixes (``--prefix nav_,topbar_,custom_``) and ``ids`` names widgets
    explicitly, so a hand-built sidebar made of ``html`` widgets can be synced
    too. Each target page first drops the chrome it already has, so re-running the
    sync is idempotent, then receives copies with fresh (prefix-preserving) ids;
    ``goto:<source>`` is rewritten to the target page itself and ``toggle``
    targets inside the chrome are remapped.
    """
    source = find_page(project, source_page_id)
    if not source:
        raise DocumentError(f"页面不存在：{source_page_id}")
    wanted_prefixes = chrome_prefixes(prefixes)
    wanted_ids = _split_ids(ids)
    targets_ids = _sync_target_ids(project, source_page_id, targets, page_ids)
    # --id 是精确的源控件选择；--prefix 只是把前缀加进默认的 nav_/topbar_。
    wanted_id_set = set(wanted_ids)
    chrome = [
        widget
        for widget in source.get("widgets") or []
        if _is_master(widget, wanted_prefixes) or str(widget.get("id")) in wanted_id_set
    ]
    if not chrome:
        raise DocumentError(
            f"源页 {source_page_id} 没有可同步的母版控件（前缀 {'、'.join(wanted_prefixes)}"
            + (f"，或 --id {'、'.join(wanted_ids)}" if wanted_ids else "")
            + "）。自定义侧栏用 --prefix 追加前缀，或用 --id 指定控件。"
        )
    pages: list[dict[str, Any]] = []
    total = 0
    for target_id in targets_ids:
        page = find_page(project, target_id)
        if not page:
            raise DocumentError(f"页面不存在：{target_id}")
        copies: list[dict[str, Any]] = []
        id_map: dict[str, str] = {}
        for widget in chrome:
            clone = json.loads(json.dumps(widget))
            old_id = clone.get("id")
            clone["id"] = _chrome_id(str(old_id or "w_x"), wanted_prefixes, wanted_ids)
            if old_id:
                id_map[str(old_id)] = clone["id"]
            copies.append(clone)
        for clone in copies:
            action = clone.get("action")
            # 导航 goto 必须保持原样：侧栏的「首页」指向母版页，复制到其它页后仍应指向母版；
            # 改成目标页自身会让每页的首页链接都失效。只有副本内部的 toggle 需要重映射。
            _remap_toggle_targets(action, id_map)
            remap_connector_endpoints(clone, id_map)
        kept: list[dict[str, Any]] = []
        slot: int | None = None
        removed = 0
        for widget in page.get("widgets") or []:
            if _is_master(widget, wanted_prefixes, wanted_ids):
                removed += 1
                if slot is None:
                    slot = len(kept)
                continue
            kept.append(widget)
        insert_at = slot if slot is not None else 0
        page["widgets"] = kept[:insert_at] + copies + kept[insert_at:]
        total += len(copies)
        pages.append({"pageId": page["id"], "removed": removed, "copied": len(copies)})
    return {
        "source": source_page_id,
        "prefixes": list(wanted_prefixes),
        "ids": list(wanted_ids),
        "pages": pages,
        "totalCopied": total,
    }


def chrome_prefixes(prefixes: Sequence[str] | str | None = None) -> list[str]:
    """Default ``nav_``/``topbar_`` plus any caller-supplied prefixes."""
    wanted = list(CHROME_PREFIXES)
    for prefix in _split_ids(prefixes):
        if prefix not in wanted:
            wanted.append(prefix)
    return wanted


def _sync_target_ids(
    project: dict[str, Any],
    source_page_id: str,
    targets: str | Sequence[str] | None,
    page_ids: Sequence[str] | str | None,
) -> list[str]:
    wanted: list[str] = []
    if page_ids:
        wanted = _split_ids(page_ids)
    else:
        wanted = _split_ids(targets)
    if not wanted:
        return [page["id"] for page in project["pages"] if page["id"] != source_page_id]
    resolved: list[str] = []
    for page_id in wanted:
        if not find_page(project, page_id):
            raise DocumentError(f"页面不存在：{page_id}")
        if page_id not in resolved:
            resolved.append(page_id)
    return resolved


def _split_ids(value: str | Sequence[str] | None) -> list[str]:
    """Accept "all", "a,b", or a list/tuple of page ids from the CLI."""
    if value is None:
        return []
    parts = [value] if isinstance(value, str) else [str(item) for item in value]
    ids: list[str] = []
    for part in parts:
        for piece in str(part).split(","):
            piece = piece.strip()
            if not piece or piece.lower() == "all":
                continue
            if piece not in ids:
                ids.append(piece)
    return ids


def _is_master(
    widget: dict[str, Any],
    prefixes: Sequence[str] | None = None,
    ids: Sequence[str] | None = None,
) -> bool:
    """True for a widget this sync treats as master chrome.

    Explicit ``--id`` values are used as extra prefixes on target pages so a
    re-run removes the copies it inserted last time (``content`` →
    ``content_<hex>``), which keeps the sync idempotent.
    """
    widget_id = str(widget.get("id") or "")
    if not widget_id:
        return False
    wanted = list(prefixes or CHROME_PREFIXES)
    if ids:
        wanted.extend(str(item) for item in ids if item)
    return widget_id.startswith(tuple(wanted))


def _chrome_id(widget_id: str, prefixes: Sequence[str] | None = None, ids: Sequence[str] | None = None) -> str:
    """Fresh id that keeps the matched prefix so the next sync still finds it."""
    candidates = list(prefixes or CHROME_PREFIXES)
    if ids:
        candidates.extend(str(item) for item in ids if item)
    for prefix in candidates:
        if prefix and widget_id.startswith(prefix):
            fresh = new_id(prefix.rstrip("-_) \t") or "w")
            return fresh if fresh.startswith(prefix) else f"{prefix}{fresh}"
    return new_id("nav")


def remap_connector_endpoints(widget: dict[str, Any], id_map: dict[str, str]) -> None:
    """Re-point connector endpoints when their target widgets are cloned together."""
    if widget.get("type") != "connector" or not isinstance(props := widget.get("props"), dict):
        return
    for key in ("start", "end"):
        endpoint = props.get(key)
        if isinstance(endpoint, dict) and isinstance(target := endpoint.get("widgetId"), str) and target in id_map:
            endpoint["widgetId"] = id_map[target]


def translate_connector_points(widget: dict[str, Any], dx: float, dy: float) -> None:
    if widget.get("type") != "connector" or not isinstance(props := widget.get("props"), dict):
        return
    bends = props.get("points")
    vertices = [props.get("start"), props.get("end"), *(bends if isinstance(bends, list) else [])]
    for point in vertices:
        if isinstance(point, dict) and "widgetId" not in point and all(type(point.get(axis)) in (int, float) for axis in ("x", "y")):
            point["x"] += dx
            point["y"] += dy


def _remap_toggle_targets(action: Any, id_map: dict[str, str]) -> None:
    """Re-point toggle targets after a duplicate/sync; keeps every target, not just the first."""
    if not isinstance(action, dict) or action.get("type") != "toggle":
        return
    from cli_anything.prototype_design.core.actions import action_targets

    targets = [id_map.get(target, target) for target in action_targets(action)]
    if targets:
        action["targetId"] = targets[0]
        if len(targets) > 1:
            action["targetIds"] = targets
        else:
            action.pop("targetIds", None)


def _clear_dangling_actions(project: dict[str, Any]) -> list[dict[str, Any]]:
    """Drop goto/toggle actions whose target is gone; return a snapshot of what went."""
    from cli_anything.prototype_design.core.actions import dangling_actions

    broken = dangling_actions(project)
    if not broken:
        return []
    doomed = {(row.get("pageId"), row.get("widgetId")) for row in broken}
    removed: list[dict[str, Any]] = []
    for page in project["pages"]:
        for widget in page.get("widgets") or []:
            if (page.get("id"), widget.get("id")) not in doomed:
                continue
            action = widget.pop("action", None)
            removed.append({"pageId": page.get("id"), "widgetId": widget.get("id"), "action": action})
    return removed


def find_node(nodes: list[dict[str, Any]], node_id: str) -> dict[str, Any] | None:
    for node in nodes:
        if node.get("id") == node_id:
            return node
        found = find_node(node.get("children") or [], node_id)
        if found:
            return found
    return None


def find_page_node(nodes: list[dict[str, Any]], page_id: str) -> dict[str, Any] | None:
    for node in nodes:
        if node.get("type") == "page" and node.get("pageId") == page_id:
            return node
        found = find_page_node(node.get("children") or [], page_id)
        if found:
            return found
    return None


def _page(page_id: str, name: str, *, width: float | None = None, height: float | None = None) -> dict[str, Any]:
    return {
        "id": page_id,
        "name": name,
        "width": int(width) if width is not None else DEFAULT_PAGE_SIZE["width"],
        "height": int(height) if height is not None else DEFAULT_PAGE_SIZE["height"],
        "widgets": [],
    }


def _page_node(page: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": new_id("node"),
        "type": "page",
        "label": page["name"],
        "pageId": page["id"],
        "children": [],
    }


def _insert_node(project: dict[str, Any], node: dict[str, Any], parent_id: str | None) -> None:
    if not parent_id:
        project["tree"].append(node)
        return
    parent = find_node(project["tree"], parent_id)
    if not parent:
        if find_page(project, parent_id):
            raise DocumentError(f"{parent_id} 是 page id，--parent 需要 folder 的 node id。用 tree list 查看节点。")
        raise DocumentError(f"父文件夹不存在：{parent_id}。用 tree list 查看 node id。")
    if parent.get("type") != "folder":
        raise DocumentError(f"父节点不是文件夹：{parent_id}。--parent 需要 folder 的 node id。")
    parent.setdefault("children", []).append(node)


def _require_page(project: dict[str, Any], page_id: str) -> dict[str, Any]:
    if not page_id:
        raise DocumentError("需要一个页面 id 或页面名称")
    return require_page(project, page_id)


def _require_node(project: dict[str, Any], node_id: str) -> dict[str, Any]:
    node = find_node(project["tree"], node_id)
    if not node:
        # page id 与 node id 长得很像，传错时给一句能救回来的人话而不是 None 崩溃。
        if find_page(project, node_id):
            raise DocumentError(
                f"{node_id} 是 page id，tree 命令需要 node id。用 page list 或 tree 查看节点。"
            )
        raise DocumentError(f"目录节点不存在：{node_id}")
    return node


def page_detail(project: dict[str, Any], page_id: str) -> dict[str, Any]:
    """Full page including its widgets, for callers that need to edit in place."""
    page = _require_page(project, page_id)
    return {
        "id": page["id"],
        "name": page["name"],
        "width": page["width"],
        "height": page["height"],
        "widgets": page.get("widgets") or [],
        "current": page["id"] == project["currentPageId"],
    }


def _remove_node(nodes: list[dict[str, Any]], node_id: str) -> dict[str, Any] | None:
    for index, node in enumerate(nodes):
        if node.get("id") == node_id:
            return nodes.pop(index)
        removed = _remove_node(node.get("children") or [], node_id)
        if removed:
            return removed
    return None


def _siblings_of(nodes: list[dict[str, Any]], node_id: str) -> list[dict[str, Any]]:
    if any(node.get("id") == node_id for node in nodes):
        return nodes
    for node in nodes:
        children = node.get("children") or []
        if find_node(children, node_id):
            return _siblings_of(children, node_id)
    raise DocumentError(f"目录节点不存在：{node_id}")


def _collect_page_ids(node: dict[str, Any]) -> list[str]:
    ids: list[str] = []
    if node.get("type") == "page" and node.get("pageId"):
        ids.append(node["pageId"])
    for child in node.get("children") or []:
        ids.extend(_collect_page_ids(child))
    return ids


def _page_summary(project: dict[str, Any], page: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": page["id"],
        "name": page["name"],
        "width": page["width"],
        "height": page["height"],
        "widgetCount": len(page.get("widgets") or []),
        "current": page["id"] == project["currentPageId"],
    }


def _node_summary(node: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": node.get("id"),
        "type": node.get("type"),
        "label": node.get("label"),
        "pageId": node.get("pageId"),
    }


def _validate_page(page: Any, source: str, index: int) -> str:
    if not isinstance(page, dict):
        raise DocumentError(f"pages[{index}] 必须是对象：{source}")
    page_id = page.get("id")
    if not isinstance(page_id, str) or not page_id:
        raise DocumentError(f"pages[{index}].id 必须是非空字符串：{source}")
    if not isinstance(page.get("name"), str):
        raise DocumentError(f"pages[{index}].name 必须是字符串：{source}")
    for key in ("width", "height"):
        if not isinstance(page.get(key), (int, float)) or isinstance(page.get(key), bool):
            raise DocumentError(f"pages[{index}].{key} 必须是数字：{source}")
    if not isinstance(page.get("widgets"), list):
        raise DocumentError(f"pages[{index}].widgets 必须是数组：{source}")
    return page_id


def _validate_tree(nodes: Any, page_ids: set[str], source: str, trail: str = "tree", seen: set[str] | None = None) -> None:
    if not isinstance(nodes, list):
        raise DocumentError(f"{trail} 必须是数组：{source}")
    if seen is None:
        seen = set()
    for index, node in enumerate(nodes):
        where = f"{trail}[{index}]"
        if not isinstance(node, dict):
            raise DocumentError(f"{where} 必须是对象：{source}")
        node_id = node.get("id")
        if not isinstance(node_id, str) or not node_id:
            raise DocumentError(f"{where}.id 必须是非空字符串：{source}")
        if node_id in seen:
            raise DocumentError(f"目录节点 id 重复：{node_id}")
        seen.add(node_id)
        if node.get("type") not in {"page", "folder"}:
            raise DocumentError(f"{where}.type 必须是 page 或 folder：{source}")
        if not isinstance(node.get("label"), str):
            raise DocumentError(f"{where}.label 必须是字符串：{source}")
        if node["type"] == "page":
            page_id = node.get("pageId")
            if page_id not in page_ids:
                raise DocumentError(f"{where}.pageId 没有对应页面：{page_id}")
        children = node.get("children", [])
        if children is None:
            node["children"] = []
            children = []
        _validate_tree(children, page_ids, source, f"{where}.children", seen)
