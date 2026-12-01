"""Headless browser discovery and page screenshots for ``export png``.

No extra npm dependency: any installed Chrome/Chromium/Edge can render a local
HTML file to PNG. When none is found we fail with a message instead of silently
producing a zip without images.
"""

from __future__ import annotations

import os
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
