export function snapPosition(widget, x, y, page, threshold = 5) {
  const others = page.widgets.filter(w => w.id !== widget.id)
  const snapAxis = (start, size, axis, dimension, limit) => {
    const anchors = [0, limit / 2, limit]
    for (const w of others) anchors.push(w[axis], w[axis] + w[dimension] / 2, w[axis] + w[dimension])
    let best = threshold + 1
    let result = start
    let guide = null
    for (const offset of [0, size / 2, size]) {
      for (const anchor of anchors) {
        const distance = Math.abs(start + offset - anchor)
        if (distance < best && distance <= threshold) {
          best = distance
          result = anchor - offset
          guide = anchor
        }
      }
    }
    return { value: Math.round(result), guide }
  }
  const horizontal = snapAxis(x, widget.width, 'x', 'width', page.width)
  const vertical = snapAxis(y, widget.height, 'y', 'height', page.height)
  return { x: horizontal.value, y: vertical.value, guideX: horizontal.guide, guideY: vertical.guide }
}

const labels = { text: '文本', title: '标题', content: '内容', placeholder: '占位符', src: '图片地址',
  href: '链接地址', value: '值', checked: '选中', options: '选项（每行一个）', tabs: '标签（每行一个）',
  html: 'HTML 代码',
  columns: '表头（逗号分隔）', rows: '表格数据（每行一条，列用制表符分隔）', items: '项目（每行一个）',
  percentage: '进度 %', active: '当前步骤 / 标签（从 0 开始）', min: '最小值', max: '最大值',
  total: '总条数', pageSize: '每页条数', currentPage: '当前页', name: '单选组名称', variant: '提示类型（success/info/warning/error）', description: '说明', confirmText: '确认按钮文字', cancelText: '取消按钮文字' }

export function editableFields(widget) {
  const props = widget.props || {}
  return Object.keys(props).map(key => ({
    key, label: labels[key] || key,
    type: typeof props[key] === 'boolean' ? 'checkbox' : typeof props[key] === 'number' ? 'number' : 'text',
    multiline: Array.isArray(props[key]) || ['text', 'content', 'placeholder', 'html'].includes(key),
    value: Array.isArray(props[key])
      ? key === 'rows' ? props[key].map(row => row.join('\t')).join('\n') : props[key].join(key === 'columns' ? ',' : '\n')
      : props[key]
  }))
}

export function parseField(key, value, original) {
  if (Array.isArray(original)) {
    if (key === 'rows') return value.split('\n').map(row => row.split('\t'))
    return value.split(key === 'columns' ? /[,，]/ : '\n')
  }
  if (typeof original === 'number') return Number(value) || 0
  return value
}

export function isTextInput(target) {
  return !!target?.closest?.('input, textarea, select, [contenteditable]:not([contenteditable="false"]), [role="textbox"]')
}

export function shouldCommitInlineEditorOnFocusOut({
  editorContainsRelatedTarget = false,
  editorContainsActiveElement = false,
  documentHasFocus = true,
  nativePicker = false,
  activeElementIsPageRoot = false
} = {}) {
  if (editorContainsRelatedTarget || editorContainsActiveElement) return false
  if (!documentHasFocus) return false
  if (nativePicker && activeElementIsPageRoot) return false
  return true
}

export function shouldIgnoreCanvasClipboard(target) {
  if (target?.closest?.('.el-tree, .el-dialog, .el-message-box, .editable-table')) return true
  if (target?.closest?.('.widget')) return false
  return isTextInput(target)
}

export function paginationState(total, pageSize, currentPage) {
  const count = Math.max(1, Math.ceil((Number(total) || 0) / Math.max(1, Number(pageSize) || 10)))
  const current = Math.max(1, Math.min(Number(currentPage) || 1, count))
  const start = Math.max(1, Math.min(current - 2, count - 6))
  return { count, current, pages: Array.from({ length: Math.min(7, count) }, (_, i) => start + i) }
}

export function widgetBounds(widgets) {
  if (!widgets.length) return null
  const x = Math.min(...widgets.map(w => w.x))
  const y = Math.min(...widgets.map(w => w.y))
  return { x, y, width: Math.max(...widgets.map(w => w.x + w.width)) - x,
    height: Math.max(...widgets.map(w => w.y + w.height)) - y }
}

export function widgetsInRect(widgets, rect) {
  return widgets.filter(w => w.x < rect.x + rect.width && w.x + w.width > rect.x &&
    w.y < rect.y + rect.height && w.y + w.height > rect.y).map(w => w.id)
}

// ---- 控件盒模型：几何是 border-box，边框与内边距会吃掉内容盒空间 ----
// 表格最容易踩这个坑：列宽按 width 摊平后，1px 边框就让 colgroup 比内容盒宽 2px，
// 导出探针会把它记成 render_overflow。这里统一把 style 里的 border/padding 换算出来。
const noInset = () => ({ x: 0, y: 0, top: 0, right: 0, bottom: 0, left: 0 })

