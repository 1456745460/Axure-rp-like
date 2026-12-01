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

export const HTML_WIDGET_HINT = '支持 HTML + CSS（含 <style>）；<script> 与 on* 事件会被移除。画布内样式隔离，导出后作用于整页。'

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
