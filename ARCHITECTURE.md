---
id: architecture
type: architecture-design
status: draft
title: 双运行时架构
parent: goal
---

## Drivers

同一套 Vue 编辑器既要 `npm run dev` 在浏览器里改，也要打成不依赖 Node 的 Mac / Windows 应用。现有 Express + sql.js 只服务浏览器开发，不能打进桌面包。

## Decisions

- **前端一份，存储两套。** 浏览器走 Vite 代理到 Express（sql.js，仓库 `data/prototype.db`）。Tauri 走 Rust 命令 + rusqlite（`~/Library/Application Support/com.prototype.axure-rp-like/prototype.db`）。JSON 字段与 REST 同形，由 `src/utils/projectApi.js` 按是否存在 Tauri 运行时分流。
- **不升级 Vite。** Tauri 2 只消费 `devUrl` / `frontendDist`，与 Vite 3 共存。
- **预览同源。** 桌面端用第二个 webview（`preview=1`），共享 localStorage 草稿；浏览器仍 `window.open`。
- **导出在桌面走保存对话框。** webview 里 `<a download>` 不可靠；JS dialog 插件选路径，Rust 写文件。JSON 与 HTML 同一条写盘命令。
- **磁盘文件只入库、不改成文件编辑器。** 打开 JSON/HTML 丢掉库 `id`，随后自动保存成项目库新记录。HTML 内嵌与 JSON 导出相同的文档（`#prototype-project`），这样能再打开；不解析渲染后的 DOM。旧版或外来 HTML 没有这块数据则失败。
- **桌面窗口关掉 Tauri 原生拖放。** 编辑器用 HTML5 DnD；`dragDropEnabled` 保持 false，详见 desktop-tauri。
- **Agent CLI 是第三条路径，不进两套库。** `agent-harness` 读写独立 JSON（字段与编辑器文档同形），HTML 导出调用现有 `buildExportHtml`，不重写渲染器。编辑器可以从磁盘打开这些 JSON，以及带内嵌文档的 HTML。详见 agent-cli。
- **PNG 导出两条路径，同一种 zip 结构。** CLI 的 `export png` 用本机无头浏览器截图；应用内的「导出 PNG 压缩包」用前端 `modern-screenshot` 把每页导出 HTML 栅格化（浏览器与 Tauri WebView 都能跑），再加最小 store 模式 zip 写入器。两条路径都镜像页面目录树；CLI 找不到 Chrome/Chromium/Edge 时直接失败，不产出缺图压缩包。

## Invariants

- 两套存储互不读取。打开 Mac 应用看不到仓库 SQLite 里的项目，反之亦然。
- `npm run dev` 不启动 Tauri；`tauri:dev` 不启动 Express。
- CLI 项目文件不写入 `data/prototype.db`，也不写入 Mac 应用数据目录。

## Out of scope

Linux 打包、公证、旧 Objective-C 启动器。Windows 安装包只在 GitHub Actions 构建，本机不打。
