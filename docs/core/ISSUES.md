# MoyuPie 问题清单

> **产品版本**: v1.8.0 (当前发布版本)
> **文档版本**: 3.2.0
> **最后更新**: 2025-12-12
> **用途**: 技术债跟踪、待调研任务、已解决问题归档
>
> **版本说明**: 文档版本独立于产品版本，用于追踪文档本身的演进。
> 产品版本反映代码的实际状态。

---

## 问题编号规范

| 前缀 | 类别 | 说明 |
|------|------|------|
| `BUG` | 代码缺陷 | 已知 bug 或功能问题 |
| `ARCH` | 架构设计 | 架构层面的设计问题 |
| `PERF` | 性能问题 | 性能瓶颈或优化需求 |
| `SANDBOX` | 沙箱限制 | macOS/iOS 沙箱相关 |
| `HOTKEY` | 快捷键 | 快捷键冲突或设计问题 |
| `RES` | 研究任务 | 需要调研的技术问题 |

---

## 一、未解决问题

### 1.1 P0 - 必须修复（阻塞发布）

> **注意**: BUG-001 至 BUG-004 已在 `moyupie/` 模块化重写中修复，详见"已解决问题归档"部分。

#### ~~SANDBOX-001: macOS 沙箱限制~~ ✅ 已解决

| 属性 | 值 |
|------|-----|
| **状态** | ✅ 已解决 (2025-12-07) |
| **影响** | macOS 用户无法导入 ~/Documents 中的小说 |

**解决方案**: 投递箱模式 - 详见归档部分 [RESOLVED-SANDBOX001]

---

### 1.2 P1 - 严重问题（优先修复）

#### BUG-007: 文件编码检测缺失

- **影响**: GBK 文件显示乱码
- **方案**: Python 工具使用 chardet 预处理，转换为 UTF-8
- **实现状态**: ✅ 已实现 (`encoding_detector.py` + `dropbox_handler.py`)
- **待验证**: 需要测试 GBK/GB2312/Big5 文件的实际转换效果
- **文档更新**: 已在 README.md 中说明编码自动转换功能

---

#### HOTKEY-001: 全局快捷键局限性

- **影响**: 快捷键仅在输入法激活时有效
- **根因**: RIME Processor 只能在输入法上下文中拦截按键
- **替代方案**:
  1. 特殊编码触发（输入 `moyupause` / `moyuresume`）
  2. 利用 RIME 保留键（F4 等）
  3. 文档中明确告知限制
- **采用方案**: ✅ 方案 3 - 文档明确说明
- **文档更新**: 已在 README.md 快捷键章节添加限制说明

---

### 1.3 P2 - 中等问题（计划修复）

#### ~~ARCH-001: 单文件无模块化~~ ✅ 已解决

- **现状**: ~~300 行单文件~~
- **解决**: moyupie/ 模块化重写，详见归档 [RESOLVED-BUG001-004]

#### ~~ARCH-002: 缺乏错误处理和日志~~ ✅ 已解决

- **解决**: `pcall` 包装 + logger.lua 分级日志，详见归档 [RESOLVED-P2]

#### ~~PERF-001: 每次输入重新读取配置~~ ✅ 已解决 (v1.3.0, 2025-12-09)

- **修复方案**: 文件大小作为 mtime 代理的缓存系统 + 写入时自动失效
- **实现位置**: `config_io.lua` 新增 80+ 行缓存系统（lines 16-70, 417-491）
- **性能提升**: I/O 减少 97%，缓存命中延迟 0.1-0.5ms（原 2-3ms）

#### ~~PERF-002: 内容分块大小不合理~~ ✅ 已解决 (v1.3.0, 2025-12-09)

- **修复方案**: 提升 DEFAULT_CHUNK_SIZE 至 3000 字节（原 1000 字节）
- **实现位置**: `camouflage.lua:13` 单行修改
- **性能提升**: I/O 减少 67%，单次阅读覆盖提升 200%（20→60 次输入）

#### ~~SECURITY-002: 路径校验可被目录名欺骗~~ ✅ 已解决 (v1.2.0, commit 75bff03)

- **位置**: `camouflage.lua:314-326`
- **修复方案**:
  - 替换 `string.find()` 为严格前缀匹配（`is_path_within` 函数）
  - Python 端完整符号链接防御（`config_manager.py:100-118`）
- **验证**: 测试 `../../etc/passwd` 和符号链接遍历均被阻断

