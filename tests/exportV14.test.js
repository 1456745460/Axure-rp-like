import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import {
  buildExportHtml,
  fieldHint,
  fieldStateStyle,
  parseRowAction,
  resolveFieldState,
  rowActionColumnWidth,
  themeCssVariables
} from '../src/utils/exportHtml.js'

let seq = 0

function widget(type, props = {}, overrides = {}) {
  seq += 1
  return {
    id: `w_${type}_${seq}`,
    type,
    x: 0,
    y: 0,
    width: 320,
    height: 40,
    zIndex: 1,
    props,
    style: {},
    ...overrides
  }
}

function makeProject(widgets = [], extra = {}) {
  return {
    name: 'v1.4 导出测试',
    tree: [{ id: 'node_main', type: 'page', label: '首页', pageId: 'page_main', children: [] }],
    pages: [{ id: 'page_main', name: '首页', width: 1440, height: 900, widgets }],
    currentPageId: 'page_main',
    ...extra
  }
}

function twoPageProject() {
  return {
    name: 'v1.4 landing',
    tree: [
      { id: 'node_main', type: 'page', label: '首页', pageId: 'page_main', children: [] },
      { id: 'node_b', type: 'page', label: '项目集', pageId: 'page_b', children: [] }
    ],
    pages: [
      { id: 'page_main', name: '首页', width: 1440, height: 900, widgets: [{ ...widget('text', { text: '首页' }), id: 'w_home' }] },
      { id: 'page_b', name: '项目集', width: 1440, height: 900, widgets: [{ ...widget('text', { text: '项目集' }), id: 'w_projects' }] }
    ],
    currentPageId: 'page_main'
  }
}

