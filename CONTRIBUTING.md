# 参与 MoyuPie 开发

[简体中文](README.md) · [繁體中文](README.zh-TW.md) · [English](README.en.md) · [日本語](README.ja.md) · [Русский](README.ru.md)

复现问题时，请提供操作系统、RIME 前端与版本、输入方案、模式、触发按键、预期及实际结果。请用自编短文代替个人读物，隐去本地路径和订阅地址。[文档索引](docs/README.md)按数据流列出了各模块入口。

## 本地验证

在仓库根目录使用 Python 3 虚拟环境。配置工具可直接运行，无需打包。

```sh
python -m pip install -r moyupie/config_app/requirements.txt pytest
python -m pytest
python moyupie/config_app/main.py
```

[pytest.ini](pytest.ini) 默认只收集 [tests/python](tests/python)。涉及大文件时，先检查[集成测试](tests/integration/test_large_file_flow.py)的资源需求，再单独运行 `python -m pytest tests/integration/test_large_file_flow.py`。

- 变更配置格式时，对照 Python 写入和 Lua 读取的字段顺序。用旧配置检查缺失字段的默认值，并验证切换来源后进度仍对应原文。
- 变更候选或按键时，在隔离的 RIME 用户目录中按 [README](README.md) 接入测试方案。用两篇内容明显不同的短文核对普通模式、伪装模式和输出为空时的候选文字、注释与实际上屏内容。再检查普通候选选择、空输入回读和重新部署后的进度。
- 修改文档时，保持五种语言的入口、操作和限制一致。专题文档沿用中文，代码注释沿用英文。

## 提交变更

从自己的 fork 创建主题分支。运行 `git diff --check` 并检查变更列表，避免提交缓存、个人配置或导入的文件。通过 Pull Request 说明解决的问题、受影响的模块、已运行的测试和未验证的平台。若改动涉及输入方案，请注明使用的前端与方案。
