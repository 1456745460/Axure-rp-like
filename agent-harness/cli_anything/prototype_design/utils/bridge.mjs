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
const iconsUrl = pathToFileURL(join(root, 'src/utils/icons.js')).href

const { COMPONENT_LIBRARY } = await import(libraryUrl)
const { buildExportHtml, WIDGET_BOX_MODELS } = await import(exportUrl)
const { ICON_NAMES } = await import(iconsUrl)

function findItem(type) {
  for (const group of COMPONENT_LIBRARY) {
    for (const item of group.items || []) {
      if (item.type === type) return { group: group.group, item }
    }
  }
  return null
}

function boxFor(type) {
  return WIDGET_BOX_MODELS[type] || { padding: '0' }
}

const command = process.argv[2]

if (command === 'types') {
  const types = []
  for (const group of COMPONENT_LIBRARY) {
    for (const item of group.items || []) {
      // 盒模型一并返回：agent 看不到 CSS，算文字高度只能靠这条。
      types.push({ group: group.group, type: item.type, label: item.label, box: boxFor(item.type) })
    }
  }
  process.stdout.write(JSON.stringify({ types }))
} else if (command === 'types-full') {
  // 一次返回全部控件连同默认 props/size/style 与真实盒模型，免去 agent 为每种类型再起子进程。
  const types = []
  for (const group of COMPONENT_LIBRARY) {
    for (const item of group.items || []) {
      types.push({
        group: group.group,
        type: item.type,
        label: item.label,
        defaultProps: item.defaultProps || {},
        defaultSize: item.defaultSize,
        defaultStyle: item.defaultStyle || {},
        box: boxFor(item.type)
      })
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
} else if (command === 'icons') {
  process.stdout.write(JSON.stringify({ icons: ICON_NAMES }))
} else if (command === 'export') {
  const payload = JSON.parse(readFileSync(0, 'utf8'))
  // 兼容旧调用：stdin 直接是项目对象时按无选项导出。
  const project = payload && payload.project ? payload.project : payload
  const options = payload && payload.project ? payload.options || {} : {}
  process.stdout.write(buildExportHtml(project, options))
} else {
  console.error('用法：bridge.mjs types | types-full | defaults <type> | icons | export')
  process.exit(2)
}
