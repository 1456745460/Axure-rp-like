import test from 'node:test'
import assert from 'node:assert/strict'
import { styleInset, tableColumnWidths, tableHeaderHeight } from '../src/utils/editor.js'
import { buildExportHtml, rowActionColumnWidth, actionLabelWidth } from '../src/utils/exportHtml.js'
import { serializeProjectDocument } from '../src/utils/projectFile.js'

function projectWith(pageWidgets, page = {}) {
  return {
    name: '契约测试',
    tree: [],
    pages: [{ id: 'page_1', name: '页面', width: 1440, height: 900, widgets: pageWidgets, ...page }],
    currentPageId: 'page_1'
  }
}

function table(overrides = {}) {
  return {
    id: 'tbl',
    type: 'table',
    name: '表格',
    x: 40,
    y: 40,
    width: 400,
    height: 192,
    zIndex: 1,
    props: {
      columns: ['A', 'B'],
      rows: [['a', 'b'], ['c', 'd'], ['e', 'f']],
      headerHeight: 34,
      rowHeight: 52
    },
    style: {},
    ...overrides
  }
}

test('styleInset adds border and padding of a border-box widget', () => {
  assert.deepEqual(styleInset({}), { x: 0, y: 0, top: 0, right: 0, bottom: 0, left: 0 })
  assert.deepEqual(styleInset({ border: '1px solid #e5e7eb' }), { x: 2, y: 2, top: 1, right: 1, bottom: 1, left: 1 })
  assert.deepEqual(styleInset({ padding: '4px 10px' }), { x: 20, y: 8, top: 4, right: 10, bottom: 4, left: 10 })
  assert.equal(styleInset({ border: '2px solid #ddd', padding: 6 }).x, 16)
  // content-box 的 width 就是内容宽，不再二次扣减。
  assert.equal(styleInset({ boxSizing: 'content-box', border: '1px solid #ddd' }).x, 0)
})

test('tableColumnWidths subtracts the border from the usable width', () => {
  const widths = tableColumnWidths({
    width: 400,
    style: { border: '1px solid #ddd' },
    props: { columns: ['a', 'b'], columnWidths: [100, 100], columnWidthMode: 'px' }
  })
  assert.deepEqual(widths, [100, 298])
  assert.equal(widths.reduce((sum, w) => sum + w, 0), 398)
})

test('tableHeaderHeight lifts the declared header to the padding + font height', () => {
  assert.equal(tableHeaderHeight({ headerHeight: 34 }, {}), 36)
  assert.equal(tableHeaderHeight({ headerHeight: 34, cellPadding: 12 }, {}), 44)
  assert.equal(tableHeaderHeight({ headerHeight: 48, cellPadding: 12 }, {}), 48)
  assert.equal(tableHeaderHeight({}, { fontSize: 16 }), 40)
})

test('rowActionColumnWidth estimates CJK labels instead of counting actions', () => {
  assert.equal(rowActionColumnWidth(1), 96)
  assert.equal(rowActionColumnWidth(3), 112)
  assert.equal(rowActionColumnWidth([{ text: '编辑' }, { text: '删除' }], 8), 96)
  assert.equal(rowActionColumnWidth([{ text: '设为默认' }, { text: '复制路径' }], 8), 126)
  assert.ok(actionLabelWidth('设为默认') === 48)
  assert.ok(actionLabelWidth('Save') < 28)
})

test('a bordered table is sized from its content box, not the outer border box', () => {
  const html = buildExportHtml(projectWith([
    table({ style: { border: '1px solid #ddd' } })
  ]))
  // 400 - 2px border = 398；两列各 199。
  assert.ok(html.includes('<col style="width:199px" /><col style="width:199px" />'), html.match(/<colgroup>.*<\/colgroup>/)?.[0])
  // 表头 36 + 3*52 + 2 = 194 内容高，加 2px 边框 → 196。
  assert.ok(html.includes('height:196px'), '有边框的表格要把边框算进容器高度')
})

test('a table with large cell padding grows instead of clipping the header', () => {
  const html = buildExportHtml(projectWith([
    table({
      width: 692,
      height: 196,
      props: {
        columns: ['项目', 'JDK', '环境'],
        rows: [['a', 'b', 'c'], ['d', 'e', 'f'], ['g', 'h', 'i'], ['j', 'k', 'l']],
        headerHeight: 34,
        rowHeight: 40,
        cellPadding: 12,
        columnWidthMode: 'weight'
      }
    })
  ]))
  // 表头 max(34, 12*2 + 13*1.5) = 44 → 44 + 4*40 + 2 = 206。
  assert.ok(html.includes('height:206px'), '大内边距的表头需要把容器撑高')
})

test('long rowAction labels take a wider action column', () => {
  const html = buildExportHtml(projectWith([
    table({
      width: 600,
      height: 200,
      props: {
        columns: ['A', 'B'],
        rows: [['a', 'b'], ['c', 'd']],
        rowActions: [{ text: '设为默认' }, { text: '复制路径' }]
      }
    })
  ]))
  // 数据列 474 按比例分，操作列 126。
  assert.ok(html.includes('<col style="width:126px" />'), html.match(/<colgroup>.*<\/colgroup>/)?.[0])
})

