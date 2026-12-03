export const CONNECTOR_SIDES = ['top', 'right', 'bottom', 'left']

export function isConnectorPoint(point) {
  return Number.isFinite(point?.x) && Number.isFinite(point?.y)
}

export function connectorEndpoint(endpoint, widgets) {
  if (isConnectorPoint(endpoint) && !endpoint.widgetId) return { x: endpoint.x, y: endpoint.y }
  const target = widgets.get(endpoint?.widgetId)
  if (!target || target.type === 'connector' || !CONNECTOR_SIDES.includes(endpoint.side)) return null
  const { x, y, width, height } = target
  const offset = endpoint.offset ?? 0.5
  const gap = endpoint.gap ?? 0
  if (!Number.isFinite(offset) || offset < 0 || offset > 1 || !Number.isFinite(gap)) return null
  switch (endpoint.side) {
    case 'top': return { x: x + width * offset, y: y - gap }
    case 'right': return { x: x + width + gap, y: y + height * offset }
    case 'bottom': return { x: x + width * offset, y: y + height + gap }
    case 'left': return { x: x - gap, y: y + height * offset }
    default: return null
  }
}

export function connectorPropsAtBox(widget) {
  const { x = 0, y = 0, width = 180, height = 72 } = widget
  return { start: { x: x + 10, y: y + 12 }, end: { x: x + width - 10, y: y + height - 12 } }
}

export function translateConnectorProps(props, dx, dy, ids = new Map()) {
  const move = point => isConnectorPoint(point) ? { x: point.x + dx, y: point.y + dy } : point
  const result = {}
  for (const key of ['start', 'end']) {
    const endpoint = props?.[key]
    if (endpoint) {
      result[key] = ids.has(endpoint.widgetId) ? { ...endpoint, widgetId: ids.get(endpoint.widgetId) } : move(endpoint)
    }
  }
  if (Array.isArray(props?.points)) result.points = props.points.map(move)
  return result
}

export function connectorGeometry(widget, widgets) {
  const props = { ...connectorPropsAtBox(widget), ...widget.props }
  const start = connectorEndpoint(props.start, widgets)
  const end = connectorEndpoint(props.end, widgets)
  const bends = props.points ?? []
  if (!start || !end || !Array.isArray(bends) || !bends.every(isConnectorPoint)) return null
  const points = [start, ...bends, end].filter((point, index, all) =>
    index === 0 || point.x !== all[index - 1].x || point.y !== all[index - 1].y)
  if (points.length < 2) return null
  const strokeWidth = Math.min(16, Math.max(1, Number(props.strokeWidth) || 3))
  const segments = points.slice(1).map((point, index) => Math.hypot(point.x - points[index].x, point.y - points[index].y))
  const last = points.at(-2)
  const length = segments.at(-1)
  const ux = (end.x - last.x) / length
  const uy = (end.y - last.y) / length
  const headLength = Math.min(length, Math.max(8, strokeWidth * 3.5))
  const headWidth = Math.min(headLength * 0.6, Math.max(4, strokeWidth * 1.7))
  const base = { x: end.x - ux * headLength, y: end.y - uy * headLength }
  const head = [end, { x: base.x - uy * headWidth, y: base.y + ux * headWidth },
    { x: base.x + uy * headWidth, y: base.y - ux * headWidth }]

  const segmentIndex = segments.indexOf(Math.max(...segments))
  const [a, b] = points.slice(segmentIndex, segmentIndex + 2)
  const label = typeof props.label === 'string' && props.label.trim()
    ? { text: props.label, x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }
    : null
  const labelWidth = label ? [...label.text].reduce((width, char) => width + (char.charCodeAt(0) > 127 ? 12 : 7), 12) : 0
  const padding = Math.max(7, strokeWidth / 2 + 2)
  const bounds = [...points, ...head]
  if (label) {
    label.width = labelWidth
    bounds.push({ x: label.x - labelWidth / 2, y: label.y - 10 }, { x: label.x + labelWidth / 2, y: label.y + 10 })
  }
  const x = Math.floor(Math.min(...bounds.map(point => point.x)) - padding)
  const y = Math.floor(Math.min(...bounds.map(point => point.y)) - padding)
  const width = Math.ceil(Math.max(...bounds.map(point => point.x)) + padding) - x
  const height = Math.ceil(Math.max(...bounds.map(point => point.y)) + padding) - y
  const pointsAttr = vertices => vertices.map(point => `${point.x - x},${point.y - y}`).join(' ')
  return { x, y, width, height, strokeWidth, label, shaft: pointsAttr([...points.slice(0, -1), base]), head: pointsAttr(head) }
}
