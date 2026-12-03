import { paginationState, styleInset, tableCellPadding, tableColumnWidths, tableHeaderHeight } from './editor.js'
import { arrowGeometry } from './arrow.js'
import { connectorGeometry } from './connector.js'
import { hasIcon, renderIconSvg, resolveIconName } from './icons.js'
import { PROJECT_SCRIPT_ID, stringifyProjectDocument } from './projectFile.js'
import { styleToCssText } from './style.js'
import { sanitizeHtmlContent, scopeHtmlContent, htmlScopeToken } from './htmlContent.js'

// 各类型的渲染盒模型（agent 在 CLI 里看不到 CSS，只能靠这张表算文字高度）。
// 所有值都来自本文件与 WidgetView.vue 的真实渲染，改渲染时必须同步这里。
export const WIDGET_BOX_MODELS = {
  text: { padding: '4px 0', lineHeight: 1.5, note: 'props.verticalAlign 支持 top/middle/bottom，文字换行不裁切' },
  button: { padding: '0 8px', lineHeight: 1.5 },
  card: { padding: '12px', gap: '8px', note: 'title 与 content 都为 "" 时不渲染任何文字' },
  table: { padding: '0', lineHeight: 1.5, note: 'autoHeight 会撑高容器，headerHeight/rowHeight 参与计算；props.variant=bordered|plain|zebra 控制描边方式' },
  tabs: { padding: '0', headerHeight: 40, bodyPadding: '12px' },
  alert: { padding: '8px 12px' },
  message: { padding: '12px 16px' },
  dialog: { padding: '20px 24px' },
  messagebox: { padding: '20px 24px' },
  input: { padding: '0 12px' },
  textarea: { padding: '8px 12px' },
  select: { padding: '0 12px' },
  tag: { padding: '0 10px' },
  progress: { padding: '0' },
  container: { padding: '0' },
  html: { padding: '0', note: '用户手写的静态 HTML/CSS 原样渲染；script 与 on* 事件被剥离，props.scope=true 时 <style> 自动加作用域；CLI 的 --auto-height 会实测内容高度' }
}

export const ACTION_TYPES = ['goto', 'toggle', 'back', 'url']

// ---- 主题令牌：project.theme → :root{--fb-*} ----
// 导出与画布唯一的令牌映射表；数字型尺寸令牌（radius/font）自动补 px，颜色原样。
export const THEME_VARS = {
  primary: '--fb-primary',
  success: '--fb-success',
  danger: '--fb-danger',
  text: '--fb-text',
  muted: '--fb-muted',
  bg: '--fb-bg',
  surface: '--fb-surface',
  border: '--fb-border',
  radius: '--fb-radius',
  font: '--fb-font',
  // 组件级令牌：按钮与表单控件各自的圆角，以及控件的默认高度（CLI 新建控件时读取）。
  buttonRadius: '--fb-button-radius',
  controlRadius: '--fb-control-radius',
  buttonHeight: '--fb-button-height',
  controlHeight: '--fb-control-height'
}

const THEME_LENGTH_TOKENS = new Set(['radius', 'font', 'buttonRadius', 'controlRadius', 'buttonHeight', 'controlHeight'])

/** project.theme → `--fb-x:value;--fb-y:value`（空值跳过，缺省不注入）。 */
export function themeCssVariables(theme) {
  return Object.entries(themeStyleObject(theme))
    .map(([cssVar, value]) => `${cssVar}:${value}`)
    .join(';')
}

/** project.theme → Vue style 对象（画布用），与 themeCssVariables 共用同一份映射。 */
export function themeStyleObject(theme) {
  if (!theme || typeof theme !== 'object') return {}
  const out = {}
  for (const [key, cssVar] of Object.entries(THEME_VARS)) {
    const raw = theme[key]
    if (raw === null || raw === undefined) continue
    const value = String(raw).trim()
    if (!value) continue
    out[cssVar] = THEME_LENGTH_TOKENS.has(key) && /^-?\d+(?:\.\d+)?$/.test(value) ? `${value}px` : value
  }
  return out
}

// ---- 表单态：state / help / error（画布与导出共用） ----
export const FIELD_STATES = ['default', 'error', 'success', 'disabled', 'readonly']

/** props.state 优先；props.disabled / props.readonly 布尔值等价于对应 state。 */
export function resolveFieldState(props = {}) {
  const declared = String(props.state || '').trim().toLowerCase()
  if (FIELD_STATES.includes(declared)) return declared
  if (props.disabled === true) return 'disabled'
  if (props.readonly === true) return 'readonly'
  return 'default'
}

/** 每种 state 的边框/底色/文字色（camelCase，导出用 styleToCssText 转 kebab，画布直接用于 Vue style）。 */
export const FIELD_STATE_STYLES = {
  default: {},
  error: { borderColor: '#f56c6c' },
  success: { borderColor: '#67c23a' },
  disabled: { borderColor: '#dcdfe6', background: '#f5f7fa', color: '#a8abb2' },
  readonly: { borderColor: '#dcdfe6', background: '#f5f7fa' }
}

export function fieldStateStyle(state) {
  return FIELD_STATE_STYLES[state] || FIELD_STATE_STYLES.default
}

/** 控件框下方 11px 小字：state=error 时 error 优先，其次 help。 */
export function fieldHint(props = {}) {
  const state = resolveFieldState(props)
  const help = props.help ? String(props.help) : ''
  const error = props.error ? String(props.error) : ''
  if (state === 'error') {
    const text = error || help
    return text ? { text, color: '#f56c6c' } : null
  }
  if (help) return { text: help, color: '#6b7280' }
  if (error) return { text: error, color: '#f56c6c' }
  return null
}

export function normalizeAction(widget) {
  const raw = widget?.action || widget?.props?.action
  if (!raw || typeof raw !== 'object') return null
  const type = String(raw.type || '').trim()
  if (!ACTION_TYPES.includes(type)) return null
  const rawTarget = raw.targetId ?? raw.target ?? null
  const targetIds = Array.isArray(raw.targetIds) && raw.targetIds.length
    ? raw.targetIds.map((item) => String(item).trim()).filter(Boolean)
    : rawTarget ? String(rawTarget).split(',').map((item) => item.trim()).filter(Boolean) : []
  const targetId = targetIds[0] ?? null
  const url = raw.url ?? (type === 'url' ? targetId : null)
  return { type, targetId, targetIds, url }
}

// ---- 内联图标：renderIconSvg 出的是 100% 宽高的 svg，尺寸由外层盒子定 ----
export const INLINE_ICON_STYLE = {
  display: 'inline-flex',
  alignItems: 'center',
  justifyContent: 'center',
  width: '1em',
  height: '1em',
  flex: '0 0 auto'
}

/** 按钮/输入框/标签里的图标 HTML（画布用 INLINE_ICON_STYLE + renderIconSvg）。 */
export function renderInlineIcon(name, style = '') {
  const icon = String(name || '').trim()
  if (!icon) return ''
  return `<span class="w-inline-icon" aria-hidden="true" style="display:inline-flex;align-items:center;justify-content:center;width:1em;height:1em;flex:0 0 auto;${escapeAttr(style)}">${renderIconSvg(icon)}</span>`
}

// ---- 表格外观：variant 决定描边方式，其余 props 微调颜色/内边距/表头底色 ----
export const TABLE_VARIANTS = ['bordered', 'plain', 'zebra']

export function tableVariant(props = {}) {
  const raw = String(props.variant || '').trim().toLowerCase()
  return TABLE_VARIANTS.includes(raw) ? raw : 'bordered'
}

