"""HTML 容器控件：CLI 只存原文，渲染与净化交给 buildExportHtml。"""

from __future__ import annotations

from cli_anything.prototype_design.core.export import export_html
from cli_anything.prototype_design.core.project import create_project
from cli_anything.prototype_design.core.validate import validate_design
from cli_anything.prototype_design.core.widgets import add_widget
from cli_anything.prototype_design.utils.node_backend import widget_defaults


def _add_html(project, html: str, x: int, y: int, width: int = 320, height: int = 160):
    return add_widget(project, widget_defaults("html"), x, y, props={"html": html}, width=width, height=height)


def test_html_widget_type_exposes_defaults_and_box():
    defaults = widget_defaults("html")
    assert defaults["type"] == "html"
    assert defaults["label"] == "HTML 容器"
    assert defaults["defaultSize"] == {"width": 320, "height": 160}
    assert "<" in defaults["defaultProps"]["html"]


def test_html_source_is_stored_verbatim_and_sanitized_only_on_export(tmp_path):
    project = create_project("html")
    page = project["pages"][0]
    source = '<div class="stats">自绘</div><script>alert(1)</script><a href="javascript:alert(2)">x</a>'
    widget = _add_html(project, source, 100, 100)
    assert widget["props"]["html"] == source

    output = tmp_path / "html.html"
    export_html(project, str(output))
    html = output.read_text(encoding="utf-8")
    assert 'class="w-html"' in html
    assert '<div class="stats">自绘</div>' in html
    assert "<script>alert(1)</script>" not in html
    assert 'href="javascript:alert(2)"' not in html


def test_html_widget_acts_as_a_container_for_overlap_checks():
    project = create_project("html")
    page = project["pages"][0]
    container = _add_html(project, "<div>背景</div>", 100, 100, width=400, height=240)
    add_widget(project, widget_defaults("text"), 140, 150, props={"text": "卡片内文字"}, width=200, height=32)
    report = validate_design(project, overlap=True)
    overlapping = [issue for issue in report["issues"] if issue["code"] == "overlapping"]
    assert overlapping == []
    assert report["ignoredOverlaps"] >= 1
    assert container["type"] == "html"
