// 最小 ZIP 写入器：store（不压缩）模式已足够——PNG 本身已压缩，HTML 体积也小。
// 这样做只为导出一个 zip 而引入额外依赖；文件名按 UTF-8 写，中文页面目录可用。

const LOCAL_SIGNATURE = 0x04034b50
const CENTRAL_SIGNATURE = 0x02014b50
const EOCD_SIGNATURE = 0x06054b50
const UTF8_FLAG = 0x0800
const STORE_METHOD = 0

const CRC_TABLE = (() => {
  const table = new Uint32Array(256)
  for (let index = 0; index < 256; index += 1) {
    let value = index
    for (let bit = 0; bit < 8; bit += 1) {
      value = value & 1 ? 0xedb88320 ^ (value >>> 1) : value >>> 1
    }
    table[index] = value >>> 0
  }
  return table
})()

export function crc32(bytes) {
  let crc = 0xffffffff
  for (let index = 0; index < bytes.length; index += 1) {
    crc = CRC_TABLE[(crc ^ bytes[index]) & 0xff] ^ (crc >>> 8)
  }
  return (crc ^ 0xffffffff) >>> 0
}

function toBytes(data) {
  if (data instanceof Uint8Array) return data
  if (data instanceof ArrayBuffer) return new Uint8Array(data)
  return new TextEncoder().encode(String(data ?? ''))
}

function u16(value) {
  const bytes = new Uint8Array(2)
  new DataView(bytes.buffer).setUint16(0, value & 0xffff, true)
  return bytes
}

function u32(value) {
  const bytes = new Uint8Array(4)
  new DataView(bytes.buffer).setUint32(0, value >>> 0, true)
  return bytes
}

function dosDateTime(date) {
  const year = Math.max(1980, date.getFullYear())
  const time = (date.getHours() << 11) | (date.getMinutes() << 5) | Math.floor(date.getSeconds() / 2)
  const day = ((year - 1980) << 9) | ((date.getMonth() + 1) << 5) | date.getDate()
  return { time, date: day }
}

/**
 * Build a ZIP archive from `[{ name, data }]`.
 * `data` may be a string, ArrayBuffer or Uint8Array.
 */
export function buildZip(files, { now = new Date() } = {}) {
  if (!Array.isArray(files) || !files.length) throw new Error('zip 至少需要一个文件')
  const { time, date } = dosDateTime(now)
  const chunks = []
  const central = []
  let offset = 0
  const names = new Set()

  for (const file of files) {
    const name = String(file.name || '').trim().replace(/^\/+/, '')
    if (!name) throw new Error('zip 文件缺少路径')
    if (names.has(name)) throw new Error(`zip 内路径重复：${name}`)
    names.add(name)
    const nameBytes = new TextEncoder().encode(name)
    const data = toBytes(file.data)
    const checksum = crc32(data)
    const localOffset = offset

    const header = [
      u32(LOCAL_SIGNATURE),
      u16(20),
      u16(UTF8_FLAG),
      u16(STORE_METHOD),
      u16(time),
      u16(date),
      u32(checksum),
      u32(data.length),
      u32(data.length),
      u16(nameBytes.length),
      u16(0),
      nameBytes
    ]
    for (const chunk of header) {
      chunks.push(chunk)
      offset += chunk.length
    }
    chunks.push(data)
    offset += data.length

    central.push([
      u32(CENTRAL_SIGNATURE),
      u16(20),
      u16(20),
      u16(UTF8_FLAG),
      u16(STORE_METHOD),
      u16(time),
      u16(date),
      u32(checksum),
      u32(data.length),
      u32(data.length),
      u16(nameBytes.length),
      u16(0),
      u16(0),
      u16(0),
      u16(0),
      u32(0),
      u32(localOffset),
      nameBytes
    ])
  }

  let centralSize = 0
  for (const record of central) {
    for (const chunk of record) {
      chunks.push(chunk)
      centralSize += chunk.length
    }
  }
  const centralOffset = offset
  offset += centralSize

  chunks.push(
    u32(EOCD_SIGNATURE),
    u16(0),
    u16(0),
    u16(central.length),
    u16(central.length),
    u32(centralSize),
    u32(centralOffset),
    u16(0)
  )

  const total = chunks.reduce((sum, chunk) => sum + chunk.length, 0)
  const output = new Uint8Array(total)
  let cursor = 0
  for (const chunk of chunks) {
    output.set(chunk, cursor)
    cursor += chunk.length
  }
  return output
}