function firstLength(value) {
  if (typeof value === 'number') return Number.isFinite(value) ? value : 0
  if (value === undefined || value === null) return 0
  const text = String(value).trim()
  if (!text || /^(none|hidden|normal|initial|inherit|unset)$/i.test(text)) return 0
  const match = text.match(/-?\d*\.?\d+/)
  return match ? Number(match[0]) : 0
}

function expandSides(value) {
  if (typeof value === 'number') return [value, value, value, value]
  if (value === undefined || value === null) return null
  const found = String(value).trim().match(/-?\d*\.?\d+/g)
  if (!found || !found.length) return null
  const parts = found.map(Number)
  if (parts.length === 1) return [parts[0], parts[0], parts[0], parts[0]]
  if (parts.length === 2) return [parts[0], parts[1], parts[0], parts[1]]
  if (parts.length === 3) return [parts[0], parts[1], parts[2], parts[1]]
  return [parts[0], parts[1], parts[2], parts[3]]
}

/** style 的 border + padding → 内容盒收缩量（border-box 语义）。 */
export function styleInset(style = {}) {
  if (!style || typeof style !== 'object') return noInset()
  const sizing = String(style.boxSizing ?? style['box-sizing'] ?? '').trim().toLowerCase()
  if (sizing === 'content-box') return noInset()
  let [top, right, bottom, left] = [0, 0, 0, 0]
  if (style.border !== undefined) {
    const size = firstLength(style.border)
    if (size) [top, right, bottom, left] = [size, size, size, size]
  }
  if (style.borderWidth !== undefined) {
    const sides = expandSides(style.borderWidth)
    if (sides) [top, right, bottom, left] = sides
  }
  let sides = [top, right, bottom, left]
  for (const [key, index] of [['borderTop', 0], ['borderRight', 1], ['borderBottom', 2], ['borderLeft', 3]]) {
    if (style[key] !== undefined) sides[index] = firstLength(style[key])
  }
  ;[top, right, bottom, left] = sides
  if (style.padding !== undefined) {
    const padding = expandSides(style.padding)
    if (padding) [top, right, bottom, left] = [top + padding[0], right + padding[1], bottom + padding[2], left + padding[3]]
  }
  sides = [top, right, bottom, left]
  for (const [key, index] of [['paddingTop', 0], ['paddingRight', 1], ['paddingBottom', 2], ['paddingLeft', 3]]) {
    if (style[key] !== undefined) sides[index] += firstLength(style[key])
  }
  ;[top, right, bottom, left] = sides
  return { x: left + right, y: top + bottom, top, right, bottom, left }
}

/** props.cellPadding → 单元格单边的水平/垂直内边距。 */
export function tableCellPadding(props = {}) {
  const raw = props.cellPadding
  if (raw === undefined || raw === null || raw === '') return { x: 8, y: 8 }
  const sides = expandSides(raw)
  if (!sides) return { x: 8, y: 8 }
  return { x: (sides[3] + sides[1]) / 2, y: (sides[0] + sides[2]) / 2 }
}

/**
 * 表头真实高度：CSS 由 padding + 字号撑开，props.headerHeight 只是声明值。
 * headerHeight=34 配 cellPadding=12 时，真实表头 42px，表格会撑高 8px 并触发溢出。
 * 导出、画布与静态校验都读这一个函数，避免三处各算一套。
 */
export function tableHeaderHeight(props = {}, style = {}) {
  const declared = Number(props.headerHeight) || 34
  const pad = tableCellPadding(props)
  const font = Number(style?.fontSize) || 13
  return Math.max(declared, Math.ceil(pad.y * 2 + font * 1.5))
}

export function tableColumnWidths(widget) {
  const columns = widget.props.columns || []
  if (!columns.length) return []
  const inset = styleInset(widget.style)
  const width = Math.max(1, Number(widget.width || 0) - inset.x)
  const raw = columns.map((_, index) => Math.max(40, Number(widget.props.columnWidths?.[index]) || width / columns.length))
  const total = raw.reduce((sum, item) => sum + item, 0)
  // px 模式：保留声明的像素值（剩余宽度补给最后一列，超宽时等比压缩），供需要精确对齐操作列的列表页使用。
  // 默认仍是 weight 模式，编辑器 GUI 的拖拽列宽依赖它，行为保持不变。
  if (widget.props.columnWidthMode === 'px') {
    if (total <= width) {
      const rest = width - total
      return raw.map((item, index) => (index === raw.length - 1 ? item + rest : item))
    }
  }
  return raw.map(item => item * width / total)
}