/** variant/颜色/内边距 → 控件盒子上的 CSS 变量（表头底色与描边不用重写 CSS）。 */
function tableCellVars(props = {}) {
  const vars = []
  if (props.borderColor) vars.push(`--tb-border:${props.borderColor}`)
  if (props.headerBackground === '') vars.push('--tb-header-bg:transparent')
  else if (props.headerBackground) vars.push(`--tb-header-bg:${props.headerBackground}`)
  if (props.cellPadding !== undefined && props.cellPadding !== null && props.cellPadding !== '') {
    const pad = typeof props.cellPadding === 'number' ? `${props.cellPadding}px` : String(props.cellPadding)
    vars.push(`--tb-pad:${pad}`)
  }
  return vars.join(';')
}

function fieldDisabledAttr(props, state) {
  return state === 'disabled' || props.disabled === true ? ' disabled' : ''
}

function fieldReadonlyAttr(props, state) {
  return state === 'readonly' || props.readonly === true ? ' readonly' : ''
}

// 控件自身的 style：widget style 在前（保证 --style 永远生效），表单态颜色在后（state 是显式语义）。
function fieldControlCss(w, state, extra = '') {
  // 外层 .w-field 承担 x/y/width/height；内层真实控件必须填满它，否则会缩成浏览器默认尺寸。
  const fill = 'width:100%;height:100%;box-sizing:border-box'
  return [fill, extra, styleToCssText(w.style || {}), styleToCssText(fieldStateStyle(state))].filter(Boolean).join(';')
}

/** props.icon / props.suffixIcon 占住的位置：内边距写在 widget style 之前，--style padding 仍能覆盖。 */
function fieldIconPadding(props = {}) {
  const parts = []
  if (String(props.icon || '').trim()) parts.push('padding-left:32px')
  if (String(props.suffixIcon || '').trim()) parts.push('padding-right:32px')
  return parts.join(';')
}

function fieldIconHtml(name, side) {
  const icon = String(name || '').trim()
  if (!icon) return ''
  const side_ = side === 'left' ? 'left:10px' : 'right:10px'
  return `<span class="w-field-icon" aria-hidden="true" style="position:absolute;top:50%;transform:translateY(-50%);${side_};display:flex;align-items:center;justify-content:center;width:1em;height:1em;color:var(--fb-muted,#909399);pointer-events:none;">${renderIconSvg(icon)}</span>`
}

// 表单控件包一层定位盒子：真实 input/textarea/select 是叶子元素，提示文案与图标只能挂在包层里。
// 提示文案用 top:100% 绝对定位，不参与盒模型；包层仅在需要显示提示时放开 overflow。
function renderFieldWidget(w, boxStyle, controlHtml, iconsHtml = '') {
  const hint = fieldHint(w.props || {})
  const root = `${boxStyle};overflow:${hint ? 'visible' : 'hidden'}`
  const hintHtml = hint
    ? `<div class="w-field-hint" style="position:absolute;top:100%;left:0;margin-top:2px;font-size:11px;line-height:1.4;color:${escapeAttr(hint.color)};max-width:100%;white-space:pre-wrap;word-break:break-word;">${escapeHtml(hint.text)}</div>`
    : ''
  return `<div class="w-field" style="${root}">${iconsHtml}${controlHtml}${hintHtml}</div>`
}

// ---- 表格 rowActions ----
const ROW_ACTION_TYPES = ['goto', 'url', 'toggle']

/** 可执行 URL 不进导出页（与 html 容器的净化规则一致），避免 agent 数据变成脚本入口。 */
const UNSAFE_LINK = /^\s*(javascript|vbscript|data:text\/html)/i

/** `goto:page_x` / `url:https://…` / `toggle:w_1` / `back` → {type, target}；无法识别返回 null。 */
export function parseRowAction(action) {
  const raw = typeof action?.action === 'string' ? action.action.trim() : ''
  if (!raw) return null
  if (raw === 'back') return { type: 'back', target: '' }
  const separator = raw.indexOf(':')
  if (separator <= 0) return null
  const type = raw.slice(0, separator).trim()
  const target = raw.slice(separator + 1).trim()
  if (!ROW_ACTION_TYPES.includes(type) || !target) return null
  if (type === 'url' && UNSAFE_LINK.test(target)) return null
  return { type, target }
}

/**
 * 操作列宽度：按动作文案估宽（CJK 12px / 其它约 6.7px），再给单元格内边距留位置。
 * 旧实现只数动作个数，两个 4 字中文动作（设为默认 / 复制路径）只能分到 96px，
 * 文字按钮就会横向溢出单元格。传数字时保留旧的粗估公式，兼容已有调用与测试。
 */
const ROW_ACTION_FONT = 12
export function actionLabelWidth(text) {
  let width = 0
  for (const char of String(text ?? '')) {
    width += /[\u2e80-\u9fff\uff00-\uffef\ufe30-\ufe4f]/.test(char) ? ROW_ACTION_FONT : ROW_ACTION_FONT * 0.56
  }
  return width
}

export function rowActionColumnWidth(countOrActions, cellPadding = 8) {
  if (!Array.isArray(countOrActions)) {
    return Math.min(160, Math.max(96, Number(countOrActions || 0) * 32 + 16))
  }
  if (!countOrActions.length) return 0
  const widths = countOrActions.map((action) => actionLabelWidth(action?.text))
  const labels = widths.reduce((sum, width) => sum + width, 0) + Math.max(0, widths.length - 1) * 10
  return Math.min(240, Math.max(96, Math.ceil(labels + Number(cellPadding || 0) * 2 + 4)))
}

// 动作与稳定 id 都注入控件根元素，导出脚本用事件委托处理，不依赖控件类型。
function withInteraction(html, widget) {
  const action = normalizeAction(widget)
  const attrs = [`data-widget-id="${escapeAttr(widget.id || '')}"`]
  if (action) {
    attrs.push(`data-action="${escapeAttr(action.type)}"`)
    // toggle 的多目标用逗号串进同一个属性；goto 只有一个。
    if (action.targetIds?.length) attrs.push(`data-action-target="${escapeAttr(action.targetIds.join(','))}"`)
    if (action.url) attrs.push(`data-action-url="${escapeAttr(action.url)}"`)
  }
  return html.replace(/^(\s*<[a-zA-Z][^\s/>]*)/, (match, tag) => `${tag} ${attrs.join(' ')}`)
}

export function renderArrowSvg(widget) {
  const { start, shaftEnd, strokeWidth, headPoints } = arrowGeometry(widget)
  return `<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" style="display:block" aria-hidden="true" viewBox="0 0 ${Math.max(33, widget.width)} ${Math.max(33, widget.height)}"><line x1="${start.x}" y1="${start.y}" x2="${shaftEnd.x}" y2="${shaftEnd.y}" stroke="currentColor" stroke-width="${strokeWidth}" stroke-linecap="round" /><polygon points="${headPoints}" fill="currentColor" /></svg>`
}

export function renderConnectorSvg(geometry, interactive = false) {
  const { x, y, width, height, strokeWidth, shaft, head, label } = geometry
  const hit = interactive ? `<polyline points="${shaft}" fill="none" stroke="transparent" stroke-width="${Math.max(14, strokeWidth)}" style="pointer-events:stroke" />` : ''
  const caption = label ? `<rect x="${label.x - x - label.width / 2}" y="${label.y - y - 10}" width="${label.width}" height="20" rx="4" fill="var(--fb-bg,#fff)"/><text x="${label.x - x}" y="${label.y - y}" text-anchor="middle" dominant-baseline="central" font-size="12" font-weight="600" fill="currentColor">${escapeHtml(label.text)}</text>` : ''
  const semantics = label ? `role="img" aria-label="${escapeAttr(label.text)}"` : 'aria-hidden="true"'
  return `<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" viewBox="0 0 ${width} ${height}" style="display:block" ${semantics}><polyline points="${shaft}" fill="none" stroke="currentColor" stroke-width="${strokeWidth}" stroke-linecap="round" stroke-linejoin="round"/><polygon points="${head}" fill="currentColor"/>${caption}${hit}</svg>`
}

