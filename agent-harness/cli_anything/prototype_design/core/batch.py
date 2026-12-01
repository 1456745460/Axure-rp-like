"""Apply many widget operations in a single document mutation.

One CLI call per widget meant one process spawn per widget, so a 460-widget page
cost ~1000 round trips. A batch turns that into one load, one edit, one save.
"""

from __future__ import annotations

from typing import Any, Callable

from cli_anything.prototype_design.core.actions import parse_action
from cli_anything.prototype_design.core.project import DocumentError
from cli_anything.prototype_design.core.widgets import (
    add_widget,
    clear_widget,
    move_widget,
    order_widget,
    remove_widget,
    resize_widget,
    set_widget,
    upsert_widget,
)

BATCH_OPS = ("add", "upsert", "set", "move", "resize", "remove", "clear", "order")


def apply_batch(
    project: dict[str, Any],
    ops: list[Any],
    defaults_for: Callable[[str], dict[str, Any]],
    *,
    page_id: str | None = None,
    continue_on_error: bool = False,
) -> dict[str, Any]:
    """Run ops in order. Each op is ``{"op": ..., ...}``; ``upsert`` is the default."""
    if not isinstance(ops, list):
        raise DocumentError("批量操作必须是数组")
    results: list[dict[str, Any]] = []
    warnings: list[str] = []
    failed = 0
    for index, op in enumerate(ops):
        if not isinstance(op, dict):
            raise DocumentError(f"ops[{index}] 必须是对象")
        kind = str(op.get("op") or "upsert")
        if kind not in BATCH_OPS:
            raise DocumentError(f"ops[{index}] 的 op 只能是 {'、'.join(BATCH_OPS)}，收到 {kind}")
        try:
            result = _apply_one(project, op, kind, defaults_for, page_id, warnings)
            results.append({"index": index, "op": kind, "ok": True, "widget": result})
        except DocumentError as exc:
            failed += 1
            results.append({"index": index, "op": kind, "ok": False, "error": str(exc)})
            if not continue_on_error:
                raise DocumentError(f"ops[{index}]（{kind}）失败：{exc}") from exc
    return {"applied": len(results) - failed, "failed": failed, "results": results, "warnings": warnings}


def _apply_one(project, op, kind, defaults_for, page_id, warnings) -> dict[str, Any]:
    if kind in {"add", "upsert"}:
        widget_type = op.get("type")
        if not widget_type:
            raise DocumentError(f"{kind} 需要 type")
        defaults = defaults_for(str(widget_type))
        action = parse_action(op.get("action")) if op.get("action") not in (None, "") else None
        if kind == "add":
            return add_widget(
                project,
                defaults,
                op.get("x", 0),
                op.get("y", 0),
                centered=bool(op.get("centered")),
                props=op.get("props"),
                style=op.get("style"),
                action=action,
                page_id=page_id,
                width=op.get("width"),
                height=op.get("height"),
                widget_id=op.get("id"),
                warnings=warnings,
            )
        widget_id = op.get("id")
        if not widget_id:
            raise DocumentError("upsert 需要 id")
        return upsert_widget(
            project,
            defaults,
            str(widget_id),
            op.get("x", 0),
            op.get("y", 0),
            props=op.get("props"),
            style=op.get("style"),
            action=action,
            replace=bool(op.get("replace")),
            width=op.get("width"),
            height=op.get("height"),
            page_id=page_id,
            warnings=warnings,
        )
    if kind == "set":
        _require(op, "id", kind)
        kwargs: dict[str, Any] = {}
        if "action" in op:
            kwargs["action"] = parse_action(op.get("action")) if op.get("action") else None
        return set_widget(
            project,
            str(op["id"]),
            name=op.get("name"),
            props=op.get("props"),
            style=op.get("style"),
            page_id=page_id,
            warnings=warnings,
            **kwargs,
        )
    if kind == "move":
        _require(op, "id", kind)
        _require(op, "x", kind)
        _require(op, "y", kind)
        return move_widget(project, str(op["id"]), op["x"], op["y"], page_id=page_id)
    if kind == "resize":
        _require(op, "id", kind)
        _require(op, "width", kind)
        _require(op, "height", kind)
        return resize_widget(project, str(op["id"]), op["width"], op["height"], page_id=page_id)
    if kind == "clear":
        _require(op, "id", kind)
        return clear_widget(
            project,
            str(op["id"]),
            props=bool(op.get("props", True)),
            style=bool(op.get("style", True)),
            action=bool(op.get("action", False)),
            page_id=page_id,
        )
    if kind == "order":
        _require(op, "id", kind)
        return order_widget(
            project,
            str(op["id"]),
            mode=op.get("mode") or ("front" if op.get("front") else None),
            z=op.get("z"),
            page_id=page_id,
        )
    _require(op, "id", kind)
    return remove_widget(project, str(op["id"]), page_id=page_id)


def _require(op: dict[str, Any], key: str, kind: str) -> None:
    if key not in op:
        raise DocumentError(f"{kind} 需要 {key}")
