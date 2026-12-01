"""Click actions: make an exported prototype actually navigable.

The document stores a small ``action`` object on the widget; the exporter turns
it into ``data-action`` attributes and a delegated click handler. ``goto`` and
``back`` navigate pages, ``toggle`` shows/hides another widget, ``url`` opens a
link.
"""

from __future__ import annotations

import json
from typing import Any

from cli_anything.prototype_design.core.project import DocumentError

ACTION_TYPES = ("goto", "toggle", "back", "url")


def parse_action(spec: str | None) -> dict[str, Any] | None:
    """Parse ``goto:PAGE_ID`` / ``toggle:WIDGET_ID`` / ``back`` / ``url:https://…`` / JSON."""
    if spec is None:
        return None
    text = str(spec).strip()
    if not text or text.lower() in {"none", "null", "-"}:
        return None
    if text.startswith("{"):
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise DocumentError(f"--action 的 JSON 不合法：{exc}") from exc
        if not isinstance(data, dict):
            raise DocumentError("--action 的 JSON 必须是对象，例如 {\"type\":\"goto\",\"targetId\":\"page_1\"}")
        return _normalize(data.get("type"), data.get("targetId") or data.get("target"), data.get("url"))
    if ":" in text:
        kind, target = text.split(":", 1)
        return _normalize(kind, target.strip(), None)
    return _normalize(text, None, None)


def validate_action(project: dict[str, Any], action: dict[str, Any] | None) -> dict[str, Any] | None:
    """Fail fast when a goto/toggle points at something that does not exist."""
    if not action:
        return action
    kind = action["type"]
    target = action.get("targetId")
    if kind == "goto":
        if not target:
            raise DocumentError("goto 动作需要目标页面 id，例如 --action goto:page_xxx")
        if not any(page["id"] == target for page in project["pages"]):
            raise DocumentError(f"goto 目标页面不存在：{target}。用 page list 查看页面 id")
    elif kind == "toggle":
        if not target:
            raise DocumentError("toggle 动作需要目标控件 id，例如 --action toggle:w_xxx")
        if not _find_widget(project, target):
            raise DocumentError(f"toggle 目标控件不存在：{target}")
    elif kind == "url":
        if not action.get("url"):
            raise DocumentError("url 动作需要链接，例如 --action url:https://example.com")
    return action


def action_summary(action: dict[str, Any] | None) -> dict[str, Any] | None:
    if not action:
        return None
    return {key: action[key] for key in ("type", "targetId", "url") if action.get(key)}


def dangling_actions(project: dict[str, Any]) -> list[dict[str, Any]]:
    """Find ``goto``/``toggle`` actions whose target no longer exists.

    Deleting a page (or a widget) leaves the rest of the document pointing at a
    hole: the exported prototype still renders the button, but clicking it does
    nothing. ``delete_page`` / ``delete_node`` use this to clean up, and
    ``validate`` reports the leftovers as ``dangling_action``.
    """
    page_ids = {page.get("id") for page in project.get("pages") or []}
    widget_ids = {
        widget.get("id")
        for page in project.get("pages") or []
        for widget in page.get("widgets") or []
    }
    rows: list[dict[str, Any]] = []
    for page in project.get("pages") or []:
        for widget in page.get("widgets") or []:
            action = widget.get("action")
            if not isinstance(action, dict):
                continue
            kind = action.get("type")
            target = action.get("targetId")
            broken = (kind == "goto" and target not in page_ids) or (
                kind == "toggle" and target not in widget_ids
            )
            if not broken:
                continue
            rows.append(
                {
                    "pageId": page.get("id"),
                    "pageName": page.get("name"),
                    "widgetId": widget.get("id"),
                    "type": kind,
                    "targetId": target,
                }
            )
    return rows


def _normalize(kind: Any, target: Any, url: Any) -> dict[str, Any]:
    name = str(kind or "").strip().lower()
    if name not in ACTION_TYPES:
        raise DocumentError(f"action.type 只能是 {'、'.join(ACTION_TYPES)}，收到：{kind}")
    if name == "back":
        return {"type": "back"}
    target = str(target).strip() if target is not None else None
    if name == "url":
        link = str(url or target or "").strip()
        if not link:
            raise DocumentError("url 动作需要链接，例如 --action url:https://example.com")
        return {"type": "url", "url": link}
    if not target:
        raise DocumentError(f"{name} 动作需要目标，例如 --action {name}:<id>")
    return {"type": name, "targetId": target}


def _find_widget(project: dict[str, Any], widget_id: str) -> dict[str, Any] | None:
    for page in project["pages"]:
        for widget in page.get("widgets") or []:
            if widget.get("id") == widget_id:
                return widget
    return None