/**
 * 将项目数据导出为可离线打开的多页 HTML（左侧目录树 + 右侧页面内容）
 *
 * options.showOutline  左下目录树，默认 true
 * options.showPageTitle 页标题，默认 true
 * options.fit          窄视口自动缩放，默认 true
 * options.bare         截图模式：无目录树/页标题/画布边框，页面 1:1
 * options.landingPageId 首屏落地页（hash 优先于它，它优先于项目当前页）
 * options.probe        注入溢出探针：把 [data-widget-id] 的溢出写回 body[data-render-overflow]
 */
export function buildExportHtml(project, options = {}) {
  const pages = project.pages || []
  const tree = project.tree || []
  const title = project.name || '原型导出'
  const bare = options.bare === true
  const showOutline = bare ? false : options.showOutline !== false
  const showPageTitle = bare ? false : options.showPageTitle !== false
  const fit = bare ? false : options.fit !== false
  const probe = options.probe === true
  // 主题令牌只在有值时注入：无 theme 的项目产物与之前逐字节一致。
  const themeVars = themeCssVariables(project.theme)
  const customCss = typeof project.customCss === 'string' ? project.customCss.trim() : ''

  const pageMap = Object.fromEntries(pages.map((p) => [p.id, p]))

  const renderTreeNodes = (nodes, depth = 0) => {
    return (nodes || [])
      .map((node) => {
        const isFolder = node.type === 'folder'
        const page = pageMap[node.pageId]
        const label = node.label || page?.name || '未命名'
        const children = renderTreeNodes(node.children || [], depth + 1)
        if (isFolder) {
          return `<li class="tree-folder" data-depth="${depth}">
            <div class="folder-label">${escapeHtml(label)}</div>
            <ul>${children}</ul>
          </li>`
        }
        const pageId = node.pageId || node.id
        return `<li class="tree-page" data-depth="${depth}">
          <a href="#page-${escapeAttr(pageId)}" data-page="${escapeAttr(pageId)}" class="page-link">${escapeHtml(label)}</a>
        </li>`
      })
      .join('')
  }

  const renderWidget = (w, geometry) => {
    // 几何与结构默认值在前，widget style 全量透传在后，保证 --style 永远覆盖默认。
    // boxStyle 只含几何/图层（表单控件的外层定位盒子要用），style 再拼上 widget style。
    const boxStyle = [
      `position:absolute`,
      `left:${Number(w.x) || 0}px`,
      `top:${Number(w.y) || 0}px`,
      `width:${Number(w.width) || 120}px`,
      `height:${Number(w.height) || 40}px`,
      `z-index:${Number(w.zIndex) || 1}`,
      `box-sizing:border-box`,
      `white-space:pre-wrap`,
      `overflow-wrap:anywhere`,
      `overflow:hidden`
    ].filter(Boolean)
    // 隐藏（弹层遮罩/面板）必须在硬编码的 display:inline-flex / flex 之后也生效：
    // 各控件模板会追加自己的 display，所以这里统一补一条 !important 的覆盖。
    const hidden = String(w.style?.display ?? '').trim().toLowerCase() === 'none'
    const style = escapeAttr([...boxStyle, styleToCssText(w.style), hidden ? 'display:none !important' : '']
      .filter(Boolean)
      .join(';'))
    const box = boxStyle.join(';')
    const fieldBox = hidden ? `${box};display:none !important` : box

    const text = escapeHtml(w.props?.text ?? w.props?.label ?? w.props?.placeholder ?? '')
    const type = w.type
    const props = w.props || {}

    switch (type) {
      case 'connector':
        return `<div class="w-connector" style="${style};pointer-events:none">${renderConnectorSvg(geometry)}</div>`
      case 'arrow':
        return `<div class="w-arrow" style="${style};color:${escapeAttr(w.style?.color || '#303133')}">${renderArrowSvg(w)}</div>`
      case 'icon':
        return `<div class="w-icon" data-icon="${resolveIconName(props.icon)}" style="${style};display:flex;align-items:center;justify-content:center;color:${escapeAttr(w.style?.color || '#409eff')}">${renderIconSvg(props.icon)}</div>`
      case 'button': {
        // props.icon 让图标真的在按钮里；没有文案时输出纯图标按钮（bell / 关闭 / 刷新），
        // 不再回落成「按钮」——按钮里写 icon 却得到两个字是以前的坑。
        const icon = renderInlineIcon(props.icon)
        const label = props.iconOnly === true ? '' : (text || (icon ? '' : '按钮'))
        const body = icon ? (props.iconPosition === 'right' ? `${label}${icon}` : `${icon}${label}`) : label
        return `<button class="w-btn" style="${style};display:inline-flex;align-items:center;justify-content:center;gap:6px;">${body}</button>`
      }
      case 'input': {
        // 表单态：error/success 只改边框色，disabled/readonly 另有灰底；提示文案绝对定位在框下方。
        const state = resolveFieldState(props)
        const control = `<input class="w-input w-field-control" style="${escapeAttr(fieldControlCss(w, state, fieldIconPadding(props)))}" placeholder="${escapeAttr(props.placeholder || '请输入')}" value="${escapeAttr(props.value || '')}"${fieldDisabledAttr(props, state)}${fieldReadonlyAttr(props, state)} />`
        return renderFieldWidget(w, fieldBox, control, `${fieldIconHtml(props.icon, 'left')}${fieldIconHtml(props.suffixIcon, 'right')}`)
      }
      case 'textarea': {
        const state = resolveFieldState(props)
        const control = `<textarea class="w-textarea w-field-control" style="${escapeAttr(fieldControlCss(w, state))}" placeholder="${escapeAttr(props.placeholder || '请输入多行文本')}"${fieldDisabledAttr(props, state)}${fieldReadonlyAttr(props, state)}>${escapeHtml(props.value || '')}</textarea>`
        return renderFieldWidget(w, fieldBox, control)
      }
      case 'text': {
        // verticalAlign 让指标卡的数值/注释在同一盒子里对齐，不再靠调 y 猜行高。
        const vertical = props.verticalAlign === 'middle' ? 'center' : props.verticalAlign === 'bottom' ? 'flex-end' : props.verticalAlign ? 'flex-start' : ''
        const align = w.style?.textAlign === 'center' ? 'center' : w.style?.textAlign === 'right' ? 'flex-end' : 'flex-start'
        const layout = props.ellipsis === true ? '' : vertical ? `display:flex;flex-direction:column;justify-content:${vertical};align-items:${align};` : ''
        // props.ellipsis：单行省略，title 保留完整文本（长路径不再靠手动改短）。
        const ellipsis = props.ellipsis === true ? 'display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;' : ''
        const title = props.ellipsis === true ? ` title="${escapeAttr(String(w.props?.text ?? ''))}"` : ''
        return `<div class="w-text" style="${layout}${style};${ellipsis}"${title}>${text || '文本'}</div>`
      }
      case 'image':
        return `<div class="w-image" style="${style};display:flex;align-items:center;justify-content:center;background:#f3f4f6;border:1px dashed #d1d5db;color:#9ca3af;font-size:12px;">${w.props?.src ? `<img src="${escapeAttr(w.props.src)}" alt="" style="max-width:100%;max-height:100%;object-fit:contain;" />` : '图片占位'}</div>`
      case 'select': {
        // placeholder 只作为空占位出现，不再和 options 首项重复渲染。
        // 有 value 且命中某项时选中该项；否则 placeholder 带 selected，避免 Chrome 默认显示下一个可选项。
        const state = resolveFieldState(props)
        const selectOptions = props.options || ['选项一', '选项二']
        const placeholder = props.placeholder || '请选择'
        const current = props.value === null || props.value === undefined ? '' : String(props.value)
        const selectedIndex = current === '' ? -1 : selectOptions.findIndex((option) => String(option) === current)
        const placeholderHtml = selectOptions.includes(placeholder)
          ? ''
          : `<option value="" disabled${selectedIndex < 0 ? ' selected' : ''}>${escapeHtml(placeholder)}</option>`
        const optionsHtml = selectOptions
          .map((option, index) => `<option${index === selectedIndex ? ' selected' : ''}>${escapeHtml(option)}</option>`)
          .join('')
        const control = `<select class="w-select w-field-control" style="${escapeAttr(fieldControlCss(w, state, fieldIconPadding({ icon: props.icon })))}"${fieldDisabledAttr(props, state)}>${placeholderHtml}${optionsHtml}</select>`
        return renderFieldWidget(w, fieldBox, control, fieldIconHtml(props.icon, 'left'))
      }
      case 'checkbox':
        return `<label class="w-check" style="${style};display:flex;align-items:center;gap:6px;"><input type="checkbox" ${w.props?.checked ? 'checked' : ''} /> ${text || '复选框'}</label>`
      case 'radio':
        return `<label class="w-radio" style="${style};display:flex;align-items:center;gap:6px;"><input type="radio" name="${escapeAttr(w.props?.name || 'r')}" ${w.props?.checked ? 'checked' : ''} /> ${text || '单选'}</label>`
      case 'switch':
        return `<label class="w-switch" style="${style};display:flex;align-items:center;gap:8px;"><span class="sw ${w.props?.checked ? 'on' : ''}"></span>${text || '开关'}</label>`
      case 'tag': {
        // 语义色随 variant 变化；一律放在 ${style} 之前，让 agent 传入的 style 能覆盖。
        const tagColors = {
          default: ['#ecf5ff', '#409eff', '#d9ecff'],
          success: ['#f0f9eb', '#67c23a', '#e1f3d8'],
          warning: ['#fdf6ec', '#e6a23c', '#faecd8'],
          danger: ['#fef0f0', '#f56c6c', '#fde2e2'],
          info: ['#f4f4f5', '#909399', '#e9e9eb']
        }[props.variant || 'default'] || ['#ecf5ff', '#409eff', '#d9ecff']
        return `<span class="w-tag" style="display:inline-flex;align-items:center;justify-content:center;gap:4px;padding:0 10px;background:${tagColors[0]};color:${tagColors[1]};border:1px solid ${tagColors[2]};${style}">${renderInlineIcon(props.icon)}${text || '标签'}</span>`
      }
      case 'divider':
        return `<hr class="w-divider" style="${style};border:none;border-top:1px solid #e5e7eb;height:0;margin:0;" />`
      case 'card': {
        // 空字符串表示“不要标题/内容”，所以用 ?? 而非 ||；默认外观全部前置于 style，允许覆盖。
        const cardTitle = props.title ?? '卡片标题'
        const cardContent = props.content ?? '卡片内容'
        const titleHtml = cardTitle === '' ? '' : `<div style="font-weight:${escapeAttr(w.style?.fontWeight ?? 600)};margin-bottom:${cardContent === '' ? 0 : 8}px;">${escapeHtml(cardTitle)}</div>`
        const contentHtml = cardContent === '' ? '' : `<div style="color:#6b7280;font-size:13px;">${escapeHtml(cardContent)}</div>`
        return `<div class="w-card" style="background:#fff;border:1px solid #e5e7eb;border-radius:8px;padding:12px;box-shadow:0 1px 3px rgba(0,0,0,.06);${style}">${titleHtml}${contentHtml}</div>`
      }
      case 'table':
        return renderTable(w, style)
      case 'tabs':
        return renderTabs(w, style)
      case 'alert':
      case 'dialog':
      case 'loading':
      case 'message':
      case 'messagebox':
        return `<div style="${style}">${renderFeedbackHtml(w)}</div>`
      case 'progress':
        return `<div class="w-progress" style="${style};display:flex;align-items:center;"><div style="flex:1;height:8px;background:#e5e7eb;border-radius:4px;overflow:hidden;"><div style="width:${Number(w.props?.percentage ?? 50)}%;height:100%;background:#409eff;"></div></div><span style="margin-left:8px;font-size:12px;color:#6b7280;">${Number(w.props?.percentage ?? 50)}%</span></div>`
      case 'avatar':
        return `<div class="w-avatar" style="${style};border-radius:50%;background:#c0c4cc;color:#fff;display:flex;align-items:center;justify-content:center;font-size:14px;">${escapeHtml(w.props?.text || 'U')}</div>`
      case 'link':
        return `<a class="w-link" href="${escapeAttr(w.props?.href || '#')}" style="${style};color:var(--fb-primary,#409eff);text-decoration:${escapeAttr(w.style?.textDecoration || 'none')};display:flex;align-items:center;">${text || '链接'}</a>`
      case 'number':
        return `<input class="w-number w-input" type="number" style="${style}" value="${Number(props.value || 0)}" min="${Number(props.min ?? 0)}" max="${Number(props.max ?? 100)}" />`
      case 'slider':
        return `<input class="w-slider" type="range" style="${style}" value="${Number(props.value || 0)}" min="${Number(props.min ?? 0)}" max="${Number(props.max ?? 100)}" />`
      case 'rate':
        return `<div class="w-rate" style="${style};display:flex;align-items:center;gap:6px;font-size:24px;">${[1, 2, 3, 4, 5].map(i => `<span style="color:${i <= Number(props.value) ? '#f7ba2a' : '#dcdfe6'}">★</span>`).join('')}</div>`
      case 'date':
      case 'time':
        return `<input class="w-${type} w-input" type="${type}" style="${style}" value="${escapeAttr(props.value || '')}" aria-label="${escapeAttr(props.placeholder || '')}" />`
      case 'pagination': {
        const { count, current, pages } = paginationState(props.total, props.pageSize, props.currentPage)
        return `<nav class="w-pagination" data-count="${count}" data-current="${current}" style="${style};display:flex;align-items:center;gap:6px;" aria-label="分页"><button data-page-step="-1">‹</button>${pages.map(i => `<button data-index="${i}" class="${i === current ? 'on' : ''}">${i}</button>`).join('')}<button data-page-step="1">›</button></nav>`
      }
      case 'breadcrumb':
        return `<nav class="w-breadcrumb" style="${style};display:flex;align-items:center;gap:12px;">${(props.items || []).map(item => `<span>${escapeHtml(item)}</span>`).join('<span style="color:#c0c4cc">/</span>')}</nav>`
      case 'steps':
        return `<div class="w-steps" style="${style};display:flex;gap:12px;">${(props.items || []).map((item, i) => `<div style="flex:1;color:${i <= Number(props.active) ? '#409eff' : '#909399'}"><div style="border-bottom:2px solid currentColor;padding-bottom:8px;margin-bottom:8px;">${i + 1}</div>${escapeHtml(item)}</div>`).join('')}</div>`
      case 'container':
        return `<div class="w-container" style="${style};background:${escapeAttr(w.style?.background || '#fafafa')};border:1px dashed #d1d5db;border-radius:4px;"></div>`
      case 'html': {
        // 用户手写的 HTML 片段：与画布共用同一份净化规则，内联注入，所见即所得。
        // props.scope=true 时 <style> 选择器自动挂到本控件的 data-html-scope 上，多控件不互污染。
        const scopeToken = props.scope === true ? htmlScopeToken(w.id) : ''
        const content = scopeToken ? scopeHtmlContent(props.html ?? '', scopeToken) : sanitizeHtmlContent(props.html ?? '')
        const scopeAttr = scopeToken ? ` data-html-scope="${escapeAttr(scopeToken)}"` : ''
        return `<div class="w-html"${scopeAttr} style="${style};display:block;white-space:normal;">${content}</div>`
      }
      default:
        return `<div style="${style}">${text || type}</div>`
    }
  }

  // 首屏优先级：hash（运行时）> landingPageId > 项目当前页（firstPage）。
  const landingPageId = pages.some((page) => page.id === options.landingPageId) ? options.landingPageId : ''
  const currentPageId = pages.some((page) => page.id === project.currentPageId) ? project.currentPageId : pages[0]?.id || ''
  const activePageId = landingPageId || currentPageId

  const pagesHtml = pages
    .map((page) => {
      const pageWidgets = page.widgets || []
      const widgetsById = new Map(pageWidgets.map(widget => [widget.id, widget]))
      const widgets = [...pageWidgets]
        .sort((a, b) => (a.zIndex || 0) - (b.zIndex || 0))
        .map((widget, index) => {
          const geometry = widget.type === 'connector' ? connectorGeometry(widget, widgetsById) : null
          if (widget.type === 'connector' && !geometry) return ''
          const box = geometry ? { x: geometry.x, y: geometry.y, width: geometry.width, height: geometry.height } : {}
          return withInteraction(renderWidget({ ...widget, ...box, zIndex: index + 1 }, geometry), widget)
        })
        .join('\n')
      // 当前页静态标为 active：没有脚本（截图 iframe、禁用 JS）时也能看到页面。
      return `<section class="page-panel${page.id === activePageId ? ' active' : ''}" id="page-${escapeAttr(page.id)}" data-page-id="${escapeAttr(page.id)}">
        ${showPageTitle ? `<div class="page-title">${escapeHtml(page.name || '未命名页面')}</div>` : ''}
        <div class="page-stage" style="width:${page.width || 1440}px;height:${page.height || 900}px;">
          ${widgets}
        </div>
      </section>`
    })
    .join('\n')

  const firstPageId = activePageId

  // 溢出探针（validate --render 用）：只测当前可见页面，load + rAF 后把结果写回
  // body[data-render-overflow]，无头 Chrome --dump-dom 直接读到。
  const probeScript = probe
    ? `  <script>
    (function () {
      function readOverflow() {
        var rows = [];
        document.querySelectorAll('.page-panel.active [data-widget-id]').forEach(function (node) {
          // 表单提示文案绝对定位在控件框下方，会撑大包层 scrollHeight 却不是真实溢出；
          // 这类控件改测内部 .w-field-control 自身的滚动尺寸。
          var box = node.querySelector('.w-field-control') || node;
          var dy = box.scrollHeight - box.clientHeight;
          var dx = box.scrollWidth - box.clientWidth;
          if (dy > 1 || dx > 1) {
            var panel = node.closest('.page-panel');
            // 表格再细一层：找出最宽单元格，告诉调用方该改哪一列。
            var cells = [];
            var table = node.querySelector('table');
            if (table) {
              var worst = null;
              table.querySelectorAll('th,td').forEach(function (cell) {
                if (cell.getAttribute('data-ellipsis') === '1') return;
                var over = cell.scrollWidth - cell.clientWidth;
                if (over <= 1 || (worst && over <= worst.dx)) return;
                var tr = cell.parentElement;
                var head = tr.parentElement && tr.parentElement.tagName.toLowerCase() === 'thead';
                worst = {
                  row: head ? -1 : Array.prototype.indexOf.call(tr.parentElement.children, tr),
                  col: Array.prototype.indexOf.call(tr.children, cell),
                  dx: over
                };
              });
              if (worst) cells.push(worst);
            }
            rows.push({
              id: node.getAttribute('data-widget-id'),
              pageId: panel ? panel.getAttribute('data-page-id') : '',
              dy: Math.max(0, dy),
              dx: Math.max(0, dx),
              cells: cells
            });
          }
        });
        document.body.setAttribute('data-render-overflow', JSON.stringify(rows));
      }
      function schedule() {
        var done = false;
        function run() {
          if (done) return;
          done = true;
          readOverflow();
        }
        // 优先 load 后一帧；某些无头渲染不产帧（--dump-dom 可能提前收尾），用定时器兜底。
        if (window.requestAnimationFrame) window.requestAnimationFrame(run);
        setTimeout(run, 50);
      }
      if (document.readyState === 'complete') schedule();
      else window.addEventListener('load', schedule);
    })();
  </script>
`
    : ''

  return `<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>${escapeHtml(title)}</title>
  <style>
    ${themeVars ? `:root{${themeVars}}` : ''}
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Noto Sans SC', sans-serif; color: var(--fb-text, #1f2937); background: var(--fb-bg, #f3f4f6); }
    .layout { display: flex; min-height: 100vh; }
    .sidebar { width: 260px; flex-shrink: 0; background: #fff; border-right: 1px solid #e5e7eb; padding: 16px 12px; position: sticky; top: 0; height: 100vh; overflow: auto; }
    .sidebar h1 { font-size: 16px; margin-bottom: 12px; padding: 0 8px; }
    .sidebar { transition:width .15s; }
    .sidebar.collapsed { width:44px; padding:16px 4px; }
    .sidebar.collapsed h1, .sidebar.collapsed .menu-tree { display:none; }
    #menu-toggle { display:block; width:30px; height:30px; margin:0 0 12px auto; border:1px solid #dcdfe6; border-radius:4px; background:white; color:#606266; font-size:20px; cursor:pointer; }
    .prototype-loading-spinner { width:32px; height:32px; border:3px solid #d9ecff; border-top-color:#409eff; border-radius:50%; animation:prototype-spin 1s linear infinite; }
    @keyframes prototype-spin { to { transform:rotate(360deg); } }
    .sidebar ul { list-style: none; }
    .tree-folder > .folder-label { font-weight: 600; font-size: 13px; color: #374151; padding: 8px; }
    .tree-page a, .page-link { display: block; padding: 8px 10px; border-radius: 6px; color: #4b5563; text-decoration: none; font-size: 13px; }
    .tree-page a:hover, .page-link:hover { background: #f3f4f6; color: #111827; }
    .tree-page a.active { background: #ecf5ff; color: #409eff; font-weight: 600; }
    .tree-folder > ul { padding-left: 12px; }
    .main { flex: 1; padding: 24px; overflow: auto; }
    .page-panel { display: none; }
    .page-panel.active { display: block; }
    .page-title { font-size: 18px; font-weight: 600; margin-bottom: 16px; }
    .page-stage { isolation: isolate; position: relative; background: var(--fb-surface, #fff); border: 1px solid #e5e7eb; border-radius: 8px; box-shadow: 0 4px 16px rgba(0,0,0,.04); margin: 0 auto; overflow: hidden; }
    .w-pagination button { border:0; border-radius:4px; padding:6px 10px; color:#606266; background:#f4f4f5; cursor:pointer; }
    .w-pagination button.on { background:#409eff; color:white; }
    .w-text { line-height:1.5; padding:4px 0; }
    .w-btn { border: 1px solid var(--fb-primary, #409eff); background: var(--fb-primary, #409eff); color: #fff; border-radius: var(--fb-button-radius, var(--fb-radius, 4px)); cursor: pointer; }
    .w-input, .w-textarea, .w-select { border: 1px solid var(--fb-border, #dcdfe6); border-radius: var(--fb-control-radius, var(--fb-radius, 4px)); padding: 0 12px; width: 100%; height: 100%; font: inherit; font-size: var(--fb-font, 14px); }
    .w-textarea { padding: 8px 12px; resize: none; }
    /* 表格单元格 link 与 rowActions：小号蓝色文字按钮，动作由导出脚本事件委托处理。 */
    .cell-link { color: var(--fb-primary, #2563eb); text-decoration: none; cursor: pointer; }
    .cell-link:hover { text-decoration: underline; }
    .row-action { display: inline-block; margin-right: 10px; font-size: 12px; line-height: 1.4; color: var(--fb-primary, #2563eb); text-decoration: none; cursor: pointer; white-space: nowrap; }
    .row-action:last-child { margin-right: 0; }
    .row-action:hover { text-decoration: underline; }
    .row-action.is-muted { color: #9ca3af; cursor: default; }
    .row-action.is-muted:hover { text-decoration: none; }
    .sw { width: 40px; height: 20px; border-radius: 10px; background: #d1d5db; position: relative; display: inline-block; }
    .sw::after { content: ''; position: absolute; width: 16px; height: 16px; border-radius: 50%; background: #fff; top: 2px; left: 2px; transition: .2s; }
    .sw.on { background: #409eff; }
    .sw.on::after { left: 22px; }
    table.export-table { width: 100%; height: 100%; table-layout:fixed; border-collapse: collapse; font-size: 13px; }
    table.export-table th, table.export-table td { border: 1px solid var(--tb-border, #e5e7eb); padding: var(--tb-pad, 8px); text-align: left; }
    table.export-table th { background: var(--tb-header-bg, #f9fafb); }
    /* variant=plain/zebra：只留行分隔线（现代数据表），没有竖线也没有外框。 */
    table.export-table.v-plain th, table.export-table.v-plain td,
    table.export-table.v-zebra th, table.export-table.v-zebra td { border: 0; border-bottom: 1px solid var(--tb-border, #e5e7eb); }
    table.export-table.v-plain th, table.export-table.v-zebra th { background: var(--tb-header-bg, transparent); }
    table.export-table.v-zebra tbody tr:nth-child(even) td { background: var(--tb-zebra, #f9fafb); }
    table.export-table.row-divider-off th, table.export-table.row-divider-off td { border-bottom: 0; }
    /* 窄视口下让画布整体缩放而不是从右侧切掉内容；仅当窗口装不下时生效。 */
    @media (max-width: 1520px) {
      .page-panel.active .page-stage { zoom: var(--stage-zoom, 1); }
    }
    .tabs-head { display: flex; border-bottom: 1px solid #e5e7eb; height: 40px; }
    .tabs-head span { padding: 0 16px; display: flex; align-items: center; color: #6b7280; cursor: pointer; }
    .tabs-head span.on { color: #409eff; border-bottom: 2px solid #409eff; }
    .tabs-body { padding: 12px; color: #6b7280; font-size: 13px; }
    [data-action] { cursor: pointer; }
    .layout.no-outline .main { padding: 0; }
    body.bare { background: #fff; }
    body.bare .main { padding: 0; }
    body.bare .page-stage { border: 0; border-radius: 0; box-shadow: none; margin: 0; }
  </style>
  ${customCss ? `<style id="project-custom-css">${customCss.replace(/<\/style/gi, '<\\/style')}</style>` : ''}
</head>
<body${bare ? ' class="bare"' : ''}>
  <div class="${showOutline ? 'layout' : 'layout no-outline'}">
    ${showOutline ? `<aside class="sidebar">
      <button id="menu-toggle" aria-label="收起菜单" title="收起菜单" aria-expanded="true">‹</button>
      <h1>${escapeHtml(title)}</h1>
      <ul class="menu-tree">
        ${renderTreeNodes(tree)}
      </ul>
    </aside>` : ''}
    <main class="main">
      ${pagesHtml || '<p>暂无页面</p>'}
    </main>
  </div>
  <script>
    (function () {
      var menuToggle = document.getElementById('menu-toggle');
      if (menuToggle) menuToggle.addEventListener('click', function () {
        var collapsed = menuToggle.parentElement.classList.toggle('collapsed');
        menuToggle.setAttribute('aria-expanded', String(!collapsed));
        menuToggle.setAttribute('aria-label', collapsed ? '展开菜单' : '收起菜单');
        menuToggle.title = collapsed ? '展开菜单' : '收起菜单';
        menuToggle.textContent = collapsed ? '›' : '‹';
      });
      document.querySelectorAll('.feedback-close, .feedback-confirm, .feedback-cancel').forEach(function (button) {
        button.addEventListener('click', function () { button.closest('.feedback-box').parentElement.style.display = 'none'; });
      });
      var paginationState = ${paginationState.toString()};
      document.querySelectorAll('.tabs-head').forEach(function (head) {
        head.querySelectorAll('span').forEach(function (tab) {
          tab.addEventListener('click', function () {
            head.querySelectorAll('span').forEach(function (item) { item.classList.toggle('on', item === tab); });
          });
        });
      });
      document.querySelectorAll('.w-pagination').forEach(function (nav) {
        nav.addEventListener('click', function (event) {
          var target = event.target.closest('button');
          if (!target) return;
          var next = target.hasAttribute('data-index') ? Number(target.dataset.index) : Number(nav.dataset.current) + Number(target.dataset.pageStep);
          var state = paginationState(Number(nav.dataset.count), 1, next);
          nav.dataset.current = state.current;
          nav.innerHTML = '<button data-page-step="-1">‹</button>' + state.pages.map(function (index) {
            return '<button data-index="' + index + '" class="' + (index === state.current ? 'on' : '') + '">' + index + '</button>';
          }).join('') + '<button data-page-step="1">›</button>';
        });
      });
      var links = document.querySelectorAll('.page-link');
      var panels = document.querySelectorAll('.page-panel');
      var mainEl = (document.querySelectorAll('.main') || [])[0];
      // 画布是固定像素尺寸；视口装不下时整体缩小，避免右侧内容被裁掉。
      var FIT_ENABLED = ${fit ? 'true' : 'false'}
      function fitStage() {
        if (!FIT_ENABLED || !mainEl) return;
        // 只减 main 的真实左右内边距：--no-outline 时 padding 为 0，1440 视口就是 1:1。
        var mainStyle = window.getComputedStyle(mainEl);
        var avail = mainEl.clientWidth
          - (parseFloat(mainStyle.paddingLeft) || 0)
          - (parseFloat(mainStyle.paddingRight) || 0);
        panels.forEach(function (panel) {
          var stage = panel.querySelector('.page-stage');
          if (!stage) return;
          var width = Number(stage.style.width.replace('px', '')) || 1440;
          stage.style.setProperty('--stage-zoom', String(Math.min(1, avail / width)));
        });
      }
      function show(id) {
        // 单页产物里 goto 到别的页没有目标；忽略而不是把所有页都藏起来。
        if (!id || !document.getElementById('page-' + id)) return;
        panels.forEach(function (p) {
          p.classList.toggle('active', p.getAttribute('data-page-id') === id);
        });
        links.forEach(function (a) {
          a.classList.toggle('active', a.getAttribute('data-page') === id);
        });
        if (id) history.replaceState(null, '', '#page-' + id);
        fitStage();
      }
      links.forEach(function (a) {
        a.addEventListener('click', function (e) {
          e.preventDefault();
          show(a.getAttribute('data-page'));
        });
      });
      // 控件动作：goto 切页、toggle 显隐兄弟控件、back 回退、url 新窗口打开。
      function widgetById(id) {
        var found = null;
        document.querySelectorAll('[data-widget-id]').forEach(function (node) {
          if (!found && node.getAttribute('data-widget-id') === id) found = node;
        });
        return found;
      }
      // 表格行操作（rowActions）：goto 切页并同步 hash、url 新窗口、toggle 复用显隐逻辑、back 回退。
      document.addEventListener && document.addEventListener('click', function (event) {
        var trigger = event.target && event.target.closest ? event.target.closest('.row-action[data-row-action]') : null;
        if (!trigger) return;
        event.preventDefault();
        // 阻止冒泡到表格/控件自身的 [data-action]。
        event.stopPropagation();
        var type = trigger.getAttribute('data-row-action');
        var target = trigger.getAttribute('data-row-target');
        if (type === 'goto') {
          if (!target) return;
          show(target);
          if (location.hash !== '#page-' + target) {
            try { history.replaceState(null, '', '#page-' + target); } catch (error) { location.hash = '#page-' + target; }
          }
        } else if (type === 'url') {
          var rowUrl = trigger.getAttribute('data-row-url');
          if (rowUrl) window.open(rowUrl, '_blank', 'noopener');
        } else if (type === 'toggle') {
          String(target || '').split(',').forEach(function (item) {
            var rowNode = widgetById(item.trim());
            if (rowNode) rowNode.style.display = rowNode.style.display === 'none' ? '' : 'none';
          });
        } else if (type === 'back') {
          history.back();
        }
      });
      document.addEventListener && document.addEventListener('click', function (event) {
        // row-action / cell-link 自己有行为，不再触发表格或控件自身的 action。
        if (event.target && event.target.closest && event.target.closest('.row-action, .cell-link')) return;
        var trigger = event.target && event.target.closest ? event.target.closest('[data-action]') : null;
        if (!trigger) return;
        var type = trigger.getAttribute('data-action');
        var targetId = trigger.getAttribute('data-action-target');
        if (type === 'goto') {
          event.preventDefault();
          if (targetId) show(targetId);
        } else if (type === 'toggle') {
          // 多目标：遮罩 + 面板一起显隐（逗号分隔）。
          String(targetId || '').split(',').forEach(function (item) {
            var node = widgetById(item.trim());
            if (node) node.style.display = node.style.display === 'none' ? '' : 'none';
          });
        } else if (type === 'back') {
          event.preventDefault();
          history.back();
        } else if (type === 'url') {
          var url = trigger.getAttribute('data-action-url');
          if (url) {
            event.preventDefault();
            window.open(url, '_blank', 'noopener');
          }
        }
      });
      // href="#page-xxx" 这类画布内链接也要真的切页，而不只是改 URL。
      var canListen = typeof window !== 'undefined' && window.addEventListener
      canListen && window.addEventListener('hashchange', function () {
        var hashId = (location.hash || '').replace('#page-', '');
        if (hashId) show(hashId);
      });
      var hash = (location.hash || '').replace('#page-', '');
      var initial = hash || ${JSON.stringify(firstPageId).replace(/</g, '\\u003c')};
      if (initial) show(initial);
      else if (panels[0]) show(panels[0].getAttribute('data-page-id'));
      if (typeof window !== 'undefined' && window.addEventListener) window.addEventListener('resize', fitStage);
    })();
  </script>
${probeScript}  <script type="application/json" id="${PROJECT_SCRIPT_ID}">${stringifyProjectDocument(project)}</script>
</body>
</html>`
}