test('export keeps quoted CSS values inside the style attribute', () => {
  const style = { fontFamily: 'system-ui, "PingFang SC", sans-serif', color: '#123456' }
  const html = buildExportHtml(makeProject([
    widget('text', { text: '标题' }, { style }),
    widget('input', {}, { style }),
    widget('table', { columns: ['标题'] }, { style })
  ]))
  assert.equal((html.match(/font-family:system-ui, &quot;PingFang SC&quot;, sans-serif;color:#123456/g) || []).length, 3)
  assert.doesNotMatch(html, /style="[^"]*font-family:system-ui, "PingFang SC"/)
})

test('arrow SVG is block-level and cannot add a text baseline to its widget', () => {
  const html = buildExportHtml(makeProject([widget('arrow')]))
  assert.match(html, /class="w-arrow"[^>]*><svg[^>]*style="display:block"/)
})

test('select placeholder gets selected when props.value is empty', () => {
  const html = buildExportHtml(makeProject([
    widget('select', { placeholder: '请选择项目类型', options: ['Vite', 'Webpack'] })
  ]))
  assert.match(html, /<option value="" disabled selected>请选择项目类型<\/option>/)
  assert.doesNotMatch(html, /<option selected>/, 'no option should be preselected')
})

test('select selects the option matching props.value and leaves placeholder unselected', () => {
  const html = buildExportHtml(makeProject([
    widget('select', { placeholder: '请选择', options: ['Vite', 'Webpack'], value: 'Webpack' })
  ]))
  assert.match(html, /<option selected>Webpack<\/option>/)
  assert.match(html, /<option value="" disabled>请选择<\/option>/)
})

test('select keeps the existing dedupe when placeholder equals an option', () => {
  const html = buildExportHtml(makeProject([
    widget('select', { placeholder: '请选择', options: ['请选择', 'Webpack'] })
  ]))
  const select = html.match(/<select[\s\S]*?<\/select>/)[0]
  // 只在 options 里出现一次，不会额外渲染一个重名的 placeholder option。
  assert.equal((select.match(/请选择/g) || []).length, 1)
  assert.doesNotMatch(select, /<option value="" disabled/)
})

test('table cell link renders a real anchor and keeps colour/bold semantics', () => {
  const html = buildExportHtml(makeProject([
    widget('table', {
      columns: ['项目', '状态'],
      rows: [[{ text: '详情', link: '#page-page_b', color: '#059669', bold: true }, '正常']]
    }, { width: 600, height: 200 })
  ]))
  assert.match(html, /<a class="cell-link" href="#page-page_b">详情<\/a>/)
  assert.match(html, /color:#059669/)
  assert.match(html, /font-weight:600/)
  assert.match(html, /\.cell-link \{ color: var\(--fb-primary, #2563eb\); text-decoration: none; cursor: pointer; \}/)
})

test('table cell link to an external url opens in a new window and plain cells stay plain', () => {
  const html = buildExportHtml(makeProject([
    widget('table', {
      columns: ['链接', '说明'],
      rows: [[{ text: '官网', link: 'https://example.com/x?y=1&z=2' }, '纯文本']]
    }, { width: 600, height: 200 })
  ]))
  assert.match(html, /<a class="cell-link" href="https:\/\/example\.com\/x\?y=1&amp;z=2" target="_blank" rel="noopener">官网<\/a>/)
  assert.match(html, /<td style="text-align:left">纯文本<\/td>/)
})

test('executable urls never become links or row actions', () => {
  const html = buildExportHtml(makeProject([
    widget('table', {
      columns: ['危险'],
      rows: [[{ text: '点我', link: 'javascript:alert(1)' }]],
      rowActions: [{ text: '危险动作', action: 'url:javascript:alert(2)' }]
    }, { width: 400, height: 160 })
  ]))
  // 原文仍留在内嵌的项目 JSON 里，但渲染出的链接/动作里不能出现可执行 URL。
  assert.doesNotMatch(html, /href="javascript:/)
  assert.doesNotMatch(html, /data-row-url="javascript:/)
  assert.match(html, /<td style="text-align:left;cursor:pointer">点我<\/td>/)
  assert.match(html, /<span class="row-action is-muted" aria-disabled="true">危险动作<\/span>/)
})

test('table rowActions appends a clickable action column without breaking column counts', () => {
  const html = buildExportHtml(makeProject([
    widget('table', {
      columns: ['名称', '状态'],
      rows: [['A', '正常'], ['B', '停用']],
      rowActions: [
        { text: '编辑', action: 'goto:page_b' },
        { text: '构建', action: 'url:https://ci.example.com/build' },
        { text: '删除' }
      ]
    }, { width: 800, height: 200 })
  ]))
  assert.match(html, /<th class="row-actions-head" style="text-align:left;">操作<\/th>/)
  assert.match(html, /data-row-action="goto" data-row-target="page_b"[^>]*>编辑</)
  assert.match(html, /data-row-action="url" data-row-url="https:\/\/ci\.example\.com\/build"[^>]*>构建</)
  assert.match(html, /<span class="row-action is-muted" aria-disabled="true">删除<\/span>/)
  // 事件委托：goto/url/toggle/back 都接上，且不再触发表格自身 action。
  assert.match(html, /\.row-action\[data-row-action\]/)
  assert.match(html, /type === 'toggle'/)
  assert.match(html, /type === 'back'/)
  assert.match(html, /closest\('\.row-action, \.cell-link'\)/)

  const colgroup = html.match(/<colgroup>([\s\S]*?)<\/colgroup>/)[1]
  const colWidths = [...colgroup.matchAll(/<col style="width:([\d.]+)px"/g)].map((match) => Number(match[1]))
  assert.equal(colWidths.length, 3, 'colgroup = 2 data columns + action column')
  assert.ok(Math.abs(colWidths.reduce((sum, width) => sum + width, 0) - 800) < 0.5, 'total width stays the table width')

  const body = html.match(/<tbody>([\s\S]*?)<\/tbody>/)[1]
  const trs = [...body.matchAll(/<tr>([\s\S]*?)<\/tr>/g)].map((match) => match[1])
  assert.equal(trs.length, 2)
  for (const tr of trs) assert.equal((tr.match(/<td/g) || []).length, 3)
})

test('rowActionsHeader is configurable and a table without rowActions keeps its shape', () => {
  const withHeader = buildExportHtml(makeProject([
    widget('table', {
      columns: ['名称'],
      rows: [['A']],
      rowActionsHeader: 'Actions',
      rowActions: [{ text: '查看', action: 'goto:page_b' }]
    }, { width: 400, height: 160 })
  ]))
  assert.match(withHeader, />Actions</)

  const plain = buildExportHtml(makeProject([
    widget('table', { columns: ['A', 'B'], rows: [['1', '2']] }, { width: 400, height: 160 })
  ]))
  assert.doesNotMatch(plain, /row-actions-head/)
  const colgroup = plain.match(/<colgroup>([\s\S]*?)<\/colgroup>/)[1]
  assert.equal((colgroup.match(/<col /g) || []).length, 2)
})

test('input state/help/error renders the error border and a hint below the control', () => {
  const html = buildExportHtml(makeProject([
    widget('input', { placeholder: '项目名称', state: 'error', error: '项目名称不能为空', help: '2-32 个字符' })
  ]))
  assert.match(html, /class="w-input w-field-control" style="[^"]*border-color:#f56c6c/)
  assert.match(html, /class="w-field-hint" style="position:absolute;top:100%;left:0;margin-top:2px;[^"]*color:#f56c6c[^"]*">项目名称不能为空</)
  assert.doesNotMatch(html, />2-32 个字符</, 'error text wins over help while state=error')
})

test('form states cover success/disabled/readonly plus boolean props and help', () => {
  const success = buildExportHtml(makeProject([widget('input', { state: 'success' })]))
  assert.match(success, /class="w-input w-field-control" style="[^"]*border-color:#67c23a/)

  const disabled = buildExportHtml(makeProject([widget('input', { state: 'disabled' })]))
  assert.match(disabled, /class="w-input w-field-control" style="[^"]*background:#f5f7fa[^"]*color:#a8abb2[^"]*"/)
  assert.match(disabled, /class="w-input w-field-control"[^>]* disabled/)

  const booleanDisabled = buildExportHtml(makeProject([widget('textarea', { disabled: true })]))
  assert.match(booleanDisabled, /class="w-textarea w-field-control"[^>]* disabled/)

  const readonly = buildExportHtml(makeProject([widget('input', { readonly: true })]))
  assert.match(readonly, /class="w-input w-field-control"[^>]* readonly/)
  assert.match(readonly, /background:#f5f7fa/)

  const help = buildExportHtml(makeProject([widget('select', { help: '按项目类型过滤' })]))
  assert.match(help, /class="w-field-hint" style="[^"]*color:#6b7280[^"]*">按项目类型过滤</)

  const selectDisabled = buildExportHtml(makeProject([widget('select', { state: 'disabled' })]))
  assert.match(selectDisabled, /class="w-select w-field-control"[^>]* disabled/)
})

test('project.theme injects :root css variables and numeric tokens become px', () => {
  const html = buildExportHtml(makeProject(
    [widget('button', { text: '保存' }, { style: { color: 'var(--fb-primary)' } })],
    { theme: { primary: '#7c3aed', border: '#e5e7eb', radius: 10, font: '13px' } }
  ))
  assert.match(html, /:root\{--fb-primary:#7c3aed;--fb-border:#e5e7eb;--fb-radius:10px;--fb-font:13px\}/)
  assert.match(html, /\.w-btn \{ border: 1px solid var\(--fb-primary, #409eff\)/)
  assert.match(html, /border-radius: var\(--fb-button-radius, var\(--fb-radius, 4px\)\)/)
  assert.match(html, /font-size: var\(--fb-font, 14px\)/)
  // widget style 里的 var(--fb-primary) 必须原样透传。
  assert.match(html, /color:var\(--fb-primary\)/)

  // 没有 theme 时不注入 :root 令牌，也不影响原有导出。
  const plain = buildExportHtml(makeProject([widget('text', { text: '无主题' })]))
  assert.doesNotMatch(plain, /:root\{--fb-/)
})

test('theme helper skips empty values and keeps colour tokens untouched', () => {
  assert.equal(themeCssVariables(null), '')
  assert.equal(themeCssVariables({ primary: '', radius: '' }), '')
  assert.equal(themeCssVariables({ primary: '#111', radius: '8px', font: 12 }), '--fb-primary:#111;--fb-radius:8px;--fb-font:12px')
})

test('probe option injects the overflow probe while staying off by default', () => {
  const probed = buildExportHtml(makeProject([widget('text', { text: '探针' })]), { probe: true })
  assert.match(probed, /data-render-overflow/)
  assert.match(probed, /requestAnimationFrame/)
  assert.match(probed, /\.page-panel\.active \[data-widget-id\]/)
  assert.match(probed, /box\.scrollHeight - box\.clientHeight/)
  assert.match(probed, /box\.scrollWidth - box\.clientWidth/)
  assert.match(probed, /JSON\.stringify\(rows\)/)
  assert.match(probed, /addEventListener\('load', schedule\)/)

  const plain = buildExportHtml(makeProject([widget('text', { text: '探针' })]))
  assert.doesNotMatch(plain, /data-render-overflow/)

  // bare 截图模式同样带探针。
  const bare = buildExportHtml(makeProject([]), { probe: true, bare: true })
  assert.match(bare, /data-render-overflow/)
})

test('landingPageId sets the first shown page while hash still wins at runtime', () => {
  const project = twoPageProject()
  const landing = buildExportHtml(project, { landingPageId: 'page_b' })
  assert.match(landing, /<section class="page-panel active" id="page-page_b"/)
  assert.match(landing, /var initial = hash \|\| "page_b"/, 'hash keeps priority over landing at runtime')

  // landing 不存在时回落到项目当前页。
  const fallback = buildExportHtml(project, { landingPageId: 'page_missing' })
  assert.match(fallback, /<section class="page-panel active" id="page-page_main"/)
  assert.match(fallback, /var initial = hash \|\| "page_main"/)

  const plain = buildExportHtml(project)
  assert.match(plain, /<section class="page-panel active" id="page-page_main"/)
})

test('field state helpers and rowAction parsing are shared with the canvas renderer', () => {
  assert.equal(resolveFieldState({ state: 'error' }), 'error')
  assert.equal(resolveFieldState({ state: 'success' }), 'success')
  assert.equal(resolveFieldState({ disabled: true }), 'disabled')
  assert.equal(resolveFieldState({ readonly: true }), 'readonly')
  assert.equal(resolveFieldState({}), 'default')
  assert.deepEqual(fieldStateStyle('error'), { borderColor: '#f56c6c' })
  assert.deepEqual(fieldHint({ state: 'error', error: '错误', help: '帮助' }), { text: '错误', color: '#f56c6c' })
  assert.deepEqual(fieldHint({ help: '帮助' }), { text: '帮助', color: '#6b7280' })
  assert.equal(fieldHint({}), null)

  assert.deepEqual(parseRowAction({ action: 'goto:page_x' }), { type: 'goto', target: 'page_x' })
  assert.deepEqual(parseRowAction({ action: 'url:https://a.example.com' }), { type: 'url', target: 'https://a.example.com' })
  assert.deepEqual(parseRowAction({ action: 'toggle:w_1' }), { type: 'toggle', target: 'w_1' })
  assert.deepEqual(parseRowAction({ action: 'back' }), { type: 'back', target: '' })
  assert.equal(parseRowAction({ text: '删除' }), null)
  assert.equal(parseRowAction({ action: 'unknown:x' }), null)
  assert.equal(rowActionColumnWidth(1), 96)
  assert.equal(rowActionColumnWidth(3), 112)
  assert.equal(rowActionColumnWidth(4), 144)
  assert.equal(rowActionColumnWidth(8), 160)
})

test('WidgetView renders the same form states and table action column as the export', () => {
  const source = readFileSync(new URL('../src/components/WidgetView.vue', import.meta.url), 'utf8')
  assert.match(source, /fieldHint, fieldStateStyle, parseRowAction, resolveFieldState/)
  assert.match(source, /function fieldVisual\(w\)/)
  assert.match(source, /function fieldHintNode\(hint\)/)
  assert.match(source, /rowActionsHeader \|\| '操作'/)
  assert.match(source, /parseRowAction\(action\) \? '#2563eb' : '#9ca3af'/)
})
