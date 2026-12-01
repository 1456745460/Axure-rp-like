"""Headless browser discovery and page screenshots for ``export png``.

No extra npm dependency: any installed Chrome/Chromium/Edge can render a local
HTML file to PNG. When none is found we fail with a message instead of silently
producing a zip without images.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from cli_anything.prototype_design.core.project import DocumentError

_MAC_CANDIDATES = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
)
_LINUX_CANDIDATES = (
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
    "microsoft-edge",
)
_WINDOWS_CANDIDATES = (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
)


def find_browser(override: str | None = None) -> str:
    if override:
        path = Path(override).expanduser()
        if path.is_file():
            return str(path)
        raise DocumentError(f"--browser 指定的浏览器不存在：{override}")
    env = os.environ.get("PROTOTYPE_DESIGN_CHROME", "").strip()
    if env:
        path = Path(env).expanduser()
        if path.is_file():
            return str(path)
        raise DocumentError(f"PROTOTYPE_DESIGN_CHROME 指向的浏览器不存在：{env}")
    candidates = [*_MAC_CANDIDATES, *[shutil.which(name) for name in _LINUX_CANDIDATES], *_WINDOWS_CANDIDATES]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    raise DocumentError(
        "找不到可用的无头浏览器（Chrome/Chromium/Edge）。"
        "安装一个，或用 --browser 指定可执行文件路径，或设置 PROTOTYPE_DESIGN_CHROME。"
    )


def dump_dom(browser: str, html_path: str, timeout: float = 60) -> str:
    """Return the serialized DOM of a local HTML file after scripts have run.

    ``validate --render`` injects a probe that writes its measurements back into
    ``body[data-render-overflow]``; ``--dump-dom`` is the cheapest way to read
    that back without a CDP client or an npm dependency. ``--virtual-time-budget``
    lets the page settle (load + requestAnimationFrame) before Chrome prints.
    """
    profile = tempfile.mkdtemp(prefix="prototype-chrome-")
    url = Path(html_path).resolve().as_uri()
    command = [
        browser,
        "--headless=new",
        "--disable-gpu",
        "--hide-scrollbars",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-extensions",
        f"--user-data-dir={profile}",
        "--virtual-time-budget=1500",
        "--dump-dom",
        url,
    ]
    try:
        completed = subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired as exc:
        raise DocumentError(f"浏览器读取 DOM 超时（{timeout}s）：{html_path}") from exc
    except OSError as exc:
        raise DocumentError(f"无法启动浏览器：{browser}（{exc}）") from exc
    finally:
        shutil.rmtree(profile, ignore_errors=True)
    stdout = completed.stdout or ""
    if not stdout.strip():
        detail = (completed.stderr or "").strip().splitlines()[-3:]
        raise DocumentError(f"浏览器没有返回 DOM：{html_path}" + (f"（{' | '.join(detail)}）" if detail else ""))
    return stdout


def screenshot(
    browser: str,
    html_path: str,
    target_path: str,
    width: int,
    height: int,
    *,
    scale: float = 1,
    timeout: float = 60,
) -> str:
    """Render one local HTML file at exactly ``width×height`` CSS pixels."""
    target = Path(target_path).resolve()
    if target.exists():
        target.unlink()
    profile = tempfile.mkdtemp(prefix="prototype-chrome-")
    url = Path(html_path).resolve().as_uri()
    command = [
        browser,
        "--headless=new",
        "--disable-gpu",
        "--hide-scrollbars",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-extensions",
        f"--user-data-dir={profile}",
        "--default-background-color=FFFFFFFF",
        f"--force-device-scale-factor={scale}",
        f"--window-size={int(width)},{int(height)}",
        f"--screenshot={target}",
        "--virtual-time-budget=3000",
        url,
    ]
    try:
        completed = subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired as exc:
        raise DocumentError(f"浏览器截图超时（{timeout}s）：{html_path}") from exc
    except OSError as exc:
        raise DocumentError(f"无法启动浏览器：{browser}（{exc}）") from exc
    finally:
        shutil.rmtree(profile, ignore_errors=True)
    if not target.is_file() or target.stat().st_size == 0:
        detail = (completed.stderr or completed.stdout or "").strip().splitlines()[-3:]
        raise DocumentError(f"截图失败：{html_path}" + (f"（{' | '.join(detail)}）" if detail else ""))
    return str(target)


_MEASURE_ATTR = re.compile(r"""data-measure\s*=\s*(?:"([^"]*)"|'([^']*)')""", re.IGNORECASE)

# 量真实内容高度：控件盒被压成 1px 时 scrollHeight 仍然报告被裁掉的内容高度。
_MEASURE_SCRIPT = """
<script>
(function () {
  function run() {
    var node = document.querySelector('[data-widget-id]');
    var height = node ? Math.max(node.scrollHeight, Math.ceil(node.getBoundingClientRect().height)) : 0;
    document.body.setAttribute('data-measure', JSON.stringify({ height: height }));
  }
  if (document.readyState === 'complete') run();
  else window.addEventListener('load', run);
  setTimeout(run, 60);
})();
</script>
"""


def measure_html_height(
    fragment: str,
    width: int,
    style: dict | None = None,
    *,
    browser: str | None = None,
    timeout: float = 60,
) -> int:
    """Measure how tall an ``html`` widget's content really is at ``width``.

    Renders the widget through the real export pipeline (so sanitizing, scoping
    and CSS match), squeezes its box to 1px and reads ``scrollHeight`` back from
    the serialized DOM. Used by ``widget add html --auto-height``.
    """
    from cli_anything.prototype_design.utils.node_backend import render_html

    if not str(fragment or "").strip():
        raise DocumentError("html 控件没有内容，无法测量高度")
    engine = find_browser(browser)
    project = {
        "name": "measure",
        "tree": [],
        "pages": [
            {
                "id": "page_measure",
                "name": "measure",
                "width": max(1, int(width)),
                "height": 4000,
                "widgets": [
                    {
                        "id": "w_measure",
                        "type": "html",
                        "name": "measure",
                        "x": 0,
                        "y": 0,
                        "width": max(1, int(width)),
                        "height": 1,
                        "zIndex": 1,
                        "props": {"html": fragment},
                        "style": dict(style or {}),
                    }
                ],
            }
        ],
        "currentPageId": "page_measure",
    }
    html_text = render_html(project, {"bare": True})
    marker = html_text.rfind("</body>")
    if marker < 0:
        raise DocumentError("测量页缺少 </body>，无法注入测量脚本")
    html_text = f"{html_text[:marker]}{_MEASURE_SCRIPT}{html_text[marker:]}"
    workdir = tempfile.mkdtemp(prefix="prototype-measure-")
    try:
        html_path = Path(workdir) / "index.html"
        html_path.write_text(html_text, encoding="utf-8")
        dom = dump_dom(engine, str(html_path), timeout)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    match = _MEASURE_ATTR.search(dom or "")
    if not match:
        raise DocumentError("测量脚本没有返回结果（浏览器禁用了脚本？）")
    raw = match.group(1) if match.group(1) is not None else match.group(2)
    try:
        payload = json.loads(raw.replace("&quot;", '"'))
        height = int(payload.get("height") or 0)
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise DocumentError(f"测量结果不是数字：{raw}") from exc
    if height <= 0:
        raise DocumentError("测量结果为空：内容高度为 0")
    return height