function renderTableCell(cell, columnAlign) {
  // 单元格可以是字串，也可以是对象：
  // {text,color,background,bold,align,link,tag,icon,ellipsis}
  // link 是 #page-x 时渲染站内 <a href>（导出脚本监听 hashchange 切页），否则新窗口打开。
  // tag 把颜色/底色收进一枚胶囊（td 不再整格铺色），icon 前置 Element 图标，
  // ellipsis 单行省略并用 title 保留全文。
  if (cell && typeof cell === 'object' && !Array.isArray(cell)) {
    const align = cell.align || columnAlign
    const rawLink = typeof cell.link === 'string' ? cell.link.trim() : ''
    const link = rawLink && !UNSAFE_LINK.test(rawLink) ? rawLink : ''
    const ellipsis = cell.ellipsis === true
    let content = escapeHtml(cell.text ?? '')
    if (cell.icon) {
      content = `<span style="display:inline-flex;align-items:center;gap:4px;max-width:100%;">${renderInlineIcon(cell.icon)}<span>${content}</span></span>`
    }
    if (cell.tag) {
      content = `<span style="display:inline-flex;align-items:center;gap:4px;height:22px;padding:0 8px;border-radius:6px;font-size:12px;font-weight:500;white-space:nowrap;background:${escapeAttr(cell.background || '#f2f4f8')};color:${escapeAttr(cell.color || '#475467')};">${content}</span>`
    }
    const cellStyle = [
      align ? `text-align:${align}` : '',
      cell.color && !cell.tag ? `color:${cell.color}` : '',
      cell.background && !cell.tag ? `background:${cell.background}` : '',
      cell.bold ? 'font-weight:600' : '',
      cell.link ? 'cursor:pointer' : '',
      ellipsis ? 'white-space:nowrap;text-overflow:ellipsis;overflow:hidden' : ''
    ].filter(Boolean).join(';')
    const ellipsisAttr = ellipsis ? ' data-ellipsis="1"' : ''
    const body = link
      ? /^#page-/.test(link)
        ? `<a class="cell-link" href="${escapeAttr(link)}">${content}</a>`
        : `<a class="cell-link" href="${escapeAttr(link)}" target="_blank" rel="noopener">${content}</a>`
      : content
    const title = ellipsis && !link ? ` title="${escapeAttr(String(cell.text ?? ''))}"` : ''
    return `<td${cellStyle ? ` style="${cellStyle}"` : ''}${title}${ellipsisAttr}>${body}</td>`
  }
  return `<td${columnAlign ? ` style="text-align:${columnAlign}"` : ''}>${escapeHtml(String(cell ?? ''))}</td>`
}

