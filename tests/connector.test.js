import test from 'node:test'
import assert from 'node:assert/strict'
import { connectorEndpoint, connectorGeometry, translateConnectorProps } from '../src/utils/connector.js'
import { buildExportHtml } from '../src/utils/exportHtml.js'

const from = { id: 'from', type: 'card', x: 20, y: 30, width: 100, height: 48 }
const to = { id: 'to', type: 'card', x: 220, y: 140, width: 100, height: 48 }
const nodes = new Map([[from.id, from], [to.id, to]])
const connector = {
  id: 'route', type: 'connector', x: 0, y: 0, width: 180, height: 72,
  props: { start: { widgetId: 'from', side: 'right', gap: 3 }, end: { widgetId: 'to', side: 'top', offset: 0.25 },
    points: [{ x: 245, y: 54 }], label: '返回 <待审> & 修改', strokeWidth: 3 }
}

test('connector uses live node edges and preserves fixed bends', () => {
  const geometry = connectorGeometry(connector, nodes)
  assert.deepEqual(connectorEndpoint(connector.props.end, nodes), { x: 245, y: 140 })
  const moved = new Map(nodes).set(from.id, { ...from, x: 42, width: 108 })
  const absoluteStartX = route => route.x + Number(route.shaft.split(',')[0])
  assert.equal(absoluteStartX(connectorGeometry(connector, moved)), absoluteStartX(geometry) + 30)
  assert.deepEqual(connector.props.points, [{ x: 245, y: 54 }])
  assert.equal(connectorGeometry(connector, new Map()), null)
})

test('offline HTML renders the native route and escapes its label', () => {
  const page = { id: 'flow', name: '流程', widgets: [from, to, connector] }
  const html = buildExportHtml({ pages: [page] })
  assert.match(html, /data-widget-id="route" class="w-connector"[^>]*><svg[^>]*role="img" aria-label="返回 &lt;待审&gt; &amp; 修改"><polyline/)
  assert.match(html, /返回 &lt;待审&gt; &amp; 修改<\/text>/)
})

test('copied connecting routes remap anchors and offset free coordinates', () => {
  const props = { ...connector.props, end: { x: 250, y: 144 } }
  assert.deepEqual(translateConnectorProps(props, 16, 8, new Map([['from', 'copy-from']])), {
    start: { widgetId: 'copy-from', side: 'right', gap: 3 }, end: { x: 266, y: 152 }, points: [{ x: 261, y: 62 }]
  })
})