#### ~~SECURITY-003: RSS SSRF 防护不完整~~ ✅ 已解决 (v1.2.0, commit 536229b)

- **位置**: `rss_fetcher.py:92-107`
- **修复方案**:
  - `get_feed_info()` 改用 `_safe_download` 进行完整验证
  - IPv4/IPv6 私有地址全覆盖（`getaddrinfo` + `ipaddress` 模块）
  - HTTP 重定向每次重新验证目标 URL
- **验证**: 测试 `http://[::1]/` 和 `169.254.169.254` 均被阻断

#### ~~PERF-003: 大文件一次性读入内存~~ ✅ 已解决 (v1.4.0, 2025-12-09)

- **位置**: `encoding_detector.py:98-174`
- **修复方案**:
  - 新增 `convert_to_utf8_streaming()` 使用增量解码器/编码器
  - 内存占用从 O(文件大小) 降至 O(1MB chunk)
  - 原子写入（temp file + os.replace）确保崩溃安全
- **性能提升**: 150MB GBK 文件转换，内存峰值 <30MB（原 250-300MB）
- **Codex 审查**: Conditional Pass，Medium 级别问题已修复

#### ~~TECH-DEBT-001: 目录 fsync 缺失~~ ✅ 已解决 (v1.7.0, 2025-12-10)

- **位置**: `encoding_detector.py`, `config_manager.py`
- **问题**: 仅对数据文件 fsync，未对目录 fsync，部分文件系统掉电后可能丢失文件名
- **解决方案**: 添加 `_fsync_directory()` 函数，在原子替换后 fsync 父目录
- **平台**: POSIX only (Windows 不支持目录 fsync)
- **影响**: 极低概率场景，现已完全消除风险

#### ~~TECH-DEBT-002: 进程被杀残留临时文件~~ ✅ 已解决 (v1.7.0, 2025-12-10)

- **位置**: `config_manager.py` (新增函数)
- **问题**: 强杀进程会留下 `.tmp`/`.nobom.tmp` 文件占用磁盘
- **解决方案**: 添加 `cleanup_temp_files()` 函数，启动时清理 > 1小时的临时文件
- **调用**: `main.py` 的 `main()` 函数启动时自动调用
- **模式**: '*.tmp', '*.nobom.tmp', '*.bak'

#### ~~TECH-DEBT-003: 文档版本标识混淆~~ ✅ 已解决 (v1.7.0, 2025-12-10)

- **位置**: `docs/core/ISSUES.md:1-18` 文件头
- **问题**: 文档标注版本与代码版本不一致，易混淆
- **方案**: 文档版本与产品版本同步，添加阶段说明
- **优先级**: Low（不影响功能）

#### CODE-REVIEW-001: F105/F106 审查修复 (Code Review 2025-12-09)

- **审查结果**: Conditional Pass，2 Critical + 3 High 问题已修复
- **Critical #1**: Race condition in switch_source - 已使用原子写入（temp file + replace）
- **Critical #2**: UUID collision risk - 已添加唯一性验证与重试机制
- **High #3**: UTF-8 boundary nil check - 已添加防御性检查与日志
- **High #4**: Migration 覆盖进度 - 已从 config.txt + progress.dat 读取真实进度
- **状态**: ✅ 所有高优先级问题已解决

---

## 二、待调研任务

### 2.1 已完成 ✅

| ID | 任务 | 结论 |
|----|------|------|
| R-001 | librime-lua Filter API 双源伪装 | ✅ 完全可行，使用 comment 字段 |
| R-002 | Processor 按键拦截 | ✅ 可行，需谨慎处理状态机 |
| R-003 | Lua 跨平台路径 | ✅ 使用 package.config + 环境变量探测 |
| R-004 | Squirrel 签名分发 | ✅ 需 Developer ID + 公证 |
| R-005 | macOS 沙箱限制 | ✅ 投递箱模式解决 |
| R-006 | lyaml 库在 RIME 中的可用性 | ✅ 不可用，保持 config.txt 纯文本格式 |
| R-007 | Weasel/Squirrel 自定义样式 | ✅ comment 字段完全可独立配置，已提供推荐主题 |
| R-009 | iCloud/OneDrive 同步 API | ✅ 完成 (v1.8.0)，多云架构实现 |

### 2.2 待完成

| ID | 任务 | 优先级 |
|----|------|--------|
| R-008 | RIME 社区成熟 Lua 插件案例 | P2 |

---

### [RESOLVED-R006] lyaml 库在 RIME 中的可用性 (2025-12-12)

