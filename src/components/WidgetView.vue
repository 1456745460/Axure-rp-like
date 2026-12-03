<template><component :is="renderWidget(widget, geometry)" /></template>

<script setup>
import { defineComponent, h, onMounted, ref, watch } from 'vue'
import { ElInputNumber, ElSlider, ElRate, ElDatePicker, ElTimePicker, ElPagination, ElBreadcrumb, ElBreadcrumbItem, ElSteps, ElStep } from 'element-plus'
import { renderArrowSvg, renderConnectorSvg, renderFeedbackHtml, fieldHint, fieldStateStyle, parseRowAction, resolveFieldState, INLINE_ICON_STYLE, tableVariant } from '@/utils/exportHtml'
import { renderIconSvg } from '@/utils/icons'
import { styleToObject } from '@/utils/style'
import { sanitizeHtmlContent } from '@/utils/htmlContent'
import { connectorGeometry } from '@/utils/connector'

defineProps({ widget: { type: Object, required: true }, geometry: Object })

// Shadow DOM 隔离：用户写的 <style> 只作用于容器内部，不会改到编辑器面板或别的控件。
// 导出的场景由 props.scope 生成 data-html-scope 前缀，两边视觉一致。
// 内容由净化后的 innerHTML 注入，跟随 props.html 重绘。
const HtmlContent = defineComponent({
  name: 'HtmlContent',
  props: { html: { type: String, default: '' }, style: { type: Object, default: () => ({}) } },
  setup(props) {
    const host = ref(null)
    function paint() {
      if (!host.value) return
      const root = host.value.shadowRoot || host.value.attachShadow({ mode: 'open' })
      root.innerHTML = `<style>:host{display:block;width:100%;height:100%;}</style>${sanitizeHtmlContent(props.html)}`
    }
    onMounted(paint)
    watch(() => props.html, paint)
    return () => h('div', { ref: host, style: props.style })
  }
})

function innerStyle(w, user) {
  return {
    width: '100%',
    height: '100%',
    whiteSpace: 'pre-wrap',
    overflowWrap: 'anywhere',
    boxSizing: 'border-box',
    overflow: 'hidden',
    display: 'flex',
    alignItems: 'center',
    // 任意 CSS 键透传，与导出一致；用户设置永远覆盖组件默认。
    ...user,
    justifyContent:
      user.textAlign === 'center' ? 'center' : user.textAlign === 'right' ? 'flex-end' : 'flex-start',
    padding: user.padding ?? '0 8px',
    userSelect: 'none',
    pointerEvents: 'none'
  }
}

// 内联图标：与导出共用 INLINE_ICON_STYLE，renderIconSvg 出的是 100% 宽高的 svg。
function iconNode(name, extraStyle = {}) {
  const icon = String(name || '').trim()
  if (!icon) return null
  return h('span', {
    class: 'widget-inline-icon',
    'aria-hidden': 'true',
    style: { ...INLINE_ICON_STYLE, ...extraStyle },
    innerHTML: renderIconSvg(icon)
  })
}

// 表单态（state/help/error）的视觉规则全部来自 exportHtml.js，画布与导出同源。
function fieldVisual(w) {
  const state = resolveFieldState(w.props || {})
  return { state, visuals: fieldStateStyle(state), hint: fieldHint(w.props || {}) }
}

// 提示文案绝对定位在控件框下方，不参与盒模型；包层需要放开 overflow 才看得见。
function fieldHintNode(hint) {
  if (!hint) return null
  return h('div', {
    class: 'field-hint',
    style: {
      position: 'absolute',
      top: '100%',
      left: 0,
      marginTop: '2px',
      fontSize: '11px',
      lineHeight: 1.4,
      color: hint.color,
      maxWidth: '100%',
      whiteSpace: 'pre-wrap',
      wordBreak: 'break-word'
    }
  }, hint.text)
}

function fieldBox(user, field, extra) {
  return {
    position: 'relative',
    overflow: field.hint ? 'visible' : 'hidden',
    border: `1px solid ${field.visuals.borderColor || '#dcdfe6'}`,
    borderRadius: user.borderRadius || '4px',
    background: field.visuals.background || '#fff',
    ...extra
  }
}