function renderRowAction(action) {
  const label = escapeHtml(action?.text ?? '')
  const parsed = parseRowAction(action)
  // 没写 action 的动作保留文字但不给点击语义，避免“看起来能点其实没反应”。
  if (!parsed) return `<span class="row-action is-muted" aria-disabled="true">${label}</span>`
  const attrs = ['class="row-action"', 'role="button"', 'tabindex="0"', `data-row-action="${parsed.type}"`]
  if (parsed.type === 'url') attrs.push(`data-row-url="${escapeAttr(parsed.target)}"`)
  else if (parsed.type !== 'back') attrs.push(`data-row-target="${escapeAttr(parsed.target)}"`)
  return `<a ${attrs.join(' ')}>${label}</a>`
}

function renderTable(w, style) {
  const columns = w.props?.columns || ['列1', '列2', '列3']
  const rows = w.props?.rows || [
    ['数据1', '数据2', '数据3'],
    ['数据4', '数据5', '数据6']
  ]
  const rowActions = Array.isArray(w.props?.rowActions)
    ? w.props.rowActions.filter((item) => item && typeof item === 'object')
    : []
  const cellAlign = w.props?.cellAlign === 'center' ? 'center' : w.props?.cellAlign === 'right' ? 'right' : 'left'
  const headAlign = w.props?.headerAlign || 'left'
  // columnAligns 按列覆盖全局 cellAlign，例如数字列右对齐。
  const columnAligns = Array.isArray(w.props?.columnAligns) ? w.props.columnAligns : []
  const head = columns.map((c) => `<th style="text-align:${headAlign};">${escapeHtml(c)}</th>`).join('') +
    (rowActions.length ? `<th class="row-actions-head" style="text-align:${headAlign};">${escapeHtml(w.props?.rowActionsHeader || '操作')}</th>` : '')
  const body = rows
    .map((r) => {
      const cells = columns.map((_, index) => renderTableCell(r?.[index], columnAligns[index] || cellAlign))
      if (rowActions.length) cells.push(`<td class="row-actions" style="white-space:nowrap;">${rowActions.map(renderRowAction).join('')}</td>`)
      return `<tr>${cells.join('')}</tr>`
    })
    .join('')
  // 操作列从数据列的可用宽度里让出（最多占 60%），colgroup 始终比列数多一格但总宽不变，避免错位。
  const widths = tableColumnWidths(w)
  const widthTotal = widths.reduce((sum, value) => sum + value, 0)
  const cellPadding = tableCellPadding(w.props)
  const actionWidth = rowActions.length
    ? Math.min(
        rowActionColumnWidth(rowActions, cellPadding.x),
        widthTotal > 0 ? widthTotal * 0.6 : rowActionColumnWidth(rowActions, cellPadding.x)
      )
    : 0
  const dataWidths = actionWidth > 0 && widthTotal > 0
    ? widths.map((value) => Math.round((value * (widthTotal - actionWidth) / widthTotal) * 10) / 10)
    : widths
  const cols = [
    ...dataWidths.map((width) => `<col style="width:${width}px" />`),
    actionWidth > 0 ? `<col style="width:${Math.round(actionWidth * 10) / 10}px" />` : ''
  ].filter(Boolean).join('')
  // 表格高度不足会静默裁掉末行，这是最容易“看起来没问题”的错误。autoHeight（默认开）
  // 按表头与行高算出真实高度并补到容器上，绝不小于声明高度。
  const rowHeight = Number(w.props?.rowHeight) || 36
  // 表头真实高度由 cellPadding + 字号撑开（见 editor.js tableHeaderHeight）；
  // 容器高度再补上边框/内边距吃掉的垂直空间，否则 1px 边框就会让内容盒矮 2px。
  const headerHeight = tableHeaderHeight(w.props, w.style)
  const declared = Number(w.height) || 0
  const needed = headerHeight + rows.length * rowHeight + 2 + styleInset(w.style).y
  const declaredStyle = w.props?.autoHeight === false || needed <= declared ? style : `${style};height:${needed}px`
  // 外观：variant 控制描边（bordered/plain/zebra），颜色/内边距走 --tb-* 变量。
  const variant = tableVariant(w.props)
  const classes = ['export-table']
  if (variant !== 'bordered') classes.push(`v-${variant}`)
  if (w.props?.rowDivider === false) classes.push('row-divider-off')
  const finalStyle = [escapeAttr(tableCellVars(w.props)), declaredStyle].filter(Boolean).join(';')
  return `<div style="${finalStyle}"><table class="${classes.join(' ')}"><colgroup>${cols}</colgroup><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`
}

