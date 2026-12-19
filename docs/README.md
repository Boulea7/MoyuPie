# MoyuPie 文档

[简体中文](../README.md) · [繁體中文](../README.zh-TW.md) · [English](../README.en.md) · [日本語](../README.ja.md) · [Русский](../README.ru.md)

从源码试用请看[入门及方案配置](../README.md)。旧版 [Windows 安装说明](guides/installation/windows.md)和 [macOS 安装说明](guides/installation/macos.md)可用于查找系统菜单和用户目录。文中提到的安装包、单文件 Lua 脚本和方案补丁不在这个源码树中。

## 从导入到上屏

| 环节 | 代码入口 | 排查重点 |
| --- | --- | --- |
| 导入 | [添加来源](../moyupie/config_app/dialogs/add_source_dialog.py) → [保存副本](../moyupie/config_app/core/dropbox_handler.py) | 编码转换、RIME 用户目录、文件相对路径 |
| 切换 | [配置管理](../moyupie/config_app/core/config_manager.py) → [Lua 配置读取](../moyupie/lua/core/config_io.lua) | 来源列表、当前来源、阅读位置 |
| 候选 | [双源管理](../moyupie/lua/features/camouflage.lua) → [候选过滤器和按键处理器](../moyupie/lua/moyupie.lua) | 读物和输出内容、候选注释、上屏后的进度 |

[更新日志](../CHANGELOG.md)记录版本变更，包括 RSS、网页导入、云同步和阅读节奏设置。历史记录见[问题清单](core/ISSUES.md)，当前反馈请到 [GitHub Issues](https://github.com/Boulea7/MoyuPie/issues)。参与开发前请看[贡献指南](../CONTRIBUTING.md)。
