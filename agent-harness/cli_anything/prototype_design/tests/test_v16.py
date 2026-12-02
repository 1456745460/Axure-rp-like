"""v1.6：表格内容盒契约、多目标动作、项目级 CSS、批量锚点与截图。

这些用例守住的是“看起来没问题、导出却溢出/失效”的那类边界：
表格边框与表头高度、操作列文案宽度、toggle 多目标、customCss 保留。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from cli_anything.prototype_design.core.validate import (
    _table_column_widths,
    style_inset,
    table_cell_padding_y,
    table_header_height,
    table_required_height,
)


def test_style_inset_reads_border_and_padding():
    assert style_inset(None) == (0.0, 0.0)
    assert style_inset({"border": "1px solid #e5e7eb"}) == (2.0, 2.0)
    assert style_inset({"padding": "4px 10px"}) == (20.0, 8.0)
    assert style_inset({"border": "2px solid #ddd", "padding": 6}) == (16.0, 16.0)
    assert style_inset({"boxSizing": "content-box", "border": "1px solid #ddd"}) == (0.0, 0.0)


def test_table_header_height_follows_cell_padding():
    assert table_header_height({}) == 36  # 8*2 + 13*1.5 = 35.5 → 36
    assert table_header_height({"headerHeight": 34, "cellPadding": 12}) == 44
    assert table_header_height({"headerHeight": 48, "cellPadding": 12}) == 48
    assert table_header_height({}, {"fontSize": 16}) == 40
    assert table_cell_padding_y({"cellPadding": "8px 12px"}) == 8
    assert table_cell_padding_y({"cellPadding": "6px 12px 10px 14px"}) == 8


def test_table_required_height_adds_inset_and_real_header():
    props = {"rows": [["1"], ["2"]], "headerHeight": 34, "rowHeight": 40, "cellPadding": 12}
    assert table_required_height(props) == 44 + 2 * 40 + 2
    assert table_required_height(props, {"border": "1px solid #ddd"}) == 44 + 2 * 40 + 2 + 2


def test_table_column_widths_subtract_border():
    widget = {
        "width": 400,
        "style": {"border": "1px solid #ddd"},
        "props": {"columns": ["a", "b"], "columnWidths": [100, 100], "columnWidthMode": "px"},
    }
    widths = _table_column_widths(widget)
    assert widths == [100, 298]
    assert sum(widths) == 398
