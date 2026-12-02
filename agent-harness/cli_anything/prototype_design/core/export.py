"""Export HTML, and PNG bundles rendered from the same HTML."""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import zipfile
from collections.abc import Sequence
from typing import Any

from cli_anything.prototype_design.core.project import DocumentError, find_page, resolve_page_id
from cli_anything.prototype_design.utils import browser as browser_tools
from cli_anything.prototype_design.utils.node_backend import render_html

_UNSAFE_NAME = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def export_html(
    project: dict[str, Any],
    output_path: str,
    *,
    overwrite: bool = False,
    options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    output_path = os.path.abspath(output_path)
    if os.path.exists(output_path) and not overwrite:
        raise DocumentError(f"导出文件已存在，拒绝覆盖：{output_path}。需要覆盖时请加 --overwrite")
    html = render_html(project, options)
    _write_text(output_path, html)
    return {
        "output": output_path,
        "bytes": len(html.encode("utf-8")),
        "method": "buildExportHtml",
        "options": options or {},
    }


def export_png_zip(
    project: dict[str, Any],
    output_path: str,
    *,
    overwrite: bool = False,
    browser: str | None = None,
    scale: float = 1,
    timeout: float = 60,
    options: dict[str, Any] | None = None,
    only: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Render every page to PNG and pack a page-tree-shaped zip.

    The archive mirrors the prototype's folder tree: each folder node becomes a
    directory, each page a subdirectory holding ``index.html`` and a same-named
    PNG. The archive root also carries the multi-page ``index.html`` and a
    ``manifest.json`` describing every page.

    ``only`` limits the bundle to the given page ids (repeats and ``a,b`` lists
    are accepted): the per-page files, the root ``index.html``, its tree and
    ``manifest.pages`` all shrink to the selection, so re-shooting the two pages
    you touched costs two Chrome runs instead of twenty. An id that matches no
    page is a ``DocumentError`` — a silent full export would hide the typo.
    """
    output_path = os.path.abspath(output_path)
    if os.path.exists(output_path) and not overwrite:
        raise DocumentError(f"导出文件已存在，拒绝覆盖：{output_path}。需要覆盖时请加 --overwrite")
    if not project.get("pages"):
        raise DocumentError("项目没有页面，无法导出 PNG")
    selected = select_pages(project, only)
    engine = browser_tools.find_browser(browser)
    base_options = options or {}
    workdir = tempfile.mkdtemp(prefix="prototype-png-")
    entries: list[dict[str, Any]] = []
    try:
        index_html = render_html(filtered_project(project, selected), base_options)
        index_path = os.path.join(workdir, "index.html")
        _write_text(index_path, index_html)
        records: list[dict[str, Any]] = []
        for relative_dir, page in selected_entries(project, selected):
            folder = os.path.join(workdir, "pages", *relative_dir.split("/"))
            os.makedirs(folder, exist_ok=True)
            page_project = {
                "name": f"{project.get('name') or '原型'} · {page['name']}",
                "tree": [],
                "pages": [page],
                "currentPageId": page["id"],
            }
            # 项目级 CSS 必须跟着每一页的单页 HTML 走，否则 PNG 与原型的字体/表格样式不一致。
            if isinstance(project.get("customCss"), str) and project["customCss"].strip():
                page_project["customCss"] = project["customCss"]
            html = render_html(page_project, {"bare": True})
            html_path = os.path.join(folder, "index.html")
            _write_text(html_path, html)
            # PNG 与目录同名，重名页面得到「首页-2/首页-2.png」而不是「首页-2/首页.png」。
            png_name = f"{os.path.basename(relative_dir)}.png"
            png_path = os.path.join(folder, png_name)
            browser_tools.screenshot(
                engine,
                html_path,
                png_path,
                int(page.get("width") or 1440),
                int(page.get("height") or 900),
                scale=scale,
                timeout=timeout,
            )
            record = {
                "pageId": str(page["id"]),
                "pageName": str(page.get("name") or ""),
                "directory": f"pages/{relative_dir}",
                "png": f"pages/{relative_dir}/{png_name}",
                "html": f"pages/{relative_dir}/index.html",
                "width": int(page.get("width") or 1440),
                "height": int(page.get("height") or 900),
            }
            records.append(record)
            entries.append(
                {
                    **record,
                    "files": [
                        (f"pages/{relative_dir}/index.html", html_path),
                        (f"pages/{relative_dir}/{png_name}", png_path),
                    ],
                }
            )
        manifest = {
            "project": project.get("name"),
            "generatedBy": "cli-anything-prototype-design",
            "scale": scale,
            "engine": engine,
            "index": "index.html",
            "pages": records,
        }
        if only:
            manifest["only"] = [str(page.get("id")) for page in selected]
        manifest_path = os.path.join(workdir, "manifest.json")
        _write_text(manifest_path, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
        _write_zip(output_path, index_path, manifest_path, entries)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    result: dict[str, Any] = {
        "output": output_path,
        "bytes": os.path.getsize(output_path),
        "format": "png-zip",
        "engine": engine,
        "scale": scale,
        "pages": [
            {key: entry[key] for key in ("pageId", "pageName", "directory", "png", "html")} for entry in entries
        ],
        "manifest": "manifest.json",
        "index": "index.html",
    }
    if only:
        result["only"] = [str(page.get("id")) for page in selected]
    return result


def export_png_page(
    project: dict[str, Any],
    page: str,
    output_path: str,
    *,
    overwrite: bool = False,
    browser: str | None = None,
    scale: float = 1,
    timeout: float = 60,
) -> dict[str, Any]:
    """Screenshot one page straight to a PNG — no zip, one browser process.

    ``export png --only`` still builds the whole bundle (index.html, per-page
    html, manifest) and starts a browser per page; iterating on a single page
    only needs the pixels.
    """
    output_path = os.path.abspath(output_path)
    if os.path.isdir(output_path):
        raise DocumentError(f"输出路径是目录，单页截图需要 .png 文件路径：{output_path}")
    if os.path.exists(output_path) and not overwrite:
        raise DocumentError(f"导出文件已存在，拒绝覆盖：{output_path}。需要覆盖时请加 --overwrite")
    target = find_page(project, resolve_page_id(project, page))
    if not target:
        raise DocumentError(f"页面不存在：{page}")
    engine = browser_tools.find_browser(browser)
    single: dict[str, Any] = {
        "name": f"{project.get('name') or '原型'} · {target.get('name') or ''}",
        "tree": [],
        "pages": [target],
        "currentPageId": target["id"],
    }
    if isinstance(project.get("theme"), dict):
        single["theme"] = project["theme"]
    if isinstance(project.get("defaultStyles"), dict):
        single["defaultStyles"] = project["defaultStyles"]
    if isinstance(project.get("customCss"), str) and project["customCss"].strip():
        single["customCss"] = project["customCss"]
    html = render_html(single, {"bare": True})
    workdir = tempfile.mkdtemp(prefix="prototype-page-png-")
    try:
        html_path = os.path.join(workdir, "index.html")
        _write_text(html_path, html)
        directory = os.path.dirname(output_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        browser_tools.screenshot(
            engine,
            html_path,
            output_path,
            int(target.get("width") or 1440),
            int(target.get("height") or 900),
            scale=scale,
            timeout=timeout,
        )
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    return {
        "output": output_path,
        "bytes": os.path.getsize(output_path),
        "format": "png",
        "engine": engine,
        "scale": scale,
        "pageId": str(target["id"]),
        "pageName": str(target.get("name") or ""),
        "width": int(target.get("width") or 1440),
        "height": int(target.get("height") or 900),
    }


def select_pages(project: dict[str, Any], only: Sequence[str] | None = None) -> list[dict[str, Any]]:
    """Project pages, narrowed to ``only`` (repeatable / comma separated ids)."""
    pages = [page for page in project.get("pages") or []]
    if not only:
        return pages
    wanted: list[str] = []
    for raw in only:
        for piece in str(raw).split(","):
            piece = piece.strip()
            if piece and piece not in wanted:
                wanted.append(piece)
    if not wanted:
        raise DocumentError("--only 需要至少一个页面 id")
    known = {str(page.get("id")) for page in pages}
    missing = [page_id for page_id in wanted if page_id not in known]
    if missing:
        raise DocumentError(f"页面不存在：{'、'.join(missing)}")
    selected = {page_id for page_id in wanted}
    return [page for page in pages if str(page.get("id")) in selected]


def filtered_project(project: dict[str, Any], pages: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Same document with ``pages``/``tree``/``currentPageId`` narrowed to the export."""
    all_pages = project.get("pages") or []
    if len(pages) == len(all_pages):
        return project
    ids = {str(page.get("id")) for page in pages}
    current = project.get("currentPageId")
    current = current if str(current) in ids else (pages[0]["id"] if pages else None)
    return {
        **project,
        "pages": list(pages),
        "tree": _filter_tree(project.get("tree") or [], ids),
        "currentPageId": current,
    }


def selected_entries(
    project: dict[str, Any], pages: Sequence[dict[str, Any]] | None = None
) -> list[tuple[str, dict[str, Any]]]:
    """``page_entries`` restricted to ``pages`` so zip paths keep the folder shape."""
    entries = page_entries(project)
    if pages is None:
        return entries
    ids = {str(page.get("id")) for page in pages}
    return [(path, page) for path, page in entries if str(page.get("id")) in ids]


def _filter_tree(nodes: list[dict[str, Any]], wanted: set[str]) -> list[dict[str, Any]]:
    kept: list[dict[str, Any]] = []
    for node in nodes:
        if node.get("type") == "folder":
            children = _filter_tree(node.get("children") or [], wanted)
            if children:
                kept.append({**node, "children": children})
            continue
        if str(node.get("pageId")) in wanted:
            kept.append(node)
    return kept


def page_entries(project: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Map pages to tree-shaped directories: ``项目集/首页``, ``服务器/服务器管理``."""
    pages = {page["id"]: page for page in project.get("pages") or []}
    entries: list[tuple[str, dict[str, Any]]] = []
    visited: set[str] = set()
    root_used: set[str] = set()

    def walk(nodes: list[dict[str, Any]], prefix: str, used: set[str]) -> None:
        for node in nodes:
            if node.get("type") == "folder":
                name = _unique(_safe_name(node.get("label"), "folder"), used)
                walk(node.get("children") or [], f"{prefix}/{name}" if prefix else name, set())
                continue
            page = pages.get(node.get("pageId"))
            if not page:
                continue
            visited.add(page["id"])
            name = _unique(_safe_name(page.get("name"), "page"), used)
            entries.append((f"{prefix}/{name}" if prefix else name, page))

    walk(project.get("tree") or [], "", root_used)
    for page in project.get("pages") or []:
        if page["id"] in visited:
            continue
        name = _unique(_safe_name(page.get("name"), "page"), root_used)
        entries.append((name, page))
    return entries


def _safe_name(name: Any, fallback: str) -> str:
    text = _UNSAFE_NAME.sub("_", str(name or "")).strip().strip(".")
    text = re.sub(r"\s+", " ", text)
    return text or fallback


def _unique(name: str, used: set[str]) -> str:
    candidate = name
    index = 2
    while candidate.lower() in used:
        candidate = f"{name}-{index}"
        index += 1
    used.add(candidate.lower())
    return candidate


def _write_text(path: str, content: str) -> None:
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)


def _write_zip(
    output_path: str,
    index_path: str,
    manifest_path: str,
    entries: list[dict[str, Any]],
) -> None:
    directory = os.path.dirname(output_path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    temporary = f"{output_path}.{os.getpid()}.tmp"
    try:
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.write(index_path, "index.html")
            archive.write(manifest_path, "manifest.json")
            for entry in entries:
                for arcname, path in entry["files"]:
                    archive.write(path, arcname)
        os.replace(temporary, output_path)
    except OSError as exc:
        raise DocumentError(f"无法写入导出压缩包：{output_path}（{exc}）") from exc
    finally:
        if os.path.exists(temporary):
            try:
                os.remove(temporary)
            except OSError:
                pass