export function feedbackColors(variant) {
  return ({ success: { background: '#f0f9eb', color: '#67c23a', border: '#e1f3d8' },
    warning: { background: '#fdf6ec', color: '#e6a23c', border: '#faecd8' },
    error: { background: '#fef0f0', color: '#f56c6c', border: '#fde2e2' },
    info: { background: '#f4f4f5', color: '#909399', border: '#e9e9eb' } })[variant] ||
    { background: '#edf5ff', color: '#409eff', border: '#d9ecff' }
}

// 反馈类控件的 icon 历史上是字形（'ⓘ' / '⚠'）。现在先按 Element 图标名解析，
// 命中就渲染 SVG，否则原样输出字形，旧项目不破。
function feedbackIcon(name) {
  const value = name === undefined || name === null || name === '' ? 'ⓘ' : String(name)
  return hasIcon(value)
    ? `<span style="display:inline-flex;width:1em;height:1em;flex:0 0 auto;">${renderIconSvg(value)}</span>`
    : escapeHtml(value)
}

export function renderFeedbackHtml(widget) {
  const props = widget.props || {}
  if (widget.type === 'alert') {
    const colors = feedbackColors(props.variant)
    const style = widget.style || {}
    const icon = feedbackIcon(props.icon)
    return `<div class="w-alert" style="width:100%;height:100%;box-sizing:border-box;display:flex;align-items:center;gap:8px;padding:8px 12px;background:${escapeAttr(style.background || colors.background)};color:${escapeAttr(style.color || colors.color)};border:${escapeAttr(style.border || '1px solid ' + colors.border)};border-radius:${Number(style.borderRadius ?? 4)}px;white-space:pre-wrap;${style.fontSize ? 'font-size:' + Number(style.fontSize) + 'px;' : ''}"><span aria-hidden="true" style="display:inline-flex;flex:0 0 auto;">${icon}</span><div><div>${escapeHtml(props.text ?? '提示信息')}</div>${props.description ? '<div style="font-size:12px;margin-top:4px;">' + escapeHtml(props.description) + '</div>' : ''}</div></div>`
  }
  if (widget.type === 'loading') return `<div class="w-loading" style="width:100%;height:100%;background:rgba(255,255,255,.9);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;color:#409eff;font-size:14px;"><div class="prototype-loading-spinner"></div><span>${escapeHtml(props.text || '加载中…')}</span></div>`
  if (widget.type === 'message') {
    const colors = feedbackColors(props.variant)
    const style = widget.style || {}
    return `<div class="w-message" style="width:100%;height:100%;display:flex;align-items:center;gap:10px;padding:12px 16px;border-radius:${Number(style.borderRadius ?? 4)}px;border:${escapeAttr(style.border || '1px solid ' + colors.border)};background:${escapeAttr(style.background || colors.background)};color:${escapeAttr(style.color || colors.color)};font-size:${Number(style.fontSize ?? 14)}px;">${feedbackIcon(props.icon)} <span>${escapeHtml(props.text ?? '')}</span></div>`
  }
  const button = 'padding:7px 16px;border-radius:4px;font:inherit;cursor:pointer;'
  return `<div class="w-${escapeAttr(widget.type)} feedback-box" style="width:100%;height:100%;display:flex;flex-direction:column;padding:20px 24px;border:1px solid #ebeef5;border-radius:6px;background:white;box-shadow:0 4px 16px #0002;font-size:14px;"><div style="display:flex;justify-content:space-between;font-size:18px;color:#303133;"><span>${escapeHtml(props.title || '提示')}</span><button class="feedback-close" style="border:0;background:none;color:#909399;font-size:20px;cursor:pointer;" aria-label="关闭">×</button></div><div style="flex:1;padding:20px 0;color:#606266;white-space:pre-wrap;overflow:auto;">${escapeHtml(props.content)}</div><div style="display:flex;justify-content:flex-end;gap:12px;"><button class="feedback-cancel" style="${button}background:white;border:1px solid #dcdfe6;color:#606266;">${escapeHtml(props.cancelText || '取消')}</button><button class="feedback-confirm" style="${button}background:#409eff;border:1px solid #409eff;color:white;">${escapeHtml(props.confirmText || '确定')}</button></div></div>`
}

