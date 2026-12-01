import { buildExportHtml } from './exportHtml.js'
import { buildZip } from './zip.js'

const UNSAFE_SEGMENT = /[\\/:*?"<>|\u0000-\u001f]/g
const FRAME_TIMEOUT = 20000

/** 与 CLI 的 `export png` 同一套目录规则：folder 成目录、page 成子目录，同级重名加 -2。 */
export function pageDirectories(project) {
  const pages = new Map((project.pages || []).map((page) => [page.id, page]))
  const entries = []
  const visited = new Set()
  const rootUsed = new Set()

  const walk = (nodes, prefix, used) => {
    for (const node of nodes || []) {
      if (node.type === 'folder') {
        const name = uniqueSegment(safeSegment(node.label, 'folder'), used)
        walk(node.children, prefix ? `${prefix}/${name}` : name, new Set())
        continue
      }
      const page = pages.get(node.pageId)
      if (!page) continue
      visited.add(page.id)
      const name = uniqueSegment(safeSegment(page.name, 'page'), used)
      entries.push({ dir: prefix ? `${prefix}/${name}` : name, page })
    }
  }

  walk(project.tree || [], '', rootUsed)
  for (const page of project.pages || []) {
    if (visited.has(page.id)) continue
    const name = uniqueSegment(safeSegment(page.name, 'page'), rootUsed)
    entries.push({ dir: name, page })
  }
  return entries
}

export function safeSegment(name, fallback = 'item') {
  const text = String(name ?? '')
    .replace(UNSAFE_SEGMENT, '_')
    .replace(/\s+/g, ' ')
    .trim()
    .replace(/^\.+|\.+$/g, '')
  return text || fallback
}

function uniqueSegment(name, used) {
  let candidate = name
  let index = 2
  while (used.has(candidate.toLowerCase())) {
    candidate = `${name}-${index}`
    index += 1
  }
  used.add(candidate.toLowerCase())
  return candidate
}

function singlePageProject(project, page) {
  return {
    name: `${project.name || '原型'} · ${page.name}`,
    tree: [],
    pages: [page],
    currentPageId: page.id
  }
}

// 截图 iframe 不需要交互脚本；去掉脚本也避免 srcdoc 里 history/hash 相关副作用。
function stripScripts(html) {
  return html.replace(/<script\b[\s\S]*?<\/script>/gi, '')
}

function mountFrame(html, width, height) {
  return new Promise((resolve, reject) => {
    const frame = document.createElement('iframe')
    frame.tabIndex = -1
    frame.setAttribute('aria-hidden', 'true')
    frame.style.cssText = [
      'position:fixed',
      'left:-200000px',
      'top:0',
      `width:${Math.max(1, Math.round(width))}px`,
      `height:${Math.max(1, Math.round(height))}px`,
      'border:0',
      'pointer-events:none',
      'background:#fff'
    ].join(';')
    const timer = setTimeout(() => {
      frame.remove()
      reject(new Error(`页面渲染超时：${width}×${height}`))
    }, FRAME_TIMEOUT)
    frame.addEventListener(
      'load',
      () => {
        clearTimeout(timer)
        resolve(frame)
      },
      { once: true }
    )
    frame.srcdoc = html
    document.body.appendChild(frame)
  })
}

async function frameToPngBytes(frame, page, scale) {
  const doc = frame.contentDocument
  const win = frame.contentWindow
  if (!doc?.body) throw new Error('无法读取渲染页面')
  await doc.fonts?.ready
  // 不用 rAF：导出时用户可能切到别的标签页，隐藏页面的 rAF 会被暂停。
  await new Promise((resolve) => setTimeout(resolve, 16))
  const { domToPng } = await import('modern-screenshot')
  const dataUrl = await domToPng(doc.body, {
    width: Math.max(1, Math.round(page.width || 1440)),
    height: Math.max(1, Math.round(page.height || 900)),
    scale,
    backgroundColor: '#ffffff',
    font: false,
    ownerDocument: doc,
    ownerWindow: win
  })
  const response = await fetch(dataUrl)
  return new Uint8Array(await response.arrayBuffer())
}

/**
 * 每页截图并打包 zip，结构与 CLI `export png` 一致。
 * 返回 { bytes, blob, records, scale }，由调用方决定浏览器下载或 Tauri 写盘。
 */
export async function exportPngZip(project, { scale = 1, onProgress } = {}) {
  const pages = Array.isArray(project?.pages) ? project.pages : []
  if (!pages.length) throw new Error('项目没有页面，无法导出 PNG')
  const directories = pageDirectories(project)
  if (!directories.length) throw new Error('项目没有可导出的页面')

  const files = [{ name: 'index.html', data: buildExportHtml(project) }]
  const records = []
  for (const [index, { dir, page }] of directories.entries()) {
    onProgress?.({ index: index + 1, total: directories.length, pageName: page.name })
    const single = singlePageProject(project, page)
    const frame = await mountFrame(stripScripts(buildExportHtml(single, { bare: true })), page.width || 1440, page.height || 900)
    let png
    try {
      png = await frameToPngBytes(frame, page, scale)
    } finally {
      frame.remove()
    }
    const leaf = dir.split('/').pop()
    files.push({
      name: `pages/${dir}/index.html`,
      data: buildExportHtml(single, { showOutline: false, showPageTitle: false, fit: false })
    })
    files.push({ name: `pages/${dir}/${leaf}.png`, data: png })
    records.push({
      pageId: String(page.id),
      pageName: String(page.name || ''),
      directory: `pages/${dir}`,
      png: `pages/${dir}/${leaf}.png`,
      html: `pages/${dir}/index.html`,
      width: Math.round(page.width || 1440),
      height: Math.round(page.height || 900)
    })
  }

  files.push({
    name: 'manifest.json',
    data: `${JSON.stringify(
      {
        project: project.name,
        generatedBy: 'prototype-design-editor',
        scale,
        index: 'index.html',
        pages: records
      },
      null,
      2
    )}\n`
  })
  const bytes = buildZip(files)
  return {
    bytes,
    blob: new Blob([bytes], { type: 'application/zip' }),
    records,
    scale
  }
}
