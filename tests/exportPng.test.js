import test from 'node:test'
import assert from 'node:assert/strict'
import { buildZip, crc32 } from '../src/utils/zip.js'
import { pageDirectories, safeSegment } from '../src/utils/exportPng.js'
import { buildExportHtml } from '../src/utils/exportHtml.js'

function readEntries(bytes) {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength)
  const decoder = new TextDecoder()
  const entries = []
  let offset = 0
  while (view.getUint32(offset, true) === 0x04034b50) {
    const flags = view.getUint16(offset + 6, true)
    const method = view.getUint16(offset + 8, true)
    const crc = view.getUint32(offset + 14, true)
    const size = view.getUint32(offset + 18, true)
    const nameLength = view.getUint16(offset + 26, true)
    const extraLength = view.getUint16(offset + 28, true)
    const name = decoder.decode(bytes.subarray(offset + 30, offset + 30 + nameLength))
    const start = offset + 30 + nameLength + extraLength
    entries.push({ name, flags, method, crc, data: bytes.subarray(start, start + size) })
    offset = start + size
  }
  return entries
}

test('crc32 matches the reference value', () => {
  assert.equal(crc32(new TextEncoder().encode('hello')), 0x3610a686)
})

test('zip stores files with utf-8 names and correct bytes', () => {
  const bytes = buildZip([
    { name: 'index.html', data: '<html></html>' },
    { name: 'pages/项目集/项目列表/项目列表.png', data: new Uint8Array([1, 2, 3, 4]) }
  ])
  assert.equal(new DataView(bytes.buffer).getUint32(0, true), 0x04034b50)
  const entries = readEntries(bytes)
  assert.deepEqual(entries.map((entry) => entry.name), ['index.html', 'pages/项目集/项目列表/项目列表.png'])
  for (const entry of entries) {
    assert.equal(entry.flags & 0x0800, 0x0800, 'utf-8 flag must be set (bit 11)')
    assert.equal(entry.method, 0, 'store method keeps png/html bytes untouched')
  }
  assert.equal(new TextDecoder().decode(entries[0].data), '<html></html>')
  assert.deepEqual([...entries[1].data], [1, 2, 3, 4])
  assert.equal(entries[1].crc, crc32(new Uint8Array([1, 2, 3, 4])))
})

test('zip writes the end-of-central-directory record', () => {
  const bytes = buildZip([{ name: 'a.txt', data: 'a' }, { name: 'b/c.txt', data: 'c' }])
  const view = new DataView(bytes.buffer)
  const tail = bytes.length - 22
  assert.equal(view.getUint32(tail, true), 0x06054b50)
  assert.equal(view.getUint16(tail + 8, true), 2)
  assert.equal(view.getUint16(tail + 10, true), 2)
  assert.ok(view.getUint32(tail + 12, true) > 0)
})

test('zip rejects duplicate and empty paths', () => {
  assert.throws(() => buildZip([]), /至少需要一个文件/)
  assert.throws(() => buildZip([{ name: 'same.txt', data: 'a' }, { name: 'same.txt', data: 'b' }]), /重复/)
  assert.throws(() => buildZip([{ name: '  ', data: 'a' }]), /缺少路径/)
})

test('page directories mirror the folder tree and dedupe names', () => {
  const project = {
    name: '管理端',
    tree: [
      { id: 'n1', type: 'page', label: '首页', pageId: 'p1' },
      {
        id: 'n2',
        type: 'folder',
        label: '项目集',
        children: [
          { id: 'n3', type: 'page', label: '列表', pageId: 'p2' },
          { id: 'n4', type: 'page', label: '列表', pageId: 'p3' },
          { id: 'n5', type: 'folder', label: '服务器', children: [{ id: 'n6', type: 'page', label: '详情', pageId: 'p4' }] }
        ]
      }
    ],
    pages: [
      { id: 'p1', name: '首页' },
      { id: 'p2', name: '列表' },
      { id: 'p3', name: '列表' },
      { id: 'p4', name: '详情' },
      { id: 'p5', name: '未挂到树上' }
    ]
  }
  const entries = pageDirectories(project)
  assert.deepEqual(entries.map((entry) => entry.dir), [
    '首页',
    '项目集/列表',
    '项目集/列表-2',
    '项目集/服务器/详情',
    '未挂到树上'
  ])
  assert.equal(entries[2].page.id, 'p3')
})

test('unsafe path characters are replaced instead of escaping the zip', () => {
  assert.equal(safeSegment('../a/b:c*d?', 'page'), '_a_b_c_d_')
  assert.equal(safeSegment('..', 'page'), 'page')
  assert.equal(safeSegment('  页面  名称 ', 'page'), '页面 名称')
})

test('export marks the current page active so screenshots do not need scripts', () => {
  const project = {
    name: 'active',
    currentPageId: 'p2',
    tree: [],
    pages: [
      { id: 'p1', name: '一', width: 400, height: 300, widgets: [] },
      { id: 'p2', name: '二', width: 400, height: 300, widgets: [] }
    ]
  }
  const html = buildExportHtml(project, { bare: true })
  assert.match(html, /<section class="page-panel active" id="page-p2"/)
  assert.match(html, /<section class="page-panel" id="page-p1"/)
  assert.ok(html.includes("getElementById('page-' + id)"), 'unknown page ids must be ignored on show()')
})