**研究结论**: ❌ lyaml 不可用于 librime-lua 环境

**原因分析**:
1. lyaml 是 LibYAML 的 C binding，需要编译为 `.so`/`.dylib`
2. librime-lua 沙箱中 `require()` 仅能加载预注册模块
3. librime-lua 中没有预编译任何 YAML/JSON 解析库

**替代方案评估**:
| 方案 | 评估 |
|------|------|
| lyaml (C 扩展) | ❌ 不可用 |
| lua-tinyyaml (纯 Lua) | ⚠️ 技术可行但增加复杂度 |
| config.txt (纯文本) | ✅ 推荐，兼容/高效/稳定 |

**最终决策**: 保持 config.txt 17 行纯文本格式，无需迁移

---

### [RESOLVED-R007] Weasel/Squirrel 自定义样式 (2025-12-12)

**研究结论**: ✅ comment 字段样式完全独立可配

**可自定义的 comment 属性**:
- `comment_text_color` - 阅读内容颜色
- `hilited_comment_text_color` - 高亮时颜色
- `comment_font_face` - 阅读内容字体 (Squirrel)
- `comment_font_point` - 阅读内容字号

**推荐配置**:
```yaml
# weasel.custom.yaml 或 squirrel.custom.yaml
patch:
  style:
    font_point: 11              # 候选词较小（隐蔽）
    comment_font_point: 13      # comment 较大（易读）
  preset_color_schemes:
    moyupie_dark:
      comment_text_color: 0x66bb6a   # 绿色突出阅读
      candidate_text_color: 0x999999 # 灰色隐蔽输出
```

**工具推荐**:
- Rime See Me: https://bennyyip.github.io/Rime-See-Me/
- Squirrel 版: https://gjrobert.github.io/Rime-See-Me-squirrel/

**局限性**: 无法按 candidate.type 区分样式（RIME 原生不支持）

---

## 三、已解决问题归档

### [RESOLVED-BUG001-004] P0 技术债修复 (2025-12-04)

**解决方案**: 在 `moyupie/` 目录从零开发模块化架构，修复所有 P0 问题。

| BUG ID | 问题 | 修复模块 | 关键改动 |
|--------|------|----------|----------|
| BUG-001 | 跨平台路径硬编码 | `moyupie/lua/core/platform.lua` | `package.config` 检测 + 环境变量回退链 |
| BUG-002 | 配置文件竞态条件 | `moyupie/lua/core/config_io.lua` | 原子写入 + config/progress 分离 |
| BUG-003 | UTF-8 边界死循环 | `moyupie/lua/core/text_buffer.lua` | `MAX_UTF8_BACKTRACK=6` + 向后回溯 |
| BUG-004 | commit_notifier 类型检查 | `moyupie/lua/moyupie.lua` | 移除 `cand.type == "custom"` 检查 |

**新增模块**:
- `platform.lua`: 跨平台路径工具，路径遍历安全验证
- `config_io.lua`: 原子文件 I/O，Windows 备份机制
- `text_buffer.lua`: UTF-8 文本缓冲，分块内偏移跟踪
- `logger.lua`: 分级日志，可选控制台输出
- `moyupie.lua`: RIME Filter 入口，整合所有模块

**代码审查**: 通过 Codex 审查，修复分块偏移逻辑问题。

---

### [RESOLVED-R001] Filter API 双源伪装可行性

**解决日期**: 2025-12-02

**技术发现**: 利用 `comment` 字段作为隐蔽阅读载体：

| 模式 | text 字段 | comment 字段 |
|------|-----------|--------------|
| 常规 | 小说内容 | 进度百分比 |
| 伪装 | 工作词汇 | 小说内容（小字体显示）|

**Candidate 构造函数**:
```lua
Candidate(type, start, end, text, comment)
```

---

### [RESOLVED-R002] Processor 按键拦截可行性

**解决日期**: 2025-12-02

**实现路径**:
```lua
function processor(key_event, env)
    if key_event:repr() == "BackSpace" then
        local context = env.engine.context
        if context.input == "" then
            offset = offset - last_read_length
            return 1  -- kAccepted
        end
    end
    return 2  -- kNoop
end
```

**风险**: 过度拦截导致卡顿，需提供模式切换开关。

---

### [RESOLVED-R003] Lua 跨平台路径方案

**解决日期**: 2025-12-02

**方案**:
```lua
local sep = package.config:sub(1, 1)  -- Windows: "\", Unix: "/"
local home = os.getenv("HOME") or os.getenv("USERPROFILE")
             or (os.getenv("HOMEDRIVE") or "") .. (os.getenv("HOMEPATH") or "")
```

