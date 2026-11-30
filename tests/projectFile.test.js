import test from 'node:test'
import assert from 'node:assert/strict'
import { Script } from 'node:vm'
import { createPinia, setActivePinia } from 'pinia'
import { useProjectStore } from '../src/stores/project.js'
import { buildExportHtml } from '../src/utils/exportHtml.js'
import {
  formatProjectJson,
  parseProjectDocument,
  serializeProjectDocument
} from '../src/utils/projectFile.js'

function setup() {
  setActivePinia(createPinia())
  const store = useProjectStore()
  store.setName('登录稿')
  store.addWidgetFromLibrary('button', 80, 40)
  store.currentPage.widgets[0].props.text = '保存草稿'
  return store
}

test('serializeProjectDocument keeps CLI fields and drops library id', () => {
  const store = setup()
  store.id = 'proj_keep'
  const doc = serializeProjectDocument(store.toJSON())
  assert.deepEqual(Object.keys(doc).sort(), ['currentPageId', 'name', 'pages', 'tree'])
  assert.equal(doc.name, '登录稿')
  assert.equal(doc.id, undefined)
  assert.equal(JSON.parse(formatProjectJson(store.toJSON())).id, undefined)
})

test('parseProjectDocument opens CLI JSON and always clears library id', () => {
  const opened = parseProjectDocument(JSON.stringify({
    id: 'proj_old',
    name: '从文件来',
    tree: [{ id: 'node_1', type: 'page', label: '首页', pageId: 'page_1', children: [] }],
    pages: [{ id: 'page_1', name: '首页', width: 1440, height: 900, widgets: [] }],
    currentPageId: 'page_1',
    updatedAt: '2025-01-01T00:00:00.000Z'
  }), 'json')
  assert.equal(opened.id, null)
  assert.equal(opened.updatedAt, null)
  assert.equal(opened.name, '从文件来')
  assert.equal(opened.pages[0].id, 'page_1')
})

test('parseProjectDocument rejects bad JSON, empty files and missing pages', () => {
  assert.throws(() => parseProjectDocument('', 'json'), /文件为空/)
  assert.throws(() => parseProjectDocument('{', 'json'), /不是有效的 JSON/)
  assert.throws(() => parseProjectDocument(JSON.stringify({ name: 'x', tree: [], pages: [], currentPageId: 'p' }), 'json'), /pages 必须是非空数组/)
  assert.throws(() => parseProjectDocument('<!DOCTYPE html><html><body>old</body></html>', 'html'), /不含可编辑的项目数据/)
})

test('exported HTML embeds project JSON that round-trips into the store', () => {
  const store = setup()
  store.currentPage.widgets[0].props.text = '保存<a>草稿'
  const html = buildExportHtml(store.toJSON())
  assert.match(html, /<script type="application\/json" id="prototype-project">/)
  assert.match(html, /\\u003c/)
  const interactive = html.match(/<script>([\s\S]*?)<\/script>/)[1]
  assert.doesNotThrow(() => new Script(interactive))
  const opened = parseProjectDocument(html, 'html')
  assert.equal(opened.id, null)
  assert.equal(opened.name, '登录稿')
  assert.equal(opened.pages[0].widgets[0].props.text, '保存<a>草稿')
  const next = useProjectStore()
  next.loadProject(opened)
  assert.equal(next.id, null)
  assert.equal(next.name, '登录稿')
  assert.equal(next.currentPage.widgets[0].props.text, '保存<a>草稿')
})
