# MoyuPie 摸鱼派

> 沉浸式摸鱼输入法 - 打字即阅读，工作即摸鱼

[![License](https://img.shields.io/badge/license-GPL--3.0-blue.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS-lightgrey.svg)]()

## 简介

MoyuPie 是一款基于 [RIME 输入法引擎](https://rime.im/) 的特殊输入法扩展。它让你在打字时，候选框第一项显示的是你正在阅读的小说/新闻等内容，选中后即可「输入」到文档中。

外人看来，你只是在认真打字工作，实际上你正在享受阅读时光。

```
输入: nihao
┌──────────────────────────────────────┐
│ 1.[小说内容]  2.你好  3.拟好  4.你号 │
└──────────────────────────────────────┘
     ↑
   按空格选中，「输入」小说内容
```

## 特性

- **沉浸式阅读** - 无缝融入日常打字流程
- **隐蔽性强** - 外观与正常打字无异
- **进度记忆** - 关闭重开后继续上次位置
- **速率可调** - 根据阅读速度调整输出比例
- **快捷控制** - 热键暂停/恢复/切换内容
- **跨平台** - 支持 Windows 和 macOS

## 快速开始

### 1. 安装 RIME 输入法

- **Windows**: 下载安装 [小狼毫](https://rime.im/download/)
- **macOS**: 下载安装 [鼠须管](https://rime.im/download/)

### 2. 安装 MoyuPie

下载 [最新版本](https://github.com/Boulea7/MoyuPie/releases)，将以下文件复制到 RIME 用户目录：

```
moyupie/lua/           →  [RIME用户目录]/lua/moyupie/
luna_pinyin.custom.yaml →  [RIME用户目录]/
```

RIME 用户目录位置：
- **Windows**: `%AppData%\Rime\`
- **macOS**: `~/Library/Rime/`

### 3. 重新部署

右键点击输入法图标，选择「重新部署」。

### 4. 导入内容

运行配置工具 (`moyupie/config_app/main.py`)，导入 TXT 小说文件或 RSS 源，保存后重新部署即可开始使用。

> **macOS 用户注意**: 由于沙箱限制，无法直接读取 `~/Documents` 中的文件。配置工具会自动将文件复制到 `~/Library/Rime/moyupie_books/` 目录（投递箱模式）。

详细说明请参阅 [用户手册](docs/guides/USER_GUIDE.md)。

## 快捷键

| 快捷键 | 功能 | 说明 |
|--------|------|------|
| `Ctrl+Shift+D` | 模式切换 | 普通模式 / 伪装模式 |
| `BackSpace` | 重读 | 空输入时按退格键回退阅读 |

> **注意**: 快捷键仅在输入法激活状态下有效。快捷键可通过配置工具自定义。

## 文档

**用户文档**:
- [用户手册](docs/guides/USER_GUIDE.md) - 完整使用说明

**开发者文档**:
- [产品需求](docs/core/PRD.md) - 功能定义和版本规划
- [架构设计](docs/core/DESIGN.md) - 系统设计和模块划分
- [问题清单](docs/core/ISSUES.md) - Bug 追踪和技术债
- [开发指南](docs/dev/DEVELOPMENT.md) - 构建和代码规范

## 路线图

**v1.0.0 - 基础版** (已完成)
- [x] 本地 TXT 支持
- [x] 基础长度匹配
- [x] 进度记忆
- [x] 配置工具 (PySide6)
- [x] 速率调节

**v1.1.0 - 核心功能** (已完成)
- [x] 双源伪装模式 - 候选框显示小说，实际输出工作内容
- [x] 退格重读 - 空输入时按退格回退阅读
- [x] 一键模式切换 - Ctrl+Shift+D

**v1.2.0 - 体验优化** (已完成)
- [x] RSS 订阅支持
- [x] 快捷键自定义
- [x] 阅读日志输出

**v1.3.0+ - 规划中**
- [ ] 性能优化 (配置缓存、内容缓存)
- [ ] 云端同步 (iCloud/OneDrive)
- [ ] 标点智能匹配
- [ ] 插件系统

## 技术栈

| 组件 | 技术 |
|------|------|
| 核心引擎 | [librime](https://github.com/rime/librime) (C++) |
| Windows 前端 | [Weasel](https://github.com/rime/weasel) (C++) |
| macOS 前端 | [Squirrel](https://github.com/rime/squirrel) (Swift) |
| 扩展脚本 | Lua (librime-lua) |
| 配置工具 | Python + PySide6 |

## 致谢

本项目基于以下开源项目：

- [RIME 中州韵输入法引擎](https://rime.im/)
- [librime](https://github.com/rime/librime)
- [librime-lua](https://github.com/hchunhui/librime-lua)
- [librime-lua-water](https://github.com/unfiled0/librime-lua-water) - 原始灵感来源

## 贡献

欢迎贡献代码、报告问题或提出建议！

1. Fork 本仓库
2. 创建功能分支 (`git checkout -b feature/amazing-feature`)
3. 提交更改 (`git commit -m 'feat: add amazing feature'`)
4. 推送到分支 (`git push origin feature/amazing-feature`)
5. 创建 Pull Request

请阅读 [贡献指南](CONTRIBUTING.md) 了解更多信息。

## 许可证

本项目基于 [GPL-3.0](LICENSE) 许可证开源。

## 免责声明

本软件仅供学习和娱乐目的。请合理使用，不要影响正常工作和学习。使用本软件产生的任何后果由使用者自行承担。

---

如果这个项目对你有帮助，请给它一个 Star ⭐