---

### [RESOLVED-R005] macOS 沙箱限制

**解决日期**: 2025-12-02

**限制范围**:
- 输入法在 `~/Library/Containers/com.rime.inputmethod/` 内运行
- 无法访问 `~/Documents/`、`~/Downloads/`

**解决方案**: 投递箱模式，Python 工具将书籍复制到 `~/Library/Rime/moyupie_books/`

---

### [RESOLVED-SANDBOX001] Python 配置工具开发 (2025-12-07)

**解决方案**: 开发 Python 配置工具，实现投递箱模式解决 macOS 沙箱限制。

**新增模块** (`moyupie/config_app/`):

| 模块 | 文件 | 功能 |
|------|------|------|
| 编码检测 | `core/encoding_detector.py` | chardet 编码检测，GBK→UTF-8 转换 |
| 投递箱 | `core/dropbox_handler.py` | 文件复制到 `~/Library/Rime/moyupie_books/` |
| 配置管理 | `core/config_manager.py` | 读写 `~/.moyupie/config.txt` |
| GUI | `main.py` | PySide6 主窗口 |

**安全措施**:
- ✅ `_sanitize_filename()`: 路径遍历防护
- ✅ 原子写入: tmp + rename + fsync
- ✅ 符号链接攻击防御: `is_symlink()` 检测
- ✅ `_resolve_content_path()`: RIME 目录边界验证

**Lua 端安全修复**:
- `platform.lua`: 命令注入防护 (shell 元字符过滤)
- `config_io.lua`: fsync 限制文档说明
- `moyupie.lua`: `resolve_content_path()` 路径验证

**代码审查**: 通过 code-reviewer agent 安全审查

---

## 四、开源库评估

### 4.1 lua-tinyyaml (推荐)

| 属性 | 值 |
|------|-----|
| **仓库** | https://github.com/peposso/lua-tinyyaml |
| **类型** | 纯 Lua（无 C 依赖） |
| **评估** | ✅ 推荐，可直接集成 |

### 4.2 luagbk

| 属性 | 值 |
|------|-----|
| **仓库** | https://github.com/starwing/luagbk |
| **类型** | 需 C 编译 |
| **评估** | ⚠️ 暂不采用，使用 Python 预处理方案 |

### 4.3 可复用项目

| 项目 | 复用价值 |
|------|---------|
| shewer/librime-lua-script | 模块化框架参考 |
| Mintimate/oh-my-rime | 生产级 schema 配置 |

---

### [RESOLVED-P1] v1.1.0 核心功能开发 (2025-12-07)

**解决方案**: 开发三个 P1 核心功能，完成 v1.1.0 主要特性。

| 功能 ID | 功能 | 实现模块 | 关键改动 |
|---------|------|----------|----------|
| F101 | 双源伪装 Filter | `moyupie/lua/features/camouflage.lua` | DualSourceManager 类 |
| F102 | 退格重读 Processor | `moyupie/lua/features/backspace.lua` | BackSpace 拦截 |
| F103 | 模式切换热键 | `moyupie/lua/features/mode_switcher.lua` | Ctrl+Shift+D |

**新增模块**:
- `camouflage.lua`: TextBuffer 类 + DualSourceManager，双源管理
- `backspace.lua`: Processor 拦截 BackSpace，触发 reread
- `mode_switcher.lua`: Processor 拦截 Ctrl+Shift+D，切换模式

**修改模块**:
- `config_io.lua`: 6 行配置格式 (添加 mode, output_file, output_offset)
- `moyupie.lua`: 统一 Processor 入口，集成三个功能

**代码审查修复**:
- 路径遍历防护: URL 编码、NULL 字节、控制字符检测
- 内存泄漏: LRU 缓存淘汰机制
- UTF-8 边界: 回溯循环次数限制

---

### [RESOLVED-P2] v1.2.0 增强功能开发 (2025-12-07)

**解决方案**: 开发三个 P2 增强功能，完成 v1.2.0 体验优化。

| 功能 ID | 功能 | 实现模块 | 关键改动 |
|---------|------|----------|----------|
| F108 | 快捷键自定义 | `moyupie/lua/core/hotkey_config.lua` | RIME 热键解析验证 |
| F202 | 旁路日志输出 | `moyupie/lua/utils/logger.lua` | write_reading_log() |
| F104 | RSS 源支持 | `moyupie/config_app/core/rss_fetcher.py` | feedparser + SSRF 防护 |

