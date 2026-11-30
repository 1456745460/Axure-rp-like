import { readFileSync } from 'node:fs'
import { pathToFileURL } from 'node:url'
import { join } from 'node:path'

const root = process.env.PROTOTYPE_DESIGN_ROOT
if (!root) {
  console.error('PROTOTYPE_DESIGN_ROOT 未设置。导出必须从原型工具仓库调用 buildExportHtml。')
  process.exit(1)
}

const libraryUrl = pathToFileURL(join(root, 'src/stores/project.js')).href
const exportUrl = pathToFileURL(join(root, 'src/utils/exportHtml.js')).href

const { COMPONENT_LIBRARY } = await import(libraryUrl)
const { buildExportHtml } = await import(exportUrl)

function findItem(type) {
  for (const group of COMPONENT_LIBRARY) {
    for (const item of group.items || []) {
      if (item.type === type) return { group: group.group, item }
    }
  }
  return null
}

const command = process.argv[2]

if (command === 'types') {
  const types = []
  for (const group of COMPONENT_LIBRARY) {
    for (const item of group.items || []) {
      types.push({ group: group.group, type: item.type, label: item.label })
    }
  }
  process.stdout.write(JSON.stringify({ types }))
} else if (command === 'defaults') {
  const found = findItem(process.argv[3] || '')
  if (!found) {
    console.error(`未知控件类型：${process.argv[3] || ''}。用 widget types 查看组件库。`)
    process.exit(2)
  }
  const { item, group } = found
  process.stdout.write(JSON.stringify({
    group,
    type: item.type,
    label: item.label,
    defaultProps: item.defaultProps || {},
    defaultSize: item.defaultSize,
    defaultStyle: item.defaultStyle || {}
  }))
} else if (command === 'export') {
  const project = JSON.parse(readFileSync(0, 'utf8'))
  process.stdout.write(buildExportHtml(project))
} else {
  console.error('用法：bridge.mjs types | defaults <type> | export')
  process.exit(2)
}
