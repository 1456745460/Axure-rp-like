"""E2E tests. Invoke the real editor export path and the installed CLI."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys

from cli_anything.prototype_design.core.export import export_html
from cli_anything.prototype_design.core.project import create_project, load_project
from cli_anything.prototype_design.core.widgets import add_widget
from cli_anything.prototype_design.utils.node_backend import find_node, find_repo_root, widget_defaults


def _resolve_cli(name):
    """Resolve installed CLI command; falls back to python -m for dev.

    Set env CLI_ANYTHING_FORCE_INSTALLED=1 to require the installed command.
    """
    force = os.environ.get("CLI_ANYTHING_FORCE_INSTALLED", "").strip() == "1"
    path = shutil.which(name)
    if path:
        print(f"[_resolve_cli] Using installed command: {path}")
        return [path]
    if force:
        raise RuntimeError(f"{name} not found in PATH. Install with: pip install -e .")
    module = "cli_anything.prototype_design.prototype_design_cli"
    print(f"[_resolve_cli] Falling back to: {sys.executable} -m {module}")
    return [sys.executable, "-m", module]


def test_true_backend_html_export(tmp_path):
    find_node()
    defaults = widget_defaults("button")
    project = create_project("登录稿")
    add_widget(project, defaults, 24, 40, props={"text": "保存草稿"})
    output = tmp_path / "login.html"
    result = export_html(project, str(output))
    html = output.read_text(encoding="utf-8")
    assert output.exists()
    assert result["file_size"] if "file_size" in result else result["bytes"] > 1000
    assert html.lstrip().lower().startswith("<!doctype html>")
    assert "保存草稿" in html
    print(f"\n  HTML: {result['output']} ({result['bytes']:,} bytes)")


class TestCLISubprocess:
    CLI_BASE = _resolve_cli("cli-anything-prototype-design")

    def _run(self, args, tmp_path, check=True):
        env = os.environ.copy()
        env["CLI_ANYTHING_SESSION_DIR"] = str(tmp_path / "sessions")
        env["PROTOTYPE_DESIGN_ROOT"] = find_repo_root()
        completed = subprocess.run(
            self.CLI_BASE + args,
            capture_output=True,
            text=True,
            check=False,
            env=env,
        )
        if check and completed.returncode != 0:
            raise AssertionError(
                f"cli failed {args}\nstdout:\n{completed.stdout}\nstderr:\n{completed.stderr}"
            )
        return completed

    def test_help(self, tmp_path):
        result = self._run(["--help"], tmp_path)
        assert result.returncode == 0
        assert "project" in result.stdout

    def test_project_new_json(self, tmp_path):
        out = tmp_path / "test.json"
        result = self._run(["--json", "project", "new", "-o", str(out), "--name", "登录稿"], tmp_path)
        data = json.loads(result.stdout)
        assert data["ok"] is True
        assert data["project"]["name"] == "登录稿"
        loaded = load_project(str(out))
        assert loaded["name"] == "登录稿"
        assert loaded["pages"][0]["name"] == "首页"

    def test_refuse_overwrite_and_dry_run(self, tmp_path):
        out = tmp_path / "test.json"
        self._run(["--json", "project", "new", "-o", str(out)], tmp_path)
        blocked = self._run(["--json", "project", "new", "-o", str(out)], tmp_path, check=False)
        assert blocked.returncode != 0
        assert "拒绝覆盖" in (blocked.stderr + blocked.stdout)
        dry = self._run(
            ["--json", "--dry-run", "--project", str(out), "page", "add", "列表"],
            tmp_path,
        )
        assert json.loads(dry.stdout)["ok"] is True
        assert len(load_project(str(out))["pages"]) == 1

    def test_full_export_workflow(self, tmp_path):
        find_node()
        proj = tmp_path / "login.json"
        html_path = tmp_path / "login.html"
        self._run(["--json", "project", "new", "-o", str(proj), "--name", "登录稿"], tmp_path)
        self._run(["--json", "--project", str(proj), "page", "add", "列表"], tmp_path)
        added = self._run(
            [
                "--json",
                "--project",
                str(proj),
                "widget",
                "add",
                "button",
                "--x",
                "24",
                "--y",
                "40",
                "--set",
                "text=保存草稿",
            ],
            tmp_path,
        )
        widget = json.loads(added.stdout)["widget"]
        assert widget["props"]["text"] == "保存草稿"
        exported = self._run(
            ["--json", "--project", str(proj), "export", "html", str(html_path), "--overwrite"],
            tmp_path,
        )
        payload = json.loads(exported.stdout)
        html = html_path.read_text(encoding="utf-8")
        assert html_path.exists()
        assert payload["bytes"] > 1000
        assert html.lstrip().lower().startswith("<!doctype html>")
        assert "保存草稿" in html
        print(f"\n  HTML: {html_path} ({payload['bytes']:,} bytes)")
        self._run(["--json", "--project", str(proj), "undo"], tmp_path)
        project = load_project(str(proj))
        assert len(project["pages"]) == 2
        assert all(page["widgets"] == [] for page in project["pages"])
