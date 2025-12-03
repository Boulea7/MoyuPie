# macOS 安装指南

> **注意**: 本文档中的界面示意图为 ASCII 艺术形式的参考示例，实际界面可能因系统版本和 RIME 版本略有不同。

## 系统要求

- macOS 13.0 (Ventura) 或更高
- macOS 14.0 (Sonoma)（推荐）
- 约 100MB 可用磁盘空间
- Apple Silicon (M1/M2/M3) 或 Intel 处理器

---

## 安装步骤

### 1. 下载安装包

访问 [MoyuPie Releases](https://github.com/Boulea7/MoyuPie/releases) 页面，下载最新版本的 macOS 安装包：

- `MoyuPie-x.x.x-macos.pkg` (PKG 安装包)
- 或 `MoyuPie-x.x.x-macos.dmg` (DMG 镜像)

### 2. 安装鼠须管

#### 方式 A：使用 PKG 安装包

1. 双击下载的 `.pkg` 文件
2. 按照安装向导完成安装
3. 输入管理员密码确认安装

#### 方式 B：使用 DMG 镜像

1. 双击打开 `.dmg` 文件
2. 将「鼠须管」拖入「应用程序」文件夹
3. 在「应用程序」中双击运行一次

#### 方式 C：使用 Homebrew

```bash
brew install --cask squirrel
```

### 3. 添加输入法

1. 打开「系统偏好设置」（或「系统设置」）
2. 进入「键盘」→「输入法」
3. 点击左下角的「+」按钮
4. 在列表中找到「鼠须管」并添加

```
┌─────────────────────────────────────────────────────┐
│  输入法                                             │
├─────────────────────────────────────────────────────┤
│                                                     │
│  当前输入法:                                        │
│  ┌─────────────────────────────────────────────┐   │
│  │ ABC - 英文                                   │   │
│  │ 鼠须管 - 简体中文 ← 已添加                   │   │
│  └─────────────────────────────────────────────┘   │
│                                                     │
│  [+] [-]                                            │
└─────────────────────────────────────────────────────┘
```

### 4. 首次启动配置

1. 切换到鼠须管输入法（`Control + Space`）
2. 在菜单栏点击输入法图标
3. 选择「输入法设定...」
4. **只勾选**「朙月拼音·简化字」
5. 点击「完成」

---

## 安装 MoyuPie 扩展

### 1. 打开用户文件夹

有两种方式打开 RIME 用户配置目录：

#### 方式 A：通过菜单

1. 点击菜单栏的输入法图标
2. 选择「用户设定...」

#### 方式 B：通过 Finder

1. 打开 Finder
2. 按 `Command + Shift + G`
3. 输入 `~/Library/Rime`
4. 点击「前往」

用户配置目录路径：
```
~/Library/Rime/
```

### 2. 复制 MoyuPie 文件

将以下文件复制到用户文件夹：

```
[下载的 MoyuPie 文件]/
├── lua/
│   └── rime_lua_water.lua    → ~/Library/Rime/lua/
└── luna_pinyin.custom.yaml   → ~/Library/Rime/
```

**终端命令：**
```bash
# 创建 lua 目录（如果不存在）
mkdir -p ~/Library/Rime/lua

# 复制文件（假设下载到 Downloads）
cp ~/Downloads/MoyuPie/lua/rime_lua_water.lua ~/Library/Rime/lua/
cp ~/Downloads/MoyuPie/luna_pinyin.custom.yaml ~/Library/Rime/
```

### 3. 重新部署

1. 点击菜单栏的输入法图标
2. 选择「重新部署」
3. 等待部署完成（菜单栏图标会闪烁）

或使用终端：
```bash
# 重新部署
/Library/Input\ Methods/Squirrel.app/Contents/MacOS/Squirrel --reload
```

---

## 配置 MoyuPie

### 1. 运行配置工具

#### 方式 A：独立应用

双击运行：
```
/Applications/MoyuPieConfig.app
```

#### 方式 B：通过输入法菜单

1. 点击菜单栏的输入法图标
2. 选择「MoyuPie 配置」

#### 方式 C：命令行

```bash
# 如果使用 Python 版本
python3 /path/to/moyupie/main.py
```

### 2. 导入内容

1. 点击「浏览」选择 TXT 文件
2. 调整速率（默认 1.0x）
3. 点击「确定」保存

### 3. 重新部署

配置修改后，需要重新部署才能生效。

---

## 验证安装

### 测试输入

1. 打开「文本编辑」或任意应用
2. 切换到鼠须管输入法（`Control + Space`）
3. 输入 `nihao`
4. 检查候选框第一项是否显示小说内容

### 正常情况

```
nihao
1.[小说内容]  2.你好  3.拟好  4.你号
```

### 异常情况

如果第一项不是小说内容，请检查：
- `~/Library/Rime/lua/rime_lua_water.lua` 是否存在
- `~/Library/Rime/luna_pinyin.custom.yaml` 是否存在
- 是否执行了「重新部署」
- 配置工具中是否导入了 TXT 文件

---

## 权限设置

### 辅助功能权限

某些功能可能需要辅助功能权限：

1. 打开「系统偏好设置」→「隐私与安全性」
2. 选择「辅助功能」
3. 点击锁图标解锁
4. 添加「鼠须管」到列表并勾选

### 输入监听权限

首次使用时，系统可能提示输入监听权限：

1. 在弹出的对话框中点击「打开系统偏好设置」
2. 在「输入监视」中勾选「鼠须管」

---

## 卸载

### 1. 删除 MoyuPie 文件

```bash
# 删除 MoyuPie 相关文件
rm ~/Library/Rime/lua/rime_lua_water.lua
rm ~/Library/Rime/luna_pinyin.custom.yaml
rm ~/rime_cfg.txt

# 重新部署
/Library/Input\ Methods/Squirrel.app/Contents/MacOS/Squirrel --reload
```

### 2. 卸载鼠须管（可选）

如果不再需要鼠须管：

```bash
# 删除应用
sudo rm -rf /Library/Input\ Methods/Squirrel.app

# 删除配置
rm -rf ~/Library/Rime

# 重新登录生效
```

---

## 故障排除

### 问题：安装后没有鼠须管输入法

**解决方案：**
1. 注销并重新登录
2. 检查 `/Library/Input Methods/` 中是否有 `Squirrel.app`
3. 在「系统偏好设置」→「键盘」→「输入法」中手动添加

### 问题：无法「重新部署」

**解决方案：**
1. 检查配置文件语法（YAML 格式敏感）
2. 查看日志：
   ```bash
   tail -f /tmp/rime.squirrel.INFO
   ```
3. 尝试删除 build 目录：
   ```bash
   rm -rf ~/Library/Rime/build
   ```

### 问题：候选框样式异常

**解决方案：**
1. 检查 `squirrel.custom.yaml` 配置
2. 尝试使用默认主题
3. 重新部署

### 问题：macOS Sonoma 兼容性

**解决方案：**
1. 确保使用最新版本的鼠须管
2. 检查是否已授予所有必要权限
3. 尝试在「安全性」设置中允许来自已识别开发者的应用

---

## 下一步

- 📖 [快速入门](../quick-start.md) - 开始使用 MoyuPie
- ❓ [常见问题](../faq.md) - 更多问题解答
