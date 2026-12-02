export const PROJECT_SCRIPT_ID = 'prototype-project'
export const PROJECT_DOCUMENT_KEYS = ['name', 'tree', 'pages', 'currentPageId']
// 可选顶层字段：CLI 写进去的主题令牌与按类型默认样式，GUI 保存时必须原样带回去。
export const PROJECT_DOCUMENT_OPTIONAL_KEYS = ['theme', 'defaultStyles']
// 可选字符串字段：项目级自定义 CSS，导出/预览生效，编辑器画布不注入。
export const PROJECT_DOCUMENT_STRING_KEYS = ['customCss']

const clone = (value) => JSON.parse(JSON.stringify(value))

export function serializeProjectDocument(project) {
  const pages = Array.isArray(project?.pages) ? clone(project.pages) : []
  const currentPageId = pages.some((page) => page?.id === project?.currentPageId)
    ? project.currentPageId
    : pages[0]?.id || null
  const document = {
    name: String(project?.name || '未命名项目').trim() || '未命名项目',
    tree: Array.isArray(project?.tree) ? clone(project.tree) : [],
    pages,
    currentPageId
  }
  for (const key of PROJECT_DOCUMENT_OPTIONAL_KEYS) {
    const value = project?.[key]
    if (value && typeof value === 'object' && Object.keys(value).length) document[key] = clone(value)
  }
  for (const key of PROJECT_DOCUMENT_STRING_KEYS) {
    const value = project?.[key]
    if (typeof value === 'string' && value.trim()) document[key] = value
  }
  return document
}

export function formatProjectJson(project) {
  return `${JSON.stringify(serializeProjectDocument(project), null, 2)}\n`
}

export function stringifyProjectDocument(project) {
  return JSON.stringify(serializeProjectDocument(project)).replace(/</g, '\\u003c')
}

export function parseProjectDocument(text, kind = 'auto') {
  const source = String(text ?? '').replace(/^\uFEFF/, '').trim()
  if (!source) throw new Error('文件为空')
  const type = kind === 'auto' ? (looksLikeHtml(source) ? 'html' : 'json') : kind
  if (type === 'html') return parseHtmlDocument(source)
  return parseJsonDocument(source)
}

export function projectForOpen(document) {
  return {
    ...serializeProjectDocument(document),
    id: null,
    updatedAt: null
  }
}

function looksLikeHtml(source) {
  return source.charAt(0) === '<' || /^<!doctype\s+html/i.test(source)
}

function parseJsonDocument(source) {
  let data
  try {
    data = JSON.parse(source)
  } catch {
    throw new Error('不是有效的 JSON 文件')
  }
  return validateProjectDocument(data)
}

function parseHtmlDocument(source) {
  const match = source.match(/<script\b[^>]*\bid=["']prototype-project["'][^>]*>([\s\S]*?)<\/script>/i)
  if (!match) throw new Error('此 HTML 不含可编辑的项目数据（需使用本工具新导出的 HTML）')
  return parseJsonDocument(match[1].trim())
}

function validateProjectDocument(data) {
  if (!data || typeof data !== 'object' || Array.isArray(data)) {
    throw new Error('项目必须是 JSON 对象')
  }
  const missing = PROJECT_DOCUMENT_KEYS.filter((key) => !(key in data))
  if (missing.length) throw new Error(`项目缺少字段 ${missing.join(', ')}`)
  if (typeof data.name !== 'string' || !data.name.trim()) throw new Error('name 必须是非空字符串')
  if (!Array.isArray(data.tree)) throw new Error('tree 必须是数组')
  if (!Array.isArray(data.pages) || !data.pages.length) throw new Error('pages 必须是非空数组')
  if (typeof data.currentPageId !== 'string' || !data.currentPageId) {
    throw new Error('currentPageId 必须是非空字符串')
  }
  const pageIds = data.pages.map((page, index) => {
    const id = page?.id
    if (typeof id !== 'string' || !id) throw new Error(`pages[${index}].id 必须是非空字符串`)
    return id
  })
  if (new Set(pageIds).size !== pageIds.length) throw new Error('pages 里有重复 id')
  if (!pageIds.includes(data.currentPageId)) throw new Error('currentPageId 不在 pages 中')
  return projectForOpen(data)
}
