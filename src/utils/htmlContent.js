// HTML 容器控件的内容契约：画布（Shadow DOM）与离线导出共用这一份净化规则。
// 这不是面向不可信输入的安全沙箱，而是把「静态 HTML + CSS」的可预期子集固定下来：
// 脚本、事件属性、可执行 URL 一律剔除，避免画布被内容卡死，也避免导出页被内容劫持。

/** 连同标签内文本一起删除（未闭合时吃到结尾，防止拼接进导出页后被浏览器执行）。 */
const REMOVED_ELEMENTS = ['script', 'noscript']

/** 只删除标签本身：这些元素会再加载一份可执行文档或外部资源。 */
const BLOCKED_ELEMENTS = ['iframe', 'object', 'embed', 'base', 'link', 'meta']

/** 属性值以这些前缀开头时整条属性删除。 */
const UNSAFE_URL = /^\s*(javascript|vbscript|data:text\/html)/i

const URL_ATTRS = 'href|src|xlink:href|formaction|poster|srcdoc'

export const HTML_WIDGET_DEFAULT = `<div style="padding:16px;font-family:inherit;font-size:14px;line-height:1.6;color:#303133;">
  <div style="font-size:16px;font-weight:600;margin-bottom:6px;">HTML 容器</div>
  <p style="margin:0;color:#909399;">在右侧属性面板写 HTML，画布、预览与导出渲染同一份内容。</p>
</div>`

export const HTML_WIDGET_HINT = '支持 HTML + CSS（含 <style>）；<script> 与 on* 事件会被移除。props.scope=true 时 <style> 自动加作用域前缀，多个 html 控件不会互相污染。'

export function sanitizeHtmlContent(input) {
  let html = String(input ?? '')
  if (!html.trim()) return ''
  html = html.replace(/<!--[\s\S]*?-->/g, '')
  for (const tag of REMOVED_ELEMENTS) {
    html = html.replace(new RegExp(`<${tag}\\b[\\s\\S]*?(</${tag}\\s*>|$)`, 'gi'), '')
  }
  for (const tag of BLOCKED_ELEMENTS) {
    html = html.replace(new RegExp(`</?${tag}\\b[^>]*>`, 'gi'), '')
  }
  html = html.replace(/\son[a-z]+\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)/gi, '')
  html = html.replace(
    new RegExp(`\\s(?:${URL_ATTRS})\\s*=\\s*("[^"]*"|'[^']*'|[^\\s>]+)`, 'gi'),
    (match, raw) => (UNSAFE_URL.test(raw.replace(/^["']|["']$/g, '')) ? '' : match)
  )
  return html.trim()
}

/**
 * 作用域 token：同一份文档里每个 html 控件一个，导出的 <style> 选择器都挂在它上面。
 * 只留 [A-Za-z0-9_-]，保证能安全地当属性选择器的值。
 */
export function htmlScopeToken(widgetId) {
  const raw = String(widgetId ?? '').trim() || 'html'
  return `html-${raw.replace(/[^A-Za-z0-9_-]/g, '-')}`
}

/** 把片段里的 <style> 选择器限定在 [data-html-scope="token"] 内部。 */
export function scopeHtmlContent(input, token) {
  const html = sanitizeHtmlContent(input)
  const scope = String(token ?? '').trim()
  if (!scope || !html) return html
  const attribute = `[data-html-scope="${scope}"]`
  return html.replace(/<style\b([^>]*)>([\s\S]*?)<\/style\s*>/gi, (match, attrs, css) => {
    return `<style${attrs}>${scopeCssText(css, attribute)}</style>`
  })
}

/** 逐条规则改写选择器；@media/@supports/@container 递归，@keyframes/@font-face 原样保留。 */
function scopeCssText(css, attribute) {
  let out = ''
  let index = 0
  const source = String(css ?? '')
  while (index < source.length) {
    const open = source.indexOf('{', index)
    if (open < 0) {
      out += source.slice(index)
      break
    }
    const close = matchingBrace(source, open)
    if (close < 0) {
      out += source.slice(index)
      break
    }
    const prelude = source.slice(index, open)
    const body = source.slice(open + 1, close)
    const head = prelude.trim()
    if (head.startsWith('@')) {
      const at = head.toLowerCase()
      const nested = ['@media', '@supports', '@container', '@layer', '@scope'].some((name) => at.startsWith(name))
      out += nested ? `${prelude}{${scopeCssText(body, attribute)}}` : `${prelude}{${body}}`
    } else if (head) {
      out += `${scopeSelectors(prelude, attribute)}{${body}}`
    } else {
      out += `${prelude}{${body}}`
    }
    index = close + 1
  }
  return out
}

function scopeSelectors(prelude, attribute) {
  return String(prelude)
    .split(',')
    .map((selector) => scopeSelector(selector, attribute))
    .join(',')
}

function scopeSelector(selector, attribute) {
  const raw = String(selector)
  const trimmed = raw.trim()
  if (!trimmed) return raw
  const indent = raw.slice(0, raw.indexOf(trimmed.charAt(0)))
  // :root / html / body 指向页面根：换成作用域盒子自身，避免影响整页。
  const rootMatch = trimmed.match(/^(:root|html|body)\b/)
  if (rootMatch) return `${indent}${attribute}${trimmed.slice(rootMatch[0].length)}`
  return `${indent}${attribute} ${trimmed}`
}

function matchingBrace(source, open) {
  let depth = 0
  for (let index = open; index < source.length; index += 1) {
    const char = source[index]
    if (char === '{') depth += 1
    else if (char === '}') {
      depth -= 1
      if (depth === 0) return index
    }
  }
  return -1
}