function renderTabs(w, style) {
  const tabs = w.props?.tabs || ['标签一', '标签二', '标签三']
  const active = Number(w.props?.active || 0)
  const heads = tabs
    .map((t, i) => `<span class="${i === active ? 'on' : ''}">${escapeHtml(t)}</span>`)
    .join('')
  return `<div style="${style};background:#fff;border:1px solid #e5e7eb;border-radius:4px;overflow:hidden;"><div class="tabs-head">${heads}</div><div class="tabs-body">${escapeHtml(w.props?.content || '标签内容区域')}</div></div>`
}

function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

function escapeAttr(str) {
  return escapeHtml(str).replace(/'/g, '&#39;')
}

export function downloadBlob(filename, blob) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename || 'download.zip'
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  // 立刻 revoke 会让部分浏览器（尤其 Safari）取消尚未开始的下载。
  setTimeout(() => URL.revokeObjectURL(url), 4000)
}

export function downloadText(filename, contents, mime = 'text/plain;charset=utf-8') {
  const blob = new Blob([contents], { type: mime })
  downloadBlob(filename, blob)
}

export function downloadHtml(filename, html) {
  downloadText(filename || 'prototype-export.html', html, 'text/html;charset=utf-8')
}

export function downloadJson(filename, json) {
  downloadText(filename || 'prototype-export.json', json, 'application/json;charset=utf-8')
}
