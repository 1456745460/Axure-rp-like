import test from 'node:test'
import assert from 'node:assert/strict'
import { createPinia, setActivePinia } from 'pinia'
import { useProjectStore } from '../src/stores/project.js'
import {
  TABLE_VARIANTS,
  WIDGET_BOX_MODELS,
  buildExportHtml,
  tableVariant,
  themeCssVariables,
  themeStyleObject
} from '../src/utils/exportHtml.js'
import { htmlScopeToken, scopeHtmlContent, sanitizeHtmlContent } from '../src/utils/htmlContent.js'
import { serializeProjectDocument } from '../src/utils/projectFile.js'

function setup() {
  setActivePinia(createPinia())
  return useProjectStore()
}

function exportOne(widget, projectPatch = {}) {
  const store = setup()
  const created = store.addWidgetFromLibrary(widget.type, 0, 0)
  store.updateWidget(created.id, {
    ...(widget.props ? { props: widget.props } : {}),
    ...(widget.style ? { style: widget.style } : {})
  })
  return buildExportHtml({ ...store.toJSON(), ...projectPatch }, { bare: true })
}

// ---------------------------------------------------------------- table variants

test('table variant defaults to bordered and keeps the old markup', () => {
  const html = exportOne({ type: 'table', props: { columns: ['名称'], rows: [['a']] } })
  assert.match(html, /<table class="export-table">/)
  assert.doesNotMatch(html, /<table class="export-table v-/)
  assert.doesNotMatch(html, /row-divider-off"/)
})

test('plain and zebra tables drop the vertical borders', () => {
  for (const variant of ['plain', 'zebra']) {
    const html = exportOne({ type: 'table', props: { columns: ['名称'], rows: [['a']], variant } })
    assert.match(html, new RegExp(`<table class="export-table v-${variant}">`))
  }
  assert.deepEqual(TABLE_VARIANTS, ['bordered', 'plain', 'zebra'])
  assert.equal(tableVariant({}), 'bordered')
  assert.equal(tableVariant({ variant: 'ZEBRA' }), 'zebra')
  assert.equal(tableVariant({ variant: 'nope' }), 'bordered')
})

test('table appearance props become css variables on the wrapper', () => {
  const html = exportOne({
    type: 'table',
    props: {
      columns: ['名称'],
      rows: [['a']],
      variant: 'plain',
      borderColor: '#cbd5e1',
      headerBackground: '',
      cellPadding: 6,
      rowDivider: false
    }
  })
  assert.match(html, /--tb-border:#cbd5e1/)
  assert.match(html, /--tb-header-bg:transparent/)
  assert.match(html, /--tb-pad:6px/)
  assert.match(html, /class="export-table v-plain row-divider-off"/)
  // 样式表里 plain/zebra 只留行分隔线
  assert.match(html, /table\.export-table\.v-plain th/)
  assert.match(html, /border-bottom: 1px solid var\(--tb-border/)
})

test('table box model mentions the variant so agents can discover it', () => {
  assert.match(WIDGET_BOX_MODELS.table.note, /variant/)
})

// ---------------------------------------------------------------- inline icons

test('button accepts props.icon and keeps the label', () => {
  const html = exportOne({ type: 'button', props: { text: '搜索', icon: 'Search' } })
  assert.match(html, /class="w-btn"/)
  assert.match(html, /class="w-inline-icon"/)
  assert.match(html, /<svg /)
  assert.match(html, /搜索/)
})

test('input renders prefix and suffix icons and reserves their padding', () => {
  const html = exportOne({ type: 'input', props: { placeholder: '搜索', icon: 'Search', suffixIcon: 'Close' } })
  assert.match(html, /class="w-field-icon"[^>]*left:10px/)
  assert.match(html, /class="w-field-icon"[^>]*right:10px/)
  assert.match(html, /padding-left:32px;padding-right:32px/)
})

test('select only renders a prefix icon (the native arrow owns the right side)', () => {
  const html = exportOne({ type: 'select', props: { options: ['A'], icon: 'Filter', suffixIcon: 'Close' } })
  assert.match(html, /class="w-field-icon"[^>]*left:10px/)
  assert.doesNotMatch(html, /right:10px/)
})

test('a widget without props.icon renders no icon markup', () => {
  const html = exportOne({ type: 'button', props: { text: '保存' } })
  assert.doesNotMatch(html, /w-inline-icon|w-field-icon/)
})

// ---------------------------------------------------------------- html scoping

test('scopeHtmlContent prefixes every selector with the widget scope', () => {
  const scoped = scopeHtmlContent(
    '<div class="tl">x</div><style>.tl{padding:8px}body{background:red}.a,.b{color:#f00}</style>',
    'html-w1'
  )
  assert.match(scoped, /\[data-html-scope="html-w1"\] \.tl\{padding:8px\}/)
  assert.match(scoped, /\[data-html-scope="html-w1"\]\{background:red\}/)
  assert.match(scoped, /\[data-html-scope="html-w1"\] \.a,\[data-html-scope="html-w1"\] \.b\{color:#f00\}/)
})

test('scopeHtmlContent recurses into @media and leaves @keyframes alone', () => {
  const scoped = scopeHtmlContent(
    '<style>@media (max-width:600px){.tl{padding:2px}}@keyframes spin{to{transform:rotate(1turn)}}</style>',
    'html-w2'
  )
  assert.match(scoped, /@media \(max-width:600px\)\{\[data-html-scope="html-w2"\] \.tl\{padding:2px\}\}/)
  assert.match(scoped, /@keyframes spin\{to\{transform:rotate\(1turn\)\}\}/)
})

test('scopeHtmlContent still sanitizes scripts and on* handlers', () => {
  const scoped = scopeHtmlContent('<div onclick="x()">a</div><script>alert(1)</script>', 'html-w3')
  assert.doesNotMatch(scoped, /script|onclick/i)
  assert.equal(sanitizeHtmlContent('<div>a</div>'), '<div>a</div>')
})

test('htmlScopeToken keeps ids safe for an attribute selector', () => {
  assert.equal(htmlScopeToken('w_1-2'), 'html-w_1-2')
  assert.equal(htmlScopeToken('a b"c'), 'html-a-b-c')
  assert.equal(htmlScopeToken(''), 'html-html')
})

test('props.scope wraps the fragment in a scoped style and adds the attribute', () => {
  const html = exportOne({
    type: 'html',
    props: { scope: true, html: '<div class="tl">x</div><style>.tl{padding:8px}</style>' }
  })
  assert.match(html, /class="w-html" data-html-scope="html-w_/)
  assert.match(html, /\[data-html-scope="html-w_[^"]*"\] \.tl\{padding:8px\}/)
})

test('without props.scope the html style stays global (backwards compatible)', () => {
  const html = exportOne({ type: 'html', props: { html: '<div class="tl">x</div><style>.tl{padding:8px}</style>' } })
  assert.doesNotMatch(html, /data-html-scope/)
  assert.match(html, /<style>\.tl\{padding:8px\}<\/style>/)
})

// ---------------------------------------------------------------- theme tokens

test('theme exposes component-level radius and height tokens', () => {
  const theme = { primary: '#7c3aed', buttonRadius: 10, controlRadius: '8px', controlHeight: 36, buttonHeight: 44 }
  assert.equal(
    themeCssVariables(theme),
    '--fb-primary:#7c3aed;--fb-button-radius:10px;--fb-control-radius:8px;--fb-button-height:44px;--fb-control-height:36px'
  )
  assert.deepEqual(themeStyleObject({ buttonRadius: 10 }), { '--fb-button-radius': '10px' })
  assert.deepEqual(themeStyleObject(null), {})
})

test('exported controls consume the component radius tokens', () => {
  const html = exportOne({ type: 'button', props: { text: 'x' } }, { theme: { buttonRadius: 10, controlRadius: 8 } })
  assert.match(html, /\.w-btn \{[^}]*border-radius: var\(--fb-button-radius, var\(--fb-radius, 4px\)\)/)
  assert.match(html, /\.w-input, \.w-textarea, \.w-select \{[^}]*border-radius: var\(--fb-control-radius, var\(--fb-radius, 4px\)\)/)
})

// ---------------------------------------------------------------- project file round-trip

test('serializeProjectDocument keeps theme and defaultStyles written by the CLI', () => {
  const document = serializeProjectDocument({
    name: 'app',
    tree: [],
    pages: [{ id: 'page_1', name: '首页', width: 1440, height: 900, widgets: [] }],
    currentPageId: 'page_1',
    theme: { primary: '#2563eb', controlHeight: 36 },
    defaultStyles: { button: { borderRadius: 8 } },
    id: 'library-42'
  })
  assert.deepEqual(document.theme, { primary: '#2563eb', controlHeight: 36 })
  assert.deepEqual(document.defaultStyles, { button: { borderRadius: 8 } })
  assert.equal(document.id, undefined)
})

test('serializeProjectDocument omits empty theme/defaultStyles', () => {
  const document = serializeProjectDocument({
    name: 'app',
    tree: [],
    pages: [{ id: 'page_1', name: '首页', width: 1440, height: 900, widgets: [] }],
    currentPageId: 'page_1',
    theme: null,
    defaultStyles: {}
  })
  assert.equal('theme' in document, false)
  assert.equal('defaultStyles' in document, false)
})

test('store round-trips theme and defaultStyles through loadProject', () => {
  const store = setup()
  store.loadProject({
    name: 'app',
    tree: [],
    pages: [{ id: 'page_1', name: '首页', width: 1440, height: 900, widgets: [] }],
    currentPageId: 'page_1',
    theme: { radius: 10 },
    defaultStyles: { input: { borderRadius: 6 } }
  })
  assert.deepEqual(store.theme, { radius: 10 })
  assert.deepEqual(store.defaultStyles, { input: { borderRadius: 6 } })
  const document = serializeProjectDocument(store.toJSON())
  assert.deepEqual(document.theme, { radius: 10 })
  assert.deepEqual(document.defaultStyles, { input: { borderRadius: 6 } })
})
