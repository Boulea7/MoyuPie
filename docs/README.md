# MoyuPie 文档中心

欢迎来到 MoyuPie（摸鱼派）项目文档中心。

## 文档结构

```
docs/
├── core/              # 核心文档（AI 必读）
│   ├── PRD.md         # 产品需求文档
│   ├── DESIGN.md      # 系统架构与数据流设计
│   └── ISSUES.md      # 问题追踪（已解决 + 待解决）
├── dev/               # 开发文档
│   ├── DEVELOPMENT.md # 开发指南（环境 + 规范 + 构建）
│   └── sync-protocol.md # 同步协议设计
├── guides/            # 用户指南
│   ├── USER_GUIDE.md  # 用户手册（入门 + 使用 + FAQ）
│   └── installation/  # 平台安装指南
│       ├── windows.md
│       └── macos.md
└── archive/           # 归档文档（参考资料）
    ├── roadmap.md     # 版本路线图
    ├── user-personas.md # 用户画像
    └── STANDARDS.md   # 文档规范
```

## 文档导航

### 核心文档 (core/)

| 文档 | 说明 |
|------|------|
| [产品需求文档 (PRD)](./core/PRD.md) | 产品愿景、功能需求、非功能需求 |
| [系统设计](./core/DESIGN.md) | 系统架构、组件设计、数据流 |
| [问题追踪](./core/ISSUES.md) | 已解决问题与待解决问题 |

### 开发文档 (dev/)

| 文档 | 说明 |
|------|------|
| [开发指南](./dev/DEVELOPMENT.md) | 环境搭建、代码规范、提交规范、构建指南 |
| [同步协议](./dev/sync-protocol.md) | 多设备同步方案设计（云盘/S3/P2P） |

### 用户指南 (guides/)

| 文档 | 说明 |
|------|------|
| [用户手册](./guides/USER_GUIDE.md) | 快速入门、功能说明、常见问题 |
| [Windows 安装](./guides/installation/windows.md) | Windows 平台安装说明 |
| [macOS 安装](./guides/installation/macos.md) | macOS 平台安装说明 |

### 归档文档 (archive/)

> 这些文档仅供参考，核心内容已整合到其他文档中。

| 文档 | 说明 |
|------|------|
| [版本路线图](./archive/roadmap.md) | 版本规划与里程碑 |
| [用户画像](./archive/user-personas.md) | 目标用户群体分析 |
| [文档规范](./archive/STANDARDS.md) | 文档编写规范 |

## 快速链接

- [GitHub 仓库](https://github.com/Boulea7/MoyuPie)
- [问题反馈](https://github.com/Boulea7/MoyuPie/issues)
- [更新日志](../CHANGELOG.md)

## 贡献文档

如果你发现文档有错误或希望改进，欢迎提交 Pull Request。

文档使用 Markdown 格式编写，请确保：
1. 遵循现有文档结构
2. 使用中文撰写
3. 代码注释使用英文

---

> **更新日期**: 2025-12-03
> **版本**: 2.0.0（文档重组后）
