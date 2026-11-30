"""Read and write the editor's project document.

The on-disk file is exactly the document the editor saves:
``name``, ``tree``, ``pages``, ``currentPageId``. Session state never
lands in this file.
"""

from __future__ import annotations

import json
import os
import secrets
import time
from typing import Any

DOCUMENT_KEYS = ("name", "tree", "pages", "currentPageId")
DEFAULT_PAGE_SIZE = {"width": 1440, "height": 900}
MIN_PAGE_WIDTH = 320
MIN_PAGE_HEIGHT = 240


class DocumentError(Exception):
    """A project file or document mutation failed. Message is for agents."""


def new_id(prefix: str) -> str:
    millis = int(time.time() * 1000)
    return f"{prefix}_{millis:x}_{secrets.token_hex(3)}"


def create_project(name: str = "未命名项目") -> dict[str, Any]:
    page_id = new_id("page")
    page = _page(page_id, "首页")
    return {
        "name": (name or "").strip() or "未命名项目",
        "tree": [_page_node(page)],
        "pages": [page],
        "currentPageId": page_id,
    }


def load_project(path: str) -> dict[str, Any]:
    if not os.path.isfile(path):
        raise DocumentError(f"项目文件不存在：{path}")
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise DocumentError(f"项目文件不是合法 JSON：{path}（{exc}）") from exc
    except OSError as exc:
        raise DocumentError(f"无法读取项目文件：{path}（{exc}）") from exc
    return validate_project(data, path)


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
    if not isinstance(pages, list) or not pages:
        raise DocumentError(f"pages 必须是非空数组：{source}")
    if not isinstance(current, str) or not current:
        raise DocumentError(f"currentPageId 必须是非空字符串：{source}")
    page_ids = []
    for index, page in enumerate(pages):
        page_ids.append(_validate_page(page, source, index))
    if len(page_ids) != len(set(page_ids)):
        raise DocumentError(f"pages 里有重复 id：{source}")
    if current not in page_ids:
        raise DocumentError(f"currentPageId 不在 pages 中：{current}")
    _validate_tree(tree, set(page_ids), source, seen=set())
    return {
        "name": name,
        "tree": tree,
        "pages": pages,
        "currentPageId": current,
    }


def project_info(project: dict[str, Any]) -> dict[str, Any]:
    current = current_page(project)
    return {
        "name": project["name"],
        "pageCount": len(project["pages"]),
        "currentPageId": project["currentPageId"],
        "currentPageName": current["name"] if current else None,
        "pages": list_pages(project),
    }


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


def current_page(project: dict[str, Any]) -> dict[str, Any] | None:
    return find_page(project, project["currentPageId"])


def find_page(project: dict[str, Any], page_id: str) -> dict[str, Any] | None:
    return next((page for page in project["pages"] if page["id"] == page_id), None)


def add_page(project: dict[str, Any], name: str = "新页面", parent_id: str | None = None) -> dict[str, Any]:
    page = _page(new_id("page"), name.strip() or "新页面")
    node = _page_node(page)
    project["pages"].append(page)
    _insert_node(project, node, parent_id)
    project["currentPageId"] = page["id"]
    return {"page": _page_summary(project, page), "node": _node_summary(node)}


def rename_page(project: dict[str, Any], page_id: str, name: str) -> dict[str, Any]:
    page = _require_page(project, page_id)
    label = name.strip()
    if not label:
        raise DocumentError("页面名称不能为空")
    page["name"] = label
    node = find_page_node(project["tree"], page_id)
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


def delete_node(project: dict[str, Any], node_id: str) -> dict[str, Any]:
    node = _require_node(project, node_id)
    page_ids = _collect_page_ids(node)
    removed = _remove_node(project["tree"], node_id)
    if page_ids:
        project["pages"] = [page for page in project["pages"] if page["id"] not in page_ids]
    if not find_page(project, project["currentPageId"]):
        project["currentPageId"] = project["pages"][0]["id"] if project["pages"] else None
    created = None
    if not project["pages"]:
        created = add_page(project, "首页")
    return {"deleted": _node_summary(removed or node), "created": created}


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


def _page(page_id: str, name: str) -> dict[str, Any]:
    return {
        "id": page_id,
        "name": name,
        "width": DEFAULT_PAGE_SIZE["width"],
        "height": DEFAULT_PAGE_SIZE["height"],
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
    if parent and parent.get("type") == "folder":
        parent.setdefault("children", []).append(node)
        return
    project["tree"].append(node)


def _require_page(project: dict[str, Any], page_id: str) -> dict[str, Any]:
    page = find_page(project, page_id)
    if not page:
        raise DocumentError(f"页面不存在：{page_id}")
    return page


def _require_node(project: dict[str, Any], node_id: str) -> dict[str, Any]:
    node = find_node(project["tree"], node_id)
    if not node:
        raise DocumentError(f"目录节点不存在：{node_id}")
    return node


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