test('an icon-only button renders the icon without the fallback 按钮 label', () => {
  const html = buildExportHtml(projectWith([
    { id: 'b', type: 'button', x: 0, y: 0, width: 36, height: 36, zIndex: 1, props: { text: '', icon: 'Bell' }, style: {} },
    { id: 'b2', type: 'button', x: 50, y: 0, width: 80, height: 36, zIndex: 2, props: { text: '保存', icon: 'Check' }, style: {} }
  ]))
  const buttons = html.match(/<button[^>]*class="w-btn"[^>]*>.*?<\/button>/g)
  assert.ok(buttons[0].includes('w-inline-icon'))
  assert.ok(!buttons[0].includes('按钮'), buttons[0])
  assert.ok(buttons[1].includes('保存') && buttons[1].includes('w-inline-icon'))
})

test('feedback icons accept Element names but keep raw glyphs', () => {
  const html = buildExportHtml(projectWith([
    { id: 'a1', type: 'alert', x: 0, y: 0, width: 300, height: 60, zIndex: 1, props: { text: 'hi', icon: 'Warning' }, style: {} },
    { id: 'a2', type: 'alert', x: 0, y: 80, width: 300, height: 60, zIndex: 2, props: { text: 'hi', icon: '⚠' }, style: {} }
  ]))
  assert.ok(html.includes('class="w-alert"'))
  assert.ok(html.includes('<svg'), 'Element 图标名应渲染成 SVG')
  assert.ok(html.includes('⚠'), '未知值仍按字形输出')
})

test('table cells can render a tag, an icon and single-line ellipsis', () => {
  const html = buildExportHtml(projectWith([
    table({
      width: 600,
      props: {
        columns: ['项目', '状态', '路径'],
        rows: [[
          { text: 'fast-web', icon: 'Folder', ellipsis: true },
          { text: '运行中', tag: true, color: '#15803d', background: '#eaf8ef' },
          { text: '/very/long/path/that/should/be/ellipsized', ellipsis: true }
        ]]
      }
    })
  ]))
  assert.ok(html.includes('border-radius:6px'), 'tag 单元格应渲染成胶囊')
  assert.ok(html.includes('w-inline-icon'), 'cell.icon 应渲染图标')
  assert.ok(html.includes('text-overflow:ellipsis'), 'ellipsis 单元格应单行省略')
  assert.ok(html.includes('title="/very/long/path'), 'ellipsis 单元格用 title 保留全文')
})

test('a text widget ellipsis keeps the full text in title', () => {
  const html = buildExportHtml(projectWith([
    { id: 't', type: 'text', x: 0, y: 0, width: 100, height: 20, zIndex: 1, props: { text: '/a/very/long/path', ellipsis: true }, style: {} }
  ]))
  assert.ok(html.includes('text-overflow:ellipsis'))
  assert.ok(html.includes('title="/a/very/long/path"'))
})

test('a toggle action can target several widgets (overlay + panel)', () => {
  const html = buildExportHtml(projectWith([
    { id: 'overlay', type: 'card', x: 0, y: 0, width: 400, height: 300, zIndex: 1, props: { title: '', content: '' }, style: { display: 'none' } },
    { id: 'panel', type: 'card', x: 40, y: 40, width: 320, height: 200, zIndex: 2, props: { title: '', content: '' }, style: { display: 'none' } },
    { id: 'open', type: 'button', x: 10, y: 10, width: 100, height: 36, zIndex: 3, props: { text: '打开' }, style: {}, action: { type: 'toggle', targetIds: ['overlay', 'panel'] } }
  ]))
  assert.ok(html.includes('data-action="toggle"'))
  assert.ok(html.includes('data-action-target="overlay,panel"'), '多目标应串成逗号列表')
  assert.ok(html.includes('display:none'), '初始隐藏落在 style.display 上')
})

test('project customCss survives serialization and is exported', () => {
  const project = { name: 'x', tree: [], pages: [{ id: 'p', name: 'x', width: 100, height: 100, widgets: [] }], currentPageId: 'p' }
  assert.equal(serializeProjectDocument({ ...project, customCss: ' .a{color:red} ' }).customCss, ' .a{color:red} ')
  assert.ok(!('customCss' in serializeProjectDocument({ ...project, customCss: '   ' })))
  const html = buildExportHtml({ ...project, customCss: '.w-text{color:#123456}' })
  assert.ok(html.includes('<style id="project-custom-css">'))
  assert.ok(html.includes('.w-text{color:#123456}'))
})

test('a hidden widget stays hidden even when its template sets display', () => {
  const html = buildExportHtml(projectWith([
    { id: 'b', type: 'button', x: 0, y: 0, width: 100, height: 36, zIndex: 1, props: { text: '删除' }, style: { display: 'none' } },
    { id: 'i', type: 'icon', x: 0, y: 50, width: 16, height: 16, zIndex: 2, props: { icon: 'Bell' }, style: { display: 'none' } }
  ]))
  const button = html.match(/<button[^>]*data-widget-id="b"[^>]*>/)?.[0] || ''
  const icon = html.match(/<div[^>]*data-widget-id="i"[^>]*>/)?.[0] || ''
  assert.ok(button.includes('display:none !important'), button)
  assert.ok(icon.includes('display:none !important'), icon)
})
