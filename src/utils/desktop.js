export function isTauri(win = globalThis.window) {
  return !!win && ('__TAURI_INTERNALS__' in win || '__TAURI__' in win)
}

export async function invokeCommand(cmd, args) {
  const { invoke } = await import('@tauri-apps/api/core')
  return invoke(cmd, args)
}

export async function openPreviewWindow(href) {
  if (!isTauri()) {
    const tab = window.open(href, '_blank')
    if (tab) tab.opener = null
    return Boolean(tab)
  }
  const { WebviewWindow } = await import('@tauri-apps/api/webviewWindow')
  const existing = await WebviewWindow.getByLabel('preview')
  if (existing) {
    try {
      await existing.setFocus()
      return true
    } catch {
      /* Recreate when the previous preview window is already gone. */
    }
  }
  const preview = new WebviewWindow('preview', {
    url: href,
    title: '预览',
    width: 1440,
    height: 900,
    center: true,
    dragDropEnabled: false
  })
  return new Promise((resolve) => {
    preview.once('tauri://created', () => resolve(true))
    preview.once('tauri://error', () => resolve(false))
  })
}

export async function exportTextToFile(filename, contents, { name, extensions } = { name: 'File', extensions: ['txt'] }) {
  const { save } = await import('@tauri-apps/plugin-dialog')
  const path = await save({
    defaultPath: filename,
    filters: [{ name, extensions }]
  })
  if (!path) return false
  await invokeCommand('write_exported_html', { path, contents })
  return true
}

export async function exportHtmlToFile(filename, html) {
  return exportTextToFile(filename, html, { name: 'HTML', extensions: ['html'] })
}

export async function exportJsonToFile(filename, json) {
  return exportTextToFile(filename, json, { name: 'JSON', extensions: ['json'] })
}

// Tauri 写二进制：zip 以 base64 传输，Rust 侧解码后落盘（webview 里 <a download> 不可靠）。
export async function exportZipToFile(filename, bytes) {
  const { save } = await import('@tauri-apps/plugin-dialog')
  const path = await save({
    defaultPath: filename,
    filters: [{ name: 'ZIP 压缩包', extensions: ['zip'] }]
  })
  if (!path) return false
  await invokeCommand('write_exported_bytes', { path, contents: bytesToBase64(bytes) })
  return true
}

export function bytesToBase64(bytes) {
  let binary = ''
  const chunk = 0x8000
  for (let index = 0; index < bytes.length; index += chunk) {
    binary += String.fromCharCode(...bytes.subarray(index, index + chunk))
  }
  return btoa(binary)
}

export async function pickTextFile({ name, extensions, title } = {}) {
  if (isTauri()) {
    const { open } = await import('@tauri-apps/plugin-dialog')
    const selected = await open({
      title,
      multiple: false,
      filters: name && extensions ? [{ name, extensions }] : undefined
    })
    if (!selected) return null
    const path = Array.isArray(selected) ? selected[0] : selected
    if (!path) return null
    return invokeCommand('read_text_file', { path })
  }
  return pickBrowserTextFile(extensions)
}

function pickBrowserTextFile(extensions) {
  return new Promise((resolve, reject) => {
    const input = document.createElement('input')
    input.type = 'file'
    input.style.cssText = 'position:fixed;left:0;top:0;width:0;height:0;opacity:0'
    if (extensions?.length) input.accept = extensions.map((ext) => `.${ext}`).join(',')
    const cleanup = () => input.remove()
    input.addEventListener('change', async () => {
      const file = input.files?.[0]
      cleanup()
      if (!file) {
        resolve(null)
        return
      }
      try {
        resolve(await file.text())
      } catch (error) {
        reject(error)
      }
    })
    input.addEventListener('cancel', () => {
      cleanup()
      resolve(null)
    })
    document.body.appendChild(input)
    input.click()
  })
}
