// 控件 style 的唯一契约：任意 CSS 声明都透传，只有画布几何键由渲染器接管。
// 画布（WidgetView）与离线导出（exportHtml）共用这里，避免“导出生效、画布不生效”。
export const STYLE_BLOCKED = new Set([
  'position',
  'left',
  'top',
  'right',
  'bottom',
  'width',
  'height',
  'zIndex',
  'z-index'
])

// 这些 CSS 属性的数字值本身就是合法的无单位值，不能补 px。
const UNITLESS = new Set([
  'fontWeight',
  'font-weight',
  'opacity',
  'lineHeight',
  'line-height',
  'flex',
  'flexGrow',
  'flex-grow',
  'flexShrink',
  'flex-shrink',
  'order',
  'zoom',
  'aspectRatio',
  'aspect-ratio',
  'scale',
  'columns',
  'tabSize',
  'tab-size',
  'fontSizeAdjust',
  'font-size-adjust'
])

export function camelToKebab(key) {
  return String(key)
    .replace(/^ms-/, '-ms-')
    .replace(/([a-z0-9])([A-Z])/g, '$1-$2')
    .replace(/\s+/g, '')
    .toLowerCase()
}

export function kebabToCamel(key) {
  return String(key).replace(/-([a-z])/g, (_, char) => char.toUpperCase())
}

export function isBlockedStyleKey(key) {
  return STYLE_BLOCKED.has(key) || STYLE_BLOCKED.has(camelToKebab(key))
}

export function cssValue(key, value) {
  if (value === null || value === undefined || value === '') return ''
  if (typeof value === 'number') {
    if (UNITLESS.has(key) || UNITLESS.has(camelToKebab(key))) return String(value)
    return `${value}px`
  }
  return String(value)
}

/** 控件 style → CSS 声明串（导出 HTML 用）。 */
export function styleToCssText(style) {
  return Object.entries(style || {})
    .filter(([key]) => !isBlockedStyleKey(key))
    .map(([key, value]) => {
      const css = cssValue(key, value)
      return css ? `${camelToKebab(key)}:${css}` : ''
    })
    .filter(Boolean)
    .join(';')
}

/** 控件 style → 合法的 camelCase CSS 对象（Vue style 绑定用）。 */
export function styleToObject(style) {
  const out = {}
  for (const [key, value] of Object.entries(style || {})) {
    if (isBlockedStyleKey(key)) continue
    const css = cssValue(key, value)
    if (!css) continue
    out[kebabToCamel(key)] = css
  }
  return out
}

/** 返回被渲染器接管、因此不会生效的键，供 CLI 与编辑器提示。 */
export function blockedStyleKeys(style) {
  return Object.keys(style || {}).filter((key) => isBlockedStyleKey(key))
}