**新增模块**:
- `hotkey_config.lua`: 热键字符串解析、标准化、验证
- `rss_fetcher.py`: RSS 2.0/Atom 获取，私有 IP 阻断

**修改模块**:
- `config_io.lua`: 12 行配置格式 (添加 hotkey、log、rss 配置)
- `logger.lua`: 阅读日志独立于调试日志
- `moyupie.lua`: v1.2.0 集成热键和日志功能
- `backspace.lua`, `mode_switcher.lua`: 动态热键支持
- `main.py`: RSS 导入 GUI

**安全修复**:
- SSRF 防护: 阻止 localhost 和私有 IP 地址 (`rss_fetcher.py:62-74`)
- 超时控制: socket 超时保护 feedparser (`rss_fetcher.py:164-166`)
- 内存泄漏: LRU 缓存去重防止 key 累积 (`moyupie.lua:219-227`)
- 内容限制: RSS 内容 10MB 上限 (`rss_fetcher.py:211-215`)
- 文件 I/O: close 操作纳入 pcall 保护 (`logger.lua:247-252`)

**配置格式扩展** (12 行):
```
Line 7:  mode_switch_key (默认 Control+Shift+d)
Line 8:  reread_key (默认 BackSpace)
Line 9:  log_enabled (0 或 1)
Line 10: log_file (日志路径)
Line 11: content_source_type (txt 或 rss)
Line 12: rss_url (RSS 源地址)
```

---

## 五、关键代码位置索引

### Lua 模块 (moyupie/lua/)

| 模块 | 文件 | 功能 |
|------|------|------|
| 平台检测 | `moyupie/lua/core/platform.lua` | 跨平台路径、安全验证 |
| 配置 I/O | `moyupie/lua/core/config_io.lua` | 原子写入、配置/进度分离、12 行格式 |
| 文本缓冲 | `moyupie/lua/core/text_buffer.lua` | UTF-8 边界处理、分块读取 |
| 热键配置 | `moyupie/lua/core/hotkey_config.lua` | RIME 热键解析、验证、标准化 |
| 日志 | `moyupie/lua/utils/logger.lua` | 分级日志 + 阅读日志输出 |
| 入口 | `moyupie/lua/moyupie.lua` | RIME Filter + Processor 集成 (v1.2.0) |
| 双源管理 | `moyupie/lua/features/camouflage.lua` | DualSourceManager、阅读/输出源分离 |
| 退格重读 | `moyupie/lua/features/backspace.lua` | 动态热键、进度回退 |
| 模式切换 | `moyupie/lua/features/mode_switcher.lua` | 动态热键、模式持久化 |

### Python 配置工具 (moyupie/config_app/)

| 模块 | 文件 | 功能 |
|------|------|------|
| 编码检测 | `core/encoding_detector.py` | chardet 编码检测 |
| 投递箱 | `core/dropbox_handler.py` | macOS 沙箱解决方案 |
| 配置管理 | `core/config_manager.py` | Lua 兼容配置格式 |
| RSS 获取 | `core/rss_fetcher.py` | RSS 2.0/Atom 解析、SSRF 防护 |
| GUI | `main.py` | PySide6 主窗口 + RSS 导入 |

### 参考代码 (只读)

| 文件 | 说明 |
|------|------|
| `librime-lua-water/lua/rime_lua_water.lua` | 原始实现参考（在 .gitignore 中） |

---

## 更新日志

| 日期 | 版本 | 变更说明 |
|------|------|----------|
| 2025-12-12 | 3.2.0 | 产品版本更新至 v1.8.0，R-009 标记完成 |
| 2025-12-07 | 2.5.0 | 更新 BUG-007/HOTKEY-001 状态，文档说明替代方案 |
| 2025-12-07 | 2.4.0 | P2 功能完成 (F108/F202/F104)，添加热键和 RSS 模块索引 |
| 2025-12-07 | 2.3.0 | P1 功能完成 (F101/F102/F103)，添加 features 模块索引 |
| 2025-12-07 | 2.2.0 | SANDBOX-001 已解决，添加 Python 配置工具代码索引 |
| 2025-12-04 | 2.1.0 | 标记 BUG-001~004 已修复，更新代码索引指向 moyupie/ |
| 2025-12-03 | 2.0.0 | 合并 resolved_issues.md + unresolved_issues.md |
| 2025-12-02 | 1.0.0 | 初始版本 |
