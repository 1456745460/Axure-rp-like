"""Apply many widget operations in a single document mutation.

One CLI call per widget meant one process spawn per widget, so a 460-widget page
cost ~1000 round trips. A batch turns that into one load, one edit, one save.
"""

from __future__ import annotations

from typing import Any, Callable, Sequence

from cli_anything.prototype_design.core.actions import parse_action
from cli_anything.prototype_design.core.project import DocumentError, require_page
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
# 单条 op 可以用这些键指定目标页（默认用 --page / 当前页）。
PAGE_KEYS = ("page", "pageId", "page_id")


def apply_batch(
    project: dict[str, Any],
    ops: list[Any],
    defaults_for: Callable[[str], dict[str, Any]],
    *,
    page_id: str | None = None,
    continue_on_error: bool = False,
    prune: Sequence[str] | str | None = None,
    quiet: bool = False,
) -> dict[str, Any]:
    """Run ops in order. Each op is ``{"op": ..., ...}``; ``upsert`` is the default.

    ``prune`` deletes widgets from the page whose id starts with one of the given
    prefixes but that this batch neither added nor upserted — the "I replaced 8
    texts with one table, drop the leftovers" case. ``quiet`` trims each result to
    ``{index, op, id, ok}`` so a 47-op run does not dump 40KB of props.

    A single op may carry ``page`` (page id or name) to target another page than
    ``--page``, so a 6-page build is one process instead of six.
    """
    if not isinstance(ops, list):
        raise DocumentError("批量操作必须是数组")
    results: list[dict[str, Any]] = []
    warnings: list[str] = []
    failed = 0
    touched: set[str] = set()
    for index, op in enumerate(ops):
        if not isinstance(op, dict):
            raise DocumentError(f"ops[{index}] 必须是对象")
        kind = str(op.get("op") or "upsert")
        if kind not in BATCH_OPS:
            raise DocumentError(f"ops[{index}] 的 op 只能是 {'、'.join(BATCH_OPS)}，收到 {kind}")
        try:
            result = _apply_one(project, op, kind, defaults_for, page_id, warnings)
        except DocumentError as exc:
            failed += 1
            results.append(_failure(index, kind, op, exc))
            if not continue_on_error:
                raise DocumentError(f"{_op_ref(index, kind, op)}失败：{exc}") from exc
            continue
        except Exception as exc:  # noqa: BLE001 - 任何异常都不能漏成 Python 栈
            # 参数类型错误（例如 height 传了字符串）以前会直接抛出 ValueError，
            # 既没有 ops[i] 索引也不是 {"ok": false}，脚本根本定位不到哪一条写错。
            wrapped = DocumentError(f"{type(exc).__name__}: {exc}")
            failed += 1
            results.append(_failure(index, kind, op, wrapped))
            if not continue_on_error:
                raise DocumentError(f"{_op_ref(index, kind, op)}失败：{wrapped}") from exc
            continue
        if kind in {"add", "upsert"} and isinstance(result, dict) and result.get("id"):
            touched.add(str(result["id"]))
        results.append(_success(index, kind, op, result, quiet))
    pruned = _prune(project, page_id, prune, touched) if prune else []
    return {
        "applied": len(results) - failed,
        "failed": failed,
        "results": results,
        "warnings": warnings,
        "pruned": pruned,
    }


def _success(index: int, kind: str, op: dict[str, Any], result: Any, quiet: bool) -> dict[str, Any]:
    if not quiet:
        return {"index": index, "op": kind, "ok": True, "widget": result}
    widget_id = result.get("id") if isinstance(result, dict) else None
    return {"index": index, "op": kind, "id": op.get("id") or widget_id, "ok": True}


def _op_ref(index: int, kind: str, op: dict[str, Any]) -> str:
    """``ops[3]（upsert tbl_x）`` — the pointer an agent needs to fix the op."""
    widget_id = str(op.get("id") or "").strip()
    label = f"{kind} {widget_id}" if widget_id else kind
    return f"ops[{index}]（{label}）"


def _op_page(op: dict[str, Any]) -> str | None:
    for key in PAGE_KEYS:
        value = op.get(key)
        if value not in (None, ""):
            return str(value)
    return None


def _failure(index: int, kind: str, op: dict[str, Any], exc: DocumentError) -> dict[str, Any]:
    entry: dict[str, Any] = {"index": index, "op": kind, "id": op.get("id")}
    entry.update({"ok": False, "error": str(exc)})
    return entry


def _apply_one(project, op, kind, defaults_for, page_id, warnings) -> dict[str, Any]:
    # 单条 op 可以自带 page，一个批次就能写完整套 6 页。
    page_id = _op_page(op) or page_id
    if kind in {"add", "upsert"}:
        widget_type = op.get("type")
        if not widget_type:
            raise DocumentError(f"{kind} 需要 type")
        defaults = defaults_for(str(widget_type))
        action = parse_action(op.get("action")) if op.get("action") not in (None, "") else None
        auto_height = bool(op.get("autoHeight", op.get("auto_height")))
        if kind == "add":
            return add_widget(
                project,
                defaults,
                op.get("x"),
                op.get("y"),
                centered=bool(op.get("centered")),
                props=op.get("props"),
                style=op.get("style"),
                action=action,
                page_id=page_id,
                width=op.get("width"),
                height=op.get("height"),
                widget_id=op.get("id"),
                warnings=warnings,
                auto_height=auto_height,
            )
        widget_id = op.get("id")
        if not widget_id:
            raise DocumentError("upsert 需要 id")
        return upsert_widget(
            project,
            defaults,
            str(widget_id),
            op.get("x"),
            op.get("y"),
            props=op.get("props"),
            style=op.get("style"),
            action=action,
            replace=bool(op.get("replace")),
            width=op.get("width"),
            height=op.get("height"),
            page_id=page_id,
            warnings=warnings,
            auto_height=auto_height,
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


def _prune(
    project: dict[str, Any],
    page_id: str | None,
    prefixes: Sequence[str] | str,
    touched: set[str],
) -> list[str]:
    """Delete same-prefix leftovers this batch never wrote; return the removed ids."""
    wanted = _prefixes(prefixes)
    if not wanted:
        return []
    page = _target_page(project, page_id)
    kept: list[dict[str, Any]] = []
    pruned: list[str] = []
    for widget in page.get("widgets") or []:
        widget_id = str(widget.get("id") or "")
        if widget_id not in touched and any(widget_id.startswith(prefix) for prefix in wanted):
            pruned.append(widget_id)
            continue
        kept.append(widget)
    page["widgets"] = kept
    return pruned


def _prefixes(prefixes: Sequence[str] | str) -> list[str]:
    if isinstance(prefixes, str):
        parts = [prefixes]
    else:
        parts = [str(item) for item in prefixes]
    wanted: list[str] = []
    for part in parts:
        for piece in str(part).split(","):
            piece = piece.strip()
            if piece and piece not in wanted:
                wanted.append(piece)
    return wanted


def _target_page(project: dict[str, Any], page_id: str | None) -> dict[str, Any]:
    return require_page(project, page_id)


def _require(op: dict[str, Any], key: str, kind: str) -> None:
    if key not in op:
        raise DocumentError(f"{kind} 需要 {key}")
