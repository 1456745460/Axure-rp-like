"""Export HTML by calling the editor's buildExportHtml."""

from __future__ import annotations

import os
from typing import Any

from cli_anything.prototype_design.core.project import DocumentError
from cli_anything.prototype_design.utils.node_backend import render_html


def export_html(project: dict[str, Any], output_path: str, *, overwrite: bool = False) -> dict[str, Any]:
    output_path = os.path.abspath(output_path)
    if os.path.exists(output_path) and not overwrite:
        raise DocumentError(f"导出文件已存在，拒绝覆盖：{output_path}。需要覆盖时请加 --overwrite")
    html = render_html(project)
    directory = os.path.dirname(output_path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    data = html.encode("utf-8")
    temporary = f"{output_path}.{os.getpid()}.tmp"
    try:
        with open(temporary, "wb") as handle:
            handle.write(data)
        os.replace(temporary, output_path)
    except OSError as exc:
        raise DocumentError(f"无法写入导出文件：{output_path}（{exc}）") from exc
    finally:
        if os.path.exists(temporary):
            try:
                os.remove(temporary)
            except OSError:
                pass
    return {
        "output": output_path,
        "bytes": len(data),
        "method": "buildExportHtml",
    }
