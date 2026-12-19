# MoyuPie 摸鱼派

简体中文 · [繁體中文](README.zh-TW.md) · [English](README.en.md) · [日本語](README.ja.md) · [Русский](README.ru.md)

在 [RIME](https://rime.im/) 生成的候选词前插入一段读物。比如输入 `nihao`，原首选是「你好」，速度为 1× 时就取约两个字。没有原候选时，MoyuPie 也不会显示。

模式 | 首选文字（选中后上屏） | 候选注释
--- | --- | ---
普通 | 春风 | 空
伪装（有输出内容） | 周报 | 春风

**先在空白草稿里试。** 伪装模式下，输出源没有可用文字时，读物会成为上屏文字。注释是否可见取决于输入法主题。

## 导入第一篇读物

安装带 librime-lua 的 [RIME 前端](https://rime.im/download/)，先确认能正常输入中文。下文用 `R` 表示用户目录。

- Windows · [Weasel](https://github.com/rime/weasel) · `%APPDATA%\Rime`
- macOS · [Squirrel](https://github.com/rime/squirrel) · `~/Library/Rime`

在仓库根目录用 Python 3 运行配置工具（建议使用虚拟环境）。

```sh
python -m pip install -r moyupie/config_app/requirements.txt
python moyupie/config_app/main.py
```

1. 点 **+ Add TXT**，用 **Browse...** 选择测试文件并点 **Add**。也可用 **+ Add RSS** 或 **+ Add Webpage** 导入网络内容。
2. 选中来源，若尚未启用就点 **Switch**。在 **Active Source Settings** 调整 **Speed**（0.5–10×），点 **Save Configuration**。
3. 检查 `R/moyupie_books/` 中的副本。主目录下的 `.moyupie/sources.json` 记录来源列表，`.moyupie/config.txt` 供 Lua 读取当前设置。

## 接入输入方案

仓库未附方案补丁。以下示例适用于加载 `rime.lua` 且从 `R/lua/` 查找模块的环境，未经实机验证。先备份现有配置。保留层级，把整个 `moyupie/lua/` 复制到 `R/lua/moyupie/lua/`，再把下列内容合入 `R/rime.lua`。

```lua
moyupie_filter = require("moyupie.lua.moyupie")
moyupie_keys = {
  init = moyupie_filter.processor_init,
  func = moyupie_filter.processor,
  fini = moyupie_filter.processor_fini
}
```

在当前方案的 `R/<schema_id>.custom.yaml` 合并以下补丁，已有 `patch` 时只加子项。重新部署并切回该方案。

```yaml
patch:
  "engine/filters/+": [lua_filter@moyupie_filter]
  "engine/processors/@before 0": lua_processor@moyupie_keys
```

## 验证与排查

- 在空白草稿里输入拼音，核对首选和原候选。选中读物，再次输入，检查进度是否前进。若只见原候选，检查模块目录、当前方案及读物副本。
- 默认 `Ctrl+Shift+D` 切换模式，输入串为空时按 `BackSpace` 回读。若候选正常却没有快捷键响应，检查处理器是否加载及按键冲突。

## 资料与致谢

[文档](docs/README.md) · [贡献](CONTRIBUTING.md) · [问题](https://github.com/Boulea7/MoyuPie/issues) · [变更](CHANGELOG.md) · [Releases](https://github.com/Boulea7/MoyuPie/releases)

感谢 [RIME](https://rime.im/)、[librime](https://github.com/rime/librime)、[librime-lua](https://github.com/hchunhui/librime-lua)。灵感来自 [librime-lua-water](https://github.com/unfiled0/librime-lua-water)。项目采用 [GPL-3.0](LICENSE)。仅供学习娱乐，请自行确认上屏内容并承担使用责任。
