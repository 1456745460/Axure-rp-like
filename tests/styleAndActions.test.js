import test from 'node:test'
import assert from 'node:assert/strict'
import { createPinia, setActivePinia } from 'pinia'
import { useProjectStore } from '../src/stores/project.js'
import { buildExportHtml, WIDGET_BOX_MODELS } from '../src/utils/exportHtml.js'
import { blockedStyleKeys, cssValue, styleToCssText, styleToObject } from '../src/utils/style.js'

function setup() {
  setActivePinia(createPinia())
  return useProjectStore()
}

test('style contract passes arbitrary CSS through and blocks canvas geometry', () => {
  assert.equal(styleToCssText({ padding: 0, boxShadow: '0 2px 8px #0003', letterSpacing: 2 }), 'padding:0px;box-shadow:0 2px 8px #0003;letter-spacing:2px')
  assert.equal(styleToCssText({ lineHeight: 1.6, opacity: 0.5 }), 'line-height:1.6;opacity:0.5')
  assert.deepEqual(blockedStyleKeys({ width: 10, top: 2, padding: 4 }), ['width', 'top'])
  assert.equal(styleToCssText({ position: 'fixed', left: 0, width: 10, height: 20, zIndex: 3 }), '')
  assert.equal(cssValue('fontSize', 14), '14px')
  assert.equal(cssValue('fontWeight', 600), '600')
  assert.deepEqual(styleToObject({ borderRadius: 8, padding: '0 12px' }), { borderRadius: '8px', padding: '0 12px' })
})

test('card with empty title and content renders no placeholder copy', () => {
  const store = setup()
  const card = store.addWidgetFromLibrary('card', 0, 0)
  store.updateWidget(card.id, { props: { title: '', content: '' }, style: { padding: 0 } })
  const html = buildExportHtml(store.toJSON())
  assert.ok(!html.includes('卡片标题'))
  assert.ok(!html.includes('这里是卡片内容描述。'))
  assert.ok(html.includes('padding:0'), 'card padding must reach the export')
})

test('agent style survives export for text, card and tag', () => {
  const store = setup()
  const text = store.addWidgetFromLibrary('text', 0, 0)
  store.updateWidget(text.id, { props: { text: '指标', verticalAlign: 'middle' }, style: { padding: '2px 0', lineHeight: 1.2 } })
  const card = store.addWidgetFromLibrary('card', 0, 0)
  store.updateWidget(card.id, { style: { padding: 0, boxShadow: 'none', fontFamily: 'Georgia' } })
  const html = buildExportHtml(store.toJSON())
  assert.ok(html.includes('padding:2px 0'))
  assert.ok(html.includes('line-height:1.2'))
  assert.ok(html.includes('font-family:Georgia'))
  assert.ok(html.includes('box-shadow:none'))
  assert.ok(html.includes('flex-direction:column;justify-content:center'), 'verticalAlign middle should center text')
})

test('widget box models are exposed for the CLI', () => {
  assert.equal(WIDGET_BOX_MODELS.text.lineHeight, 1.5)
  assert.equal(WIDGET_BOX_MODELS.text.padding, '4px 0')
  assert.equal(WIDGET_BOX_MODELS.card.padding, '12px')
})

test('export options drop the outline, page title and auto zoom', () => {
  const store = setup()
  const html = buildExportHtml(store.toJSON(), { showOutline: false, showPageTitle: false, fit: false })
  assert.ok(!html.includes('class="sidebar"'))
  assert.ok(!html.includes('<div class="page-title">'))
  assert.ok(html.includes('var FIT_ENABLED = false'))
  assert.ok(html.includes('layout no-outline'))
})

test('widget actions become data attributes and a delegated handler', () => {
  const store = setup()
  const second = store.addPage(null, '项目集').page
  const button = store.addWidgetFromLibrary('button', 0, 0)
  store.updateWidget(button.id, { props: { text: '新增项目' }, action: { type: 'goto', targetId: second.id } })
  const panel = store.addWidgetFromLibrary('card', 0, 0)
  store.updateWidget(panel.id, { action: { type: 'toggle', targetId: button.id } })
  const html = buildExportHtml(store.toJSON())
  assert.match(html, new RegExp(`data-action="goto" data-action-target="${second.id}"`))
  assert.match(html, /data-action="toggle"/)
  assert.ok(html.includes('hashchange'))
  assert.ok(html.includes("type === 'goto'"))
})

test('editing a table cell object keeps its colour and link metadata', () => {
  const store = setup()
  const table = store.addWidgetFromLibrary('table', 0, 0)
  store.updateWidget(table.id, { props: { rows: [[{ text: '正常', color: '#059669', link: true }, 'B']] } })
  store.updateTableCell(table.id, 0, 0, '异常')
  const cell = store.currentPage.widgets.find(widget => widget.id === table.id).props.rows[0][0]
  assert.deepEqual(cell, { text: '异常', color: '#059669', link: true })
})
