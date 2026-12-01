import test from 'node:test'
import assert from 'node:assert/strict'
import { createPinia, setActivePinia } from 'pinia'
import { useProjectStore, COMPONENT_LIBRARY } from '../src/stores/project.js'
import { buildExportHtml, WIDGET_BOX_MODELS } from '../src/utils/exportHtml.js'
import { editableFields } from '../src/utils/editor.js'
import { sanitizeHtmlContent, HTML_WIDGET_DEFAULT } from '../src/utils/htmlContent.js'

function setup() {
  setActivePinia(createPinia())
  return useProjectStore()
}

test('component library exposes the html container in its own group', () => {
  const group = COMPONENT_LIBRARY.find((entry) => entry.group === '自定义')
  assert.ok(group, '自定义 group is registered')
  const item = group.items.find((entry) => entry.type === 'html')
  assert.ok(item, 'html widget is registered')
  assert.equal(item.label, 'HTML 容器')
  assert.deepEqual(item.defaultSize, { width: 320, height: 160 })
  assert.equal(item.defaultProps.html, HTML_WIDGET_DEFAULT)
})

test('sanitizer keeps static markup and drops executable content', () => {
  const html = sanitizeHtmlContent(`
    <div class="card" onclick="steal()" style="color:#409eff">内容</div>
    <script>alert(1)</script>
    <noscript>没有脚本</noscript>
    <iframe src="https://example.com"></iframe>
    <style>.card { color: #409eff }</style>
    <a href="javascript:alert(2)">链接</a>
    <img src="data:image/png;base64,AAA" onerror="steal()" />
    <a href="https://example.com/page">外部</a>
  `)
  assert.match(html, /class="card"/)
  assert.match(html, /style="color:#409eff"/)
  assert.match(html, /<style>\.card \{ color: #409eff \}<\/style>/)
  assert.match(html, /data:image\/png;base64,AAA/)
  assert.match(html, /href="https:\/\/example.com\/page"/)
  assert.doesNotMatch(html, /script/i)
  assert.doesNotMatch(html, /noscript/i)
  assert.doesNotMatch(html, /iframe/i)
  assert.doesNotMatch(html, /onclick|onerror/i)
  assert.doesNotMatch(html, /javascript:/i)
})

test('sanitizer also drops an unclosed script tag and everything after it', () => {
  const html = sanitizeHtmlContent('<p>保留</p><script>alert(1)')
  assert.equal(html, '<p>保留</p>')
})

test('export renders the sanitized html inside the widget box', () => {
  const store = setup()
  const widget = store.addWidgetFromLibrary('html', 40, 60)
  store.updateWidget(widget.id, {
    props: { html: '<div class="panel">卡片</div><script>alert(1)</script><a href="javascript:alert(2)">x</a>' },
    style: { padding: 8, background: '#f9fafb' }
  })
  const html = buildExportHtml(store.toJSON())
  assert.match(html, /class="w-html"/)
  assert.match(html, /<div class="panel">卡片<\/div>/)
  assert.match(html, /padding:8px/)
  assert.match(html, /background:#f9fafb/)
  // 整页会内嵌项目 JSON（用于再打开），所以只断言渲染出的容器里没有可执行内容。
  assert.doesNotMatch(html, /<script>alert\(1\)<\/script>/)
  assert.doesNotMatch(html, /href="javascript:alert\(2\)"/)
})

test('html box model and inline editor treat content as multiline code', () => {
  assert.ok(WIDGET_BOX_MODELS.html)
  assert.equal(WIDGET_BOX_MODELS.html.padding, '0')
  const widget = { type: 'html', props: { html: '<div>a</div>' } }
  const fields = editableFields(widget)
  assert.equal(fields.length, 1)
  assert.equal(fields[0].label, 'HTML 代码')
  assert.equal(fields[0].multiline, true)
})
