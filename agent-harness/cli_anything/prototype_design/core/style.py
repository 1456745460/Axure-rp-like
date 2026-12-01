"""The CLI half of the widget style contract.

``--style`` is no longer a whitelist: any CSS declaration reaches the renderer.
Only the canvas-geometry keys stay owned by the renderer, and unknown property
names produce a warning instead of being dropped silently.
"""

from __future__ import annotations

from typing import Any

BLOCKED_STYLE_KEYS = {
    "position",
    "left",
    "top",
    "right",
    "bottom",
    "width",
    "height",
    "z-index",
}

UNITLESS_STYLE_KEYS = {
    "font-weight",
    "opacity",
    "line-height",
    "flex",
    "flex-grow",
    "flex-shrink",
    "order",
    "zoom",
    "aspect-ratio",
    "scale",
    "columns",
    "tab-size",
    "font-size-adjust",
}

# 常见 CSS 属性（kebab-case）。不在表里也照样写入，只是提醒 agent 核对拼写。
KNOWN_STYLE_KEYS = {
    "accent-color",
    "align-content",
    "align-items",
    "align-self",
    "aspect-ratio",
    "backdrop-filter",
    "background",
    "background-attachment",
    "background-clip",
    "background-color",
    "background-image",
    "background-position",
    "background-repeat",
    "background-size",
    "border",
    "border-bottom",
    "border-bottom-color",
    "border-bottom-left-radius",
    "border-bottom-right-radius",
    "border-bottom-style",
    "border-bottom-width",
    "border-color",
    "border-left",
    "border-left-color",
    "border-left-style",
    "border-left-width",
    "border-radius",
    "border-right",
    "border-right-color",
    "border-right-style",
    "border-right-width",
    "border-style",
    "border-top",
    "border-top-color",
    "border-top-left-radius",
    "border-top-right-radius",
    "border-top-style",
    "border-top-width",
    "border-width",
    "box-shadow",
    "box-sizing",
    "caret-color",
    "clip-path",
    "color",
    "column-gap",
    "columns",
    "content",
    "cursor",
    "direction",
    "display",
    "filter",
    "flex",
    "flex-basis",
    "flex-direction",
    "flex-flow",
    "flex-grow",
    "flex-shrink",
    "flex-wrap",
    "float",
    "font",
    "font-family",
    "font-feature-settings",
    "font-size",
    "font-size-adjust",
    "font-style",
    "font-variant",
    "font-weight",
    "gap",
    "grid",
    "grid-area",
    "grid-auto-flow",
    "grid-column",
    "grid-column-gap",
    "grid-gap",
    "grid-row",
    "grid-row-gap",
    "grid-template-columns",
    "grid-template-rows",
    "height",
    "hyphens",
    "inset",
    "justify-content",
    "justify-items",
    "justify-self",
    "letter-spacing",
    "line-height",
    "list-style",
    "margin",
    "margin-bottom",
    "margin-left",
    "margin-right",
    "margin-top",
    "max-height",
    "max-width",
    "min-height",
    "min-width",
    "mix-blend-mode",
    "object-fit",
    "object-position",
    "opacity",
    "order",
    "outline",
    "outline-color",
    "outline-offset",
    "outline-style",
    "outline-width",
    "overflow",
    "overflow-x",
    "overflow-y",
    "padding",
    "padding-bottom",
    "padding-left",
    "padding-right",
    "padding-top",
    "place-content",
    "place-items",
    "pointer-events",
    "resize",
    "rotate",
    "row-gap",
    "scale",
    "scrollbar-width",
    "table-layout",
    "tab-size",
    "text-align",
    "text-align-last",
    "text-decoration",
    "text-decoration-color",
    "text-decoration-line",
    "text-decoration-style",
    "text-indent",
    "text-overflow",
    "text-shadow",
    "text-transform",
    "text-wrap",
    "transform",
    "transform-origin",
    "transition",
    "transition-delay",
    "transition-duration",
    "transition-property",
    "translate",
    "user-select",
    "vertical-align",
    "visibility",
    "white-space",
    "word-break",
    "word-spacing",
    "word-wrap",
    "writing-mode",
    "zoom",
}


def camel_to_kebab(key: str) -> str:
    out: list[str] = []
    for index, char in enumerate(str(key)):
        if char.isupper() and index and not str(key)[index - 1].isupper():
            out.append("-")
        out.append(char.lower())
    return "".join(out)


def kebab_to_camel(key: str) -> str:
    parts = str(key).split("-")
    return parts[0] + "".join(part[:1].upper() + part[1:] for part in parts[1:])


def prepare_style(style: dict[str, Any] | None, warnings: list[str] | None = None) -> dict[str, Any]:
    """Drop renderer-owned keys (with a warning) and flag unknown property names."""
    if not style:
        return {}
    clean: dict[str, Any] = {}
    for raw_key, value in style.items():
        key = str(raw_key).strip()
        if not key:
            _warn(warnings, "--style 里有空键，已忽略")
            continue
        kebab = camel_to_kebab(key)
        if kebab in BLOCKED_STYLE_KEYS:
            _warn(
                warnings,
                f"style.{key} 由画布接管，已忽略；位置/尺寸请用 --x/--y/--width/--height，层级用 widget order",
            )
            continue
        if kebab not in KNOWN_STYLE_KEYS:
            _warn(warnings, f"style.{key} 不是已知 CSS 属性，已按原样写入（拼错时导出会静默无效）")
        clean[key] = value
    return clean


def style_hints() -> dict[str, Any]:
    """Machine-readable contract for ``widget styles``."""
    return {
        "blocked": sorted(BLOCKED_STYLE_KEYS),
        "unitless": sorted(UNITLESS_STYLE_KEYS),
        "numericKeysGetPx": True,
        "note": "除 blocked 外任意 CSS 键都透传；数字值默认补 px，unitless 里的键保持无单位。camelCase 与 kebab-case 都可以。",
        "examples": ["padding=0", "boxShadow=0 2px 8px rgba(0,0,0,.12)", "lineHeight=1.6", "letterSpacing=1"],
    }


def _warn(warnings: list[str] | None, message: str) -> None:
    if warnings is not None and message not in warnings:
        warnings.append(message)
