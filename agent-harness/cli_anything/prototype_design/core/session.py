"""Undo stacks live beside the CLI, never in the project JSON."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any, Callable, TypeVar

from cli_anything.prototype_design.core.project import (
    DOCUMENT_KEYS,
    OPTIONAL_DOCUMENT_KEYS,
    DocumentError,
    derived_json_path,
    load_project_with_kind,
    save_project,
    validate_project,
)

MAX_HISTORY = 60
T = TypeVar("T")


def session_root() -> Path:
    override = os.environ.get("CLI_ANYTHING_SESSION_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    return Path.home() / ".cli-anything" / "prototype-design" / "sessions"


def session_file_for(project_path: str) -> Path:
    digest = hashlib.sha256(os.path.abspath(project_path).encode("utf-8")).hexdigest()[:16]
    return session_root() / f"{digest}.json"


def pointer_file() -> Path:
    """The project this machine last created/opened, so one-shot commands share it.

    Every CLI call is a separate process: the undo history file is keyed by
    project path, but nothing remembered *which* path was current, so
    ``project new`` in one call left the next call with no open project.
    """
    return session_root() / "current.json"


def _locked_save_json(path, data, **dump_kwargs) -> None:
    """Atomically write JSON with exclusive file locking."""
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    try:
        f = open(path, "r+")
    except FileNotFoundError:
        f = open(path, "w")
    with f:
        locked = False
        try:
            import fcntl

            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
            locked = True
        except (ImportError, OSError):
            pass
        try:
            f.seek(0)
            f.truncate()
            json.dump(data, f, **dump_kwargs)
            f.flush()
        finally:
            if locked:
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)


class Session:
    def __init__(self) -> None:
        self.project: dict[str, Any] | None = None
        self.project_path: str | None = None
        self.source_path: str | None = None
        self._past: list[dict[str, Any]] = []
        self._future: list[dict[str, Any]] = []
        self._modified = False
        self.last_error: str | None = None

    def has_project(self) -> bool:
        return self.project is not None

    def require_project(self) -> dict[str, Any]:
        if self.project is None:
            raise DocumentError("没有打开的项目。用 --project 指定文件，或先执行 project new / project open")
        return self.project

    def snapshot(self) -> dict[str, Any]:
        project = self.require_project()
        # theme 等可选顶层字段也要进撤销快照，否则 set_theme 后 undo 会丢令牌。
        keys = [*DOCUMENT_KEYS, *OPTIONAL_DOCUMENT_KEYS]
        return copy.deepcopy({key: project[key] for key in keys if key in project})

    def set_project(
        self,
        project: dict[str, Any],
        path: str,
        *,
        reset_history: bool = False,
        remember: bool = True,
    ) -> None:
        self.project = validate_project(project, path)
        self.project_path = os.path.abspath(path)
        self.source_path = None
        self._modified = False
        self.last_error = None
        if reset_history:
            self._past = []
            self._future = []
        else:
            self._load_history()
        if remember:
            self._remember()

    def open_path(self, path: str, *, remember: bool = True) -> dict[str, Any]:
        project, is_html = load_project_with_kind(path)
        # 导出 HTML 只作为读取来源：写回同目录的 .json，绝不覆盖 HTML 本身。
        target = derived_json_path(path) if is_html else path
        self.set_project(project, target, remember=remember)
        self.source_path = os.path.abspath(path) if is_html else None
        return project

    def open_last(self) -> bool:
        """Re-open the project remembered by the previous process (silently).

        A stale pointer (file moved/deleted/corrupted) must never break a command
        that was going to pass ``--project`` anyway, so every failure is swallowed
        into ``last_error`` and reported by ``status``.
        """
        remembered = last_project_path()
        if not remembered:
            return False
        try:
            self.open_path(remembered, remember=False)
        except DocumentError as exc:
            self.last_error = f"上次打开的项目无法恢复（{remembered}）：{exc}"
            return False
        return True

    def _remember(self) -> None:
        if not self.project_path:
            return
        try:
            _locked_save_json(
                str(pointer_file()),
                {"projectPath": self.project_path, "updatedAt": int(time.time())},
                ensure_ascii=False,
                indent=2,
            )
        except OSError:
            # 会话指针是便利设施：写不了也不该让命令失败。
            pass

    def mutate(self, fn: Callable[[dict[str, Any]], T]) -> T:
        project = self.require_project()
        before = self.snapshot()
        result = fn(project)
        self.project = validate_project(project, self.project_path or "<memory>")
        if before != self.snapshot():
            self._past.append(before)
            if len(self._past) > MAX_HISTORY:
                self._past.pop(0)
            self._future = []
            self._modified = True
        return result

    def undo(self) -> dict[str, Any]:
        self.require_project()
        if not self._past:
            raise DocumentError("没有可撤销的操作")
        self._future.append(self.snapshot())
        self.project = self._past.pop()
        self._modified = True
        return {"canUndo": bool(self._past), "canRedo": True}

    def redo(self) -> dict[str, Any]:
        self.require_project()
        if not self._future:
            raise DocumentError("没有可重做的操作")
        self._past.append(self.snapshot())
        if len(self._past) > MAX_HISTORY:
            self._past.pop(0)
        self.project = self._future.pop()
        self._modified = True
        return {"canUndo": True, "canRedo": bool(self._future)}

    def save_session(self) -> str:
        if not self.project_path:
            raise DocumentError("没有项目路径可保存")
        save_project(self.project_path, self.require_project(), overwrite=True)
        self._save_history()
        self._modified = False
        return self.project_path

    def status(self) -> dict[str, Any]:
        if not self.has_project():
            return {
                "open": False,
                "projectPath": None,
                "modified": False,
                "canUndo": False,
                "canRedo": False,
                "rememberedProject": last_project_path(),
                "sessionWarning": self.last_error,
            }
        from cli_anything.prototype_design.core.project import project_info

        info = project_info(self.project)
        return {
            "open": True,
            "projectPath": self.project_path,
            "sourcePath": self.source_path,
            "modified": self._modified,
            "canUndo": bool(self._past),
            "canRedo": bool(self._future),
            **info,
        }

    def _load_history(self) -> None:
        self._past = []
        self._future = []
        if not self.project_path:
            return
        path = session_file_for(self.project_path)
        if not path.is_file():
            return
        try:
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(data, dict):
            return
        self._past = [item for item in data.get("past") or [] if isinstance(item, dict)][-MAX_HISTORY:]
        self._future = [item for item in data.get("future") or [] if isinstance(item, dict)]

    def _save_history(self) -> None:
        if not self.project_path:
            return
        path = session_file_for(self.project_path)
        _locked_save_json(
            str(path),
            {
                "projectPath": self.project_path,
                "past": self._past,
                "future": self._future,
            },
            ensure_ascii=False,
            indent=2,
        )


def last_project_path() -> str | None:
    """The remembered project path, or ``None`` when there is no usable pointer."""
    path = pointer_file()
    if not path.is_file():
        return None
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    remembered = str(data.get("projectPath") or "").strip()
    if not remembered or not os.path.isfile(remembered):
        return None
    return remembered


_SESSION: Session | None = None
_repl_mode = False


def get_session() -> Session:
    global _SESSION
    if _SESSION is None:
        _SESSION = Session()
    return _SESSION


def reset_session() -> Session:
    global _SESSION, _repl_mode
    _SESSION = Session()
    _repl_mode = False
    return _SESSION


def set_repl_mode(value: bool) -> None:
    global _repl_mode
    _repl_mode = value


def in_repl() -> bool:
    return _repl_mode
