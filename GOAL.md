---
id: goal
type: goal-and-requirements
status: draft
title: 原型设计工具
---

## Goal

在浏览器或独立桌面应用中，用接近 Axure 的方式拖拽 Element Plus 风格控件，绘制可预览、可导出的多页原型。

## Audience

做后台/中台界面稿的人：需要快速摆组件、改文案和样式，并得到可离线打开的 HTML。

## Capabilities

- 页面/文件夹目录、组件库、画布编辑（框选、对齐、撤销、快捷键）
- 组件库含「HTML 容器」兜底控件：手写 HTML/CSS 渲染自定义结构，画布、预览与导出一致（脚本与事件属性被剥离）
- 自动保存与打开已有项目；也可从磁盘打开 JSON 或本工具导出的 HTML
- 预览当前草稿；导出项目 JSON、可再打开的单文件 HTML，或每页 PNG 的 `.zip`（包内按页面目录组织）
- Mac 上双击 `Axure RP Like.app` 打开原生窗口，不依赖本机 Node
- GitHub Actions 提供 Mac Apple Silicon `.dmg` 与 Windows NSIS `.exe`；本机不打 Windows
- Agent 可用 `cli-anything-prototype-design` 读写独立项目 JSON：脚手架建桌面向导页骨架、区块化放置列表/表单/指标卡、对齐与分布、任意 CSS 样式、页面复制与尺寸、控件交互动作、导出前校验，并导出与界面相同的离线 HTML 或“页面目录 + PNG”压缩包

## Non-goals

- 不把仓库里的 `data/prototype.db` 迁进 Mac 应用数据目录
- 不提供 Linux 安装包，不做 Apple 公证分发；Windows 安装包只由 GitHub Actions 产出
- 不在桌面端捆绑 Node / Express sidecar
- CLI 不写入两套 SQLite