function renderWidget(w, geometry) {
  const user = styleToObject(w.style || {})
  const style = innerStyle(w, user)
  const text = w.props?.text ?? ''

  switch (w.type) {
    case 'connector': {
      const route = geometry || connectorGeometry(w, new Map())
      return { render: () => h('div', {
        style: { width: '100%', height: '100%', color: '#303133', ...user, pointerEvents: 'none' },
        innerHTML: route ? renderConnectorSvg(route, !!geometry) : ''
      }) }
    }
    case 'arrow':
    case 'icon':
      return {
        render: () => h('div', {
          style: { ...style, padding: user.padding ?? 0, color: user.color || (w.type === 'icon' ? '#409eff' : '#303133') },
          innerHTML: w.type === 'arrow' ? renderArrowSvg(w) : renderIconSvg(w.props?.icon)
        })
      }
    case 'button': {
      // 与导出同规则：有 icon 时不再补「按钮」文案，iconOnly 只留图标。
      const iconName = w.props?.icon
      const icon = iconName
        ? h('span', {
            style: { display: 'inline-flex', width: '1em', height: '1em', flex: '0 0 auto' },
            innerHTML: renderIconSvg(iconName)
          })
        : null
      const label = w.props?.iconOnly === true ? '' : (text || (icon ? '' : '按钮'))
      const children = icon
        ? (w.props.iconPosition === 'right' ? [label, icon] : [icon, label])
        : [label]
      return {
        render: () =>
          h(
            'button',
            {
              style: {
                ...style,
                border: '1px solid transparent',
                background: user.background || '#409eff',
                color: user.color || '#fff',
                borderRadius: user.borderRadius || '4px',
                gap: '6px',
                justifyContent: 'center',
                cursor: 'default'
              }
            },
            children.filter((child) => child !== '')
          )
      }
    }
    case 'text':
      return {
        render: () =>
          h('div', {
            title: w.props?.ellipsis === true ? text : undefined,
            style: {
              ...style,
              display: 'block',
              lineHeight: user.lineHeight ?? 1.5,
              padding: user.padding ?? '4px 0',
              ...(w.props?.ellipsis === true
                ? { whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }
                : {})
            }
          }, text || '文本')
      }
    case 'link':
      return {
        render: () =>
          h(
            'span',
            { style: { ...style, color: user.color || '#409eff', textDecoration: user.textDecoration || 'none' } },
            text || '链接'
          )
      }
    case 'image':
      return {
        render: () =>
          h(
            'div',
            {
              style: {
                ...style,
                justifyContent: 'center',
                background: '#f3f4f6',
                border: '1px dashed #d1d5db',
                color: '#9ca3af',
                fontSize: '12px',
                padding: user.padding ?? 0
              }
            },
            w.props?.src
              ? h('img', {
                  src: w.props.src,
                  style: { maxWidth: '100%', maxHeight: '100%', objectFit: 'contain', pointerEvents: 'none' }
                })
              : '图片占位'
          )
      }
    case 'input': {
      const field = fieldVisual(w)
      return {
        render: () =>
          h('div', {
            style: {
              ...style,
              ...fieldBox(user, field, {
                color: field.visuals.color || '#c0c4cc',
                padding: user.padding ?? '0 12px'
              })
            }
          }, [w.props?.value || w.props?.placeholder || '请输入', fieldHintNode(field.hint)])
      }
    }
    case 'textarea': {
      const field = fieldVisual(w)
      return {
        render: () =>
          h(
            'div',
            {
              style: {
                ...style,
                ...fieldBox(user, field, {
                  color: field.visuals.color || '#c0c4cc',
                  alignItems: 'flex-start',
                  padding: user.padding ?? '8px 12px'
                })
              }
            },
            [w.props?.value || w.props?.placeholder || '请输入多行文本', fieldHintNode(field.hint)]
          )
      }
    }
    case 'select': {
      // 与导出一致：props.value 命中选项时显示该项，否则显示 placeholder。
      const field = fieldVisual(w)
      const options = Array.isArray(w.props?.options) ? w.props.options : []
      const rawValue = w.props?.value === null || w.props?.value === undefined ? '' : String(w.props.value)
      const matched = rawValue && options.map(String).includes(rawValue) ? rawValue : ''
      return {
        render: () =>
          h(
            'div',
            {
              style: {
                ...style,
                ...fieldBox(user, field, {
                  justifyContent: 'space-between',
                  padding: user.padding ?? '0 12px',
                  color: field.visuals.color || (matched ? '#303133' : '#a8abb2')
                })
              }
            },
            [h('span', matched || w.props?.placeholder || '请选择'), h('span', '▾'), fieldHintNode(field.hint)]
          )
      }
    }
    case 'checkbox':
      return {
        render: () =>
          h('div', { style: { ...style, gap: '6px', justifyContent: 'flex-start' } }, [
            h('span', {
              style: {
                width: '14px',
                height: '14px',
                border: '1px solid #dcdfe6',
                borderRadius: '2px',
                background: w.props?.checked ? '#409eff' : '#fff',
                flexShrink: 0
              }
            }),
            h('span', text || '复选框')
          ])
      }
    case 'radio':
      return {
        render: () =>
          h('div', { style: { ...style, gap: '6px', justifyContent: 'flex-start' } }, [
            h('span', {
              style: {
                width: '14px',
                height: '14px',
                border: '1px solid #dcdfe6',
                borderRadius: '50%',
                background: w.props?.checked ? '#409eff' : '#fff',
                flexShrink: 0
              }
            }),
            h('span', text || '单选')
          ])
      }
    case 'switch':
      return {
        render: () =>
          h('div', { style: { ...style, gap: '8px', justifyContent: 'flex-start' } }, [
            h('span', {
              style: {
                width: '40px',
                height: '20px',
                borderRadius: '10px',
                background: w.props?.checked ? '#409eff' : '#d1d5db',
                position: 'relative',
                flexShrink: 0
              }
            }, [
              h('span', {
                style: {
                  position: 'absolute',
                  width: '16px',
                  height: '16px',
                  borderRadius: '50%',
                  background: '#fff',
                  top: '2px',
                  left: w.props?.checked ? '22px' : '2px'
                }
              })
            ]),
            h('span', text || '开关')
          ])
      }
    case 'tag':
      return {
        render: () =>
          h(
            'span',
            {
              style: {
                ...style,
                justifyContent: 'center',
                background: user.background || '#ecf5ff',
                color: user.color || '#409eff',
                border: '1px solid #d9ecff',
                borderRadius: user.borderRadius || '4px',
                fontSize: user.fontSize || '12px',
                gap: w.props?.icon ? '4px' : undefined
              }
            },
            w.props?.icon ? [iconNode(w.props.icon), text || '标签'] : text || '标签'
          )
      }
    case 'divider':
      return {
        render: () =>
          h('div', {
            style: {
              ...style,
              padding: user.padding ?? 0,
              border: user.border ?? 'none',
              borderTop: '1px solid #e5e7eb',
              height: '0',
              alignSelf: 'center',
              marginTop: `${Math.max(0, (w.height - 1) / 2)}px`
            }
          })
      }
    case 'card': {
      // title/content 的 "" 表示“不要这段文字”，所以用 ?? 而不是 ||；
      // 两者都为空时只留一个空白容器，不再回退成占位文案。
      const cardTitle = w.props?.title ?? '卡片标题'
      const cardContent = w.props?.content ?? '卡片内容'
      const children = []
      if (cardTitle !== '') {
        children.push(h('div', {
          style: { fontWeight: user.fontWeight || 600, marginBottom: cardContent === '' ? 0 : '8px' }
        }, cardTitle))
      }
      if (cardContent !== '') {
        children.push(h('div', { style: { color: user.color || '#6b7280', fontSize: '13px', whiteSpace: 'pre-wrap' } }, cardContent))
      }
      return {
        render: () =>
          h(
            'div',
            {
              style: {
                ...style,
                display: 'block',
                background: user.background || '#fff',
                border: user.border || '1px solid #e5e7eb',
                borderRadius: user.borderRadius || '8px',
                padding: user.padding ?? '12px',
                boxShadow: user.boxShadow || '0 1px 3px rgba(0,0,0,.06)',
                alignItems: 'stretch'
              }
            },
            children
          )
      }
    }
    case 'table': {
      const columns = w.props?.columns || ['列1', '列2', '列3']
      const rows = w.props?.rows || []
      const rowActions = Array.isArray(w.props?.rowActions)
        ? w.props.rowActions.filter((item) => item && typeof item === 'object')
        : []
      // 画布与导出同一套外观：variant=bordered 全描边，plain 只留行分隔线，zebra 再加斑马底。
      const variant = tableVariant(w.props)
      const borderColor = w.props?.borderColor || '#e5e7eb'
      const dividerOff = w.props?.rowDivider === false
      const cellPadding = w.props?.cellPadding === undefined || w.props?.cellPadding === null || w.props?.cellPadding === ''
        ? '6px 8px'
        : (typeof w.props.cellPadding === 'number' ? `${w.props.cellPadding}px` : String(w.props.cellPadding))
      const headerBackground = w.props?.headerBackground === undefined
        ? (variant === 'bordered' ? '#f9fafb' : 'transparent')
        : (w.props.headerBackground || 'transparent')
      const cellBorder = (side) => {
        if (variant === 'bordered') return `1px solid ${borderColor}`
        if (dividerOff) return undefined
        return side === 'bottom' ? `1px solid ${borderColor}` : undefined
      }
      const rowStripe = (index) => (variant === 'zebra' && index % 2 === 1 ? '#f9fafb' : undefined)
      // 画布与导出同样在表尾追加操作列：单元格 link 显示为主色，动作按钮保持静态小字样式。
      const canvasCell = (cell, rowIndex) => {
        const item = cell && typeof cell === 'object' ? cell : null
        const ellipsis = item?.ellipsis === true
        let content = item ? String(item.text ?? '') : String(cell ?? '')
        // 与导出同规则：tag 把颜色/底色收进胶囊，icon 前置图标，ellipsis 单行省略。
        if (item?.icon) {
          content = h('span', { style: { display: 'inline-flex', alignItems: 'center', gap: '4px', maxWidth: '100%' } }, [
            h('span', { style: { display: 'inline-flex', width: '1em', height: '1em', flex: '0 0 auto' }, innerHTML: renderIconSvg(item.icon) }),
            h('span', content)
          ])
        }
        if (item?.tag) {
          content = h('span', {
            style: {
              display: 'inline-flex',
              alignItems: 'center',
              height: '22px',
              padding: '0 8px',
              borderRadius: '6px',
              fontSize: '12px',
              fontWeight: 500,
              whiteSpace: 'nowrap',
              background: item.background || '#f2f4f8',
              color: item.color || '#475467'
            }
          }, content)
        }
        return h('td', {
          title: ellipsis ? String(item?.text ?? '') : undefined,
          style: {
            borderTop: cellBorder('top'),
            borderLeft: cellBorder('left'),
            borderRight: cellBorder('right'),
            borderBottom: cellBorder('bottom'),
            padding: cellPadding,
            textAlign: item && item.align,
            color: item && !item.tag ? (item.color || (item.link ? '#2563eb' : undefined)) : undefined,
            background: item && !item.tag ? (item.background || rowStripe(rowIndex)) : rowStripe(rowIndex),
            fontWeight: item && item.bold ? 600 : undefined,
            whiteSpace: ellipsis ? 'nowrap' : undefined,
            overflow: ellipsis ? 'hidden' : undefined,
            textOverflow: ellipsis ? 'ellipsis' : undefined
          }
        }, content)
      }
      const headCellStyle = {
        borderTop: cellBorder('top'),
        borderLeft: cellBorder('left'),
        borderRight: cellBorder('right'),
        borderBottom: cellBorder('bottom'),
        padding: cellPadding,
        background: headerBackground,
        textAlign: 'left'
      }
      const headCells = columns.map((c) => h('th', { style: { ...headCellStyle } }, c))
      if (rowActions.length) {
        headCells.push(h('th', { style: { ...headCellStyle, whiteSpace: 'nowrap' } }, w.props?.rowActionsHeader || '操作'))
      }
      return {
        render: () =>
          h(
            'div',
            { style: { ...style, display: 'block', padding: user.padding ?? 0, background: user.background || '#fff' } },
            h('table', {
              style: { width: '100%', height: '100%', borderCollapse: 'collapse', fontSize: '12px' }
            }, [
              h('thead', [h('tr', headCells)]),
              h(
                'tbody',
                rows.map((r, rowIndex) => {
                  const cells = columns.map((_, index) => canvasCell(Array.isArray(r) ? r[index] : undefined, rowIndex))
                  if (rowActions.length) {
                    cells.push(h('td', {
                      style: {
                        borderTop: cellBorder('top'),
                        borderLeft: cellBorder('left'),
                        borderRight: cellBorder('right'),
                        borderBottom: cellBorder('bottom'),
                        padding: cellPadding,
                        background: rowStripe(rowIndex),
                        whiteSpace: 'nowrap'
                      }
                    },
                      rowActions.map((action) => h('span', {
                        style: {
                          display: 'inline-block',
                          marginRight: '10px',
                          fontSize: '12px',
                          lineHeight: 1.4,
                          color: parseRowAction(action) ? '#2563eb' : '#9ca3af'
                        }
                      }, String(action.text ?? '')))))
                  }
                  return h('tr', cells)
                })
              )
            ])
          )
      }
    }
    case 'tabs': {
      const tabs = w.props?.tabs || ['标签一', '标签二']
      const active = Number(w.props?.active || 0)
      return {
        render: () =>
          h(
            'div',
            {
              style: {
                ...style,
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'stretch',
                padding: user.padding ?? 0,
                background: user.background || '#fff',
                border: user.border || '1px solid #e5e7eb',
                borderRadius: user.borderRadius || '4px',
                justifyContent: 'flex-start'
              }
            },
            [
              h(
                'div',
                {
                  style: {
                    display: 'flex',
                    height: '36px',
                    borderBottom: '1px solid #e5e7eb',
                    flexShrink: 0
                  }
                },
                tabs.map((t, i) =>
                  h(
                    'span',
                    {
                      style: {
                        padding: '0 14px',
                        display: 'flex',
                        alignItems: 'center',
                        fontSize: '13px',
                        color: i === active ? '#409eff' : '#6b7280',
                        borderBottom: i === active ? '2px solid #409eff' : '2px solid transparent'
                      }
                    },
                    t
                  )
                )
              ),
              h(
                'div',
                { style: { padding: '12px', color: '#6b7280', fontSize: '13px', flex: 1 } },
                w.props?.content || '标签内容区域'
              )
            ]
          )
      }
    }
    case 'alert':
    case 'dialog':
    case 'loading':
    case 'message':
    case 'messagebox':
      return { render: () => h('div', { style: { ...style, padding: 0, display: 'block' }, innerHTML: renderFeedbackHtml(w) }) }
    case 'progress': {
      const pct = Number(w.props?.percentage ?? 50)
      return {
        render: () =>
          h('div', { style: { ...style, gap: '8px', padding: '0 4px' } }, [
            h(
              'div',
              {
                style: {
                  flex: 1,
                  height: '8px',
                  background: '#e5e7eb',
                  borderRadius: '4px',
                  overflow: 'hidden'
                }
              },
              h('div', {
                style: { width: `${pct}%`, height: '100%', background: '#409eff' }
              })
            ),
            h('span', { style: { fontSize: '12px', color: '#6b7280', flexShrink: 0 } }, `${pct}%`)
          ])
      }
    }
    case 'avatar':
      return {
        render: () =>
          h(
            'div',
            {
              style: {
                ...style,
                justifyContent: 'center',
                borderRadius: '50%',
                background: w.style?.background || '#c0c4cc',
                color: w.style?.color || '#fff',
                padding: 0
              }
            },
            w.props?.text || 'U'
          )
      }
    case 'number':
      return { render: () => h(ElInputNumber, { modelValue: Number(w.props.value), min: w.props.min, max: w.props.max, style: { width: '100%', height: '100%' } }) }
    case 'slider':
      return { render: () => h('div', { style: { ...style, padding: '0 12px' } }, [h(ElSlider, { modelValue: Number(w.props.value), min: w.props.min, max: w.props.max })]) }
    case 'rate':
      return { render: () => h(ElRate, { modelValue: Number(w.props.value), style: { height: '100%' } }) }
    case 'date':
    case 'time':
      return { render: () => h(w.type === 'date' ? ElDatePicker : ElTimePicker, { modelValue: w.props.value || '', placeholder: w.props.placeholder, valueFormat: w.type === 'date' ? 'YYYY-MM-DD' : 'HH:mm:ss', style: { width: '100%', height: '100%' } }) }
    case 'pagination':
      return { render: () => h(ElPagination, { total: w.props.total, pageSize: w.props.pageSize, currentPage: w.props.currentPage, 'onUpdate:currentPage': () => {}, pagerCount: 5, layout: 'prev, pager, next', background: true, style: { height: '100%' } }) }
    case 'breadcrumb':
      return { render: () => h(ElBreadcrumb, { separator: '/', style: { ...style, padding: 0 } }, { default: () => w.props.items.map(item => h(ElBreadcrumbItem, {}, { default: () => item })) }) }
    case 'steps':
      return { render: () => h(ElSteps, { active: Number(w.props.active), style: { width: '100%', height: '100%' } }, { default: () => w.props.items.map(item => h(ElStep, { title: item })) }) }
    case 'container':
      return {
        render: () =>
          h('div', {
            style: {
              ...style,
              background: w.style?.background || '#fafafa',
              border: '1px dashed #d1d5db',
              borderRadius: '4px',
              padding: 0
            }
          })
      }
    case 'html':
      return {
        render: () => h(HtmlContent, {
          html: w.props?.html ?? '',
          style: {
            ...style,
            display: 'block',
            whiteSpace: 'normal',
            padding: user.padding ?? 0
          }
        })
      }
    default:
      return { render: () => h('div', { style }, text || w.type) }
  }
}

</script>

<style>
.prototype-loading-spinner { width:32px; height:32px; border:3px solid #d9ecff; border-top-color:#409eff; border-radius:50%; animation:prototype-spin 1s linear infinite; }
@keyframes prototype-spin { to { transform:rotate(360deg); } }
</style>
