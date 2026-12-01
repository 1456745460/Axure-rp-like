"""Read-only views of a project: an outline for planning, a diff for iterations.

``validate`` answers "is this deliverable"; these two answer the two questions an
iteration actually asks: *what is in this prototype* (pages, widgets, actions) and
*what changed between two versions* (widget-level, not a text diff of the JSON).
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Sequence

from cli_anything.prototype_design.core.actions import action_summary
from cli_anything.prototype_design.core.project import list_tree

# 控件级差异比较的字段：几何、内容、外观与交互都要看。
WIDGET_FIELDS = ("type", "name", "x", "y", "width", "height", "zIndex", "props", "style", "action")
PAGE_FIELDS = ("name", "width", "height")


def project_outline(project: dict[str, Any], *, include_widgets: bool = True) -> dict[str, Any]:
    """Page tree plus a widget inventory, so a plan does not need to read the JSON."""
    paths = {
        str(node.get("pageId")): str(node.get("path") or node.get("label") or "")
        for node in list_tree(project)
        if node.get("type") == "page"
    }
    pages: list[dict[str, Any]] = []
    total = 0
    for page in project.get("pages") or []:
        widgets = page.get("widgets") or []
        total += len(widgets)
        counts = Counter(str(widget.get("type") or "") for widget in widgets)
        entry: dict[str, Any] = {
            "id": page.get("id"),
            "name": page.get("name"),
            "path": paths.get(str(page.get("id"))) or str(page.get("name") or ""),
            "width": page.get("width"),
            "height": page.get("height"),
            "widgetCount": len(widgets),
            "types": dict(sorted(counts.items())),
            "current": page.get("id") == project.get("currentPageId"),
        }
        if include_widgets:
            entry["widgets"] = [
                {
                    "id": widget.get("id"),
                    "type": widget.get("type"),
                    "name": widget.get("name"),
                    "x": widget.get("x"),
                    "y": widget.get("y"),
                    "width": widget.get("width"),
                    "height": widget.get("height"),
                    "action": action_summary(widget.get("action")),
                }
                for widget in widgets
            ]
        pages.append(entry)
    return {
        "name": project.get("name"),
        "pageCount": len(pages),
        "widgetCount": total,
        "theme": project.get("theme") or {},
        "defaultStyles": project.get("defaultStyles") or {},
        "pages": pages,
    }


def diff_projects(
    before: dict[str, Any],
    after: dict[str, Any],
    *,
    brief: bool = False,
) -> dict[str, Any]:
    """Widget-level difference between two project documents.

    ``brief`` keeps only the changed field names (a 50-row table prop diff is
    tens of KB); the default carries the before/after values.
    """
    pages_before = {str(page.get("id")): page for page in before.get("pages") or []}
    pages_after = {str(page.get("id")): page for page in after.get("pages") or []}

    pages_added = [_page_ref(page) for page_id, page in pages_after.items() if page_id not in pages_before]
    pages_removed = [_page_ref(page) for page_id, page in pages_before.items() if page_id not in pages_after]
    pages_changed: list[dict[str, Any]] = []
    for page_id, page in pages_after.items():
        old = pages_before.get(page_id)
        if old is None:
            continue
        changes = {
            field: {"before": old.get(field), "after": page.get(field)}
            for field in PAGE_FIELDS
            if old.get(field) != page.get(field)
        }
        if changes:
            pages_changed.append({**_page_ref(page), "changes": _maybe_brief(changes, brief)})

    widgets_added: list[dict[str, Any]] = []
    widgets_removed: list[dict[str, Any]] = []
    widgets_changed: list[dict[str, Any]] = []
    for page_id, page in pages_after.items():
        old_widgets = _widget_map(pages_before.get(page_id))
        new_widgets = _widget_map(page)
        for widget_id, widget in new_widgets.items():
            old = old_widgets.get(widget_id)
            if old is None:
                widgets_added.append(_widget_ref(page, widget))
                continue
            changes = {
                field: {"before": old.get(field), "after": widget.get(field)}
                for field in WIDGET_FIELDS
                if old.get(field) != widget.get(field)
            }
            if changes:
                widgets_changed.append(
                    {**_widget_ref(page, widget), "changes": _maybe_brief(changes, brief)}
                )
        for widget_id, widget in old_widgets.items():
            if widget_id not in new_widgets:
                widgets_removed.append(_widget_ref(pages_before.get(page_id) or page, widget))
    for page_id, page in pages_before.items():
        if page_id in pages_after:
            continue
        for widget in page.get("widgets") or []:
            widgets_removed.append(_widget_ref(page, widget))

    theme = _dict_diff(before.get("theme"), after.get("theme"), brief=brief)
    default_styles = _dict_diff(before.get("defaultStyles"), after.get("defaultStyles"), brief=brief)

    counts = {
        "pagesAdded": len(pages_added),
        "pagesRemoved": len(pages_removed),
        "pagesChanged": len(pages_changed),
        "widgetsAdded": len(widgets_added),
        "widgetsRemoved": len(widgets_removed),
        "widgetsChanged": len(widgets_changed),
    }
    return {
        "same": not any(counts.values()) and not theme["changed"] and not default_styles["changed"],
        "nameChanged": before.get("name") != after.get("name"),
        "counts": counts,
        "pages": {
            "added": pages_added,
            "removed": pages_removed,
            "changed": pages_changed,
        },
        "widgets": {
            "added": widgets_added,
            "removed": widgets_removed,
            "changed": widgets_changed,
        },
        "theme": theme,
        "defaultStyles": default_styles,
        "summary": _diff_summary(counts, theme, default_styles),
    }


def _diff_summary(counts: dict[str, int], theme: dict[str, Any], styles: dict[str, Any]) -> str:
    parts = [
        f"页面 +{counts['pagesAdded']}/-{counts['pagesRemoved']}/改{counts['pagesChanged']}",
        f"控件 +{counts['widgetsAdded']}/-{counts['widgetsRemoved']}/改{counts['widgetsChanged']}",
    ]
    if theme["changed"]:
        parts.append(f"theme 改 {len(theme['changed'])} 项")
    if styles["changed"]:
        parts.append(f"defaultStyles 改 {len(styles['changed'])} 项")
    return "；".join(parts)


def _maybe_brief(changes: dict[str, Any], brief: bool) -> dict[str, Any]:
    return sorted(changes) if brief else changes


def _widget_map(page: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    if not page:
        return {}
    return {
        str(widget.get("id")): widget
        for widget in page.get("widgets") or []
        if widget.get("id") is not None
    }


def _page_ref(page: dict[str, Any]) -> dict[str, Any]:
    return {"pageId": page.get("id"), "pageName": page.get("name")}


def _widget_ref(page: dict[str, Any], widget: dict[str, Any]) -> dict[str, Any]:
    return {
        "pageId": page.get("id"),
        "pageName": page.get("name"),
        "id": widget.get("id"),
        "type": widget.get("type"),
        "name": widget.get("name"),
    }


def _dict_diff(before: Any, after: Any, *, brief: bool) -> dict[str, Any]:
    old = before if isinstance(before, dict) else {}
    new = after if isinstance(after, dict) else {}
    changed: dict[str, Any] = {}
    for key in sorted({*old, *new}):
        if old.get(key) == new.get(key):
            continue
        changed[key] = (
            sorted({*_keys(old.get(key)), *_keys(new.get(key))})
            if brief and isinstance(old.get(key), dict) and isinstance(new.get(key), dict)
            else {"before": old.get(key), "after": new.get(key)}
        )
    return {
        "added": sorted(key for key in new if key not in old),
        "removed": sorted(key for key in old if key not in new),
        "changed": changed,
    }


def _keys(value: Any) -> Sequence[str]:
    return list(value) if isinstance(value, dict) else []
