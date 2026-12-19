# MoyuPie 摸鱼派

[简体中文](README.md) · [繁體中文](README.zh-TW.md) · English · [日本語](README.ja.md) · [Русский](README.ru.md)

Read a passage in the first slot of the [RIME](https://rime.im/) candidate list. If typing `nihao` would normally put 你好 first, MoyuPie requests about two characters at 1× speed. It needs at least one existing candidate.

Mode | First candidate (inserted when selected) | Comment
--- | --- | ---
Normal | 春风 | Empty
Disguise with output available | 周报 | 春风

**Try this in a blank draft.** If the output source has no text available, selecting the first candidate inserts the reading passage even in disguise mode. Some themes hide comments.

## Import a passage

Install a [RIME front end](https://rime.im/download/) with librime-lua and check that Chinese input works. Below, `R` stands for the user directory.

- Windows · [Weasel](https://github.com/rime/weasel) · `%APPDATA%\Rime`
- macOS · [Squirrel](https://github.com/rime/squirrel) · `~/Library/Rime`

Run the configuration tool from the repository root with Python 3, preferably in a virtual environment.

```sh
python -m pip install -r moyupie/config_app/requirements.txt
python moyupie/config_app/main.py
```

1. Click **+ Add TXT**, select a sample file with **Browse...**, then click **Add**. Use **+ Add RSS** or **+ Add Webpage** for online material.
2. Select the source and click **Switch** if it is inactive. Set **Speed** (0.5–10×) under **Active Source Settings** and click **Save Configuration**.
3. Look for the copy in `R/moyupie_books/`. In your home directory, `.moyupie/sources.json` lists sources and `.moyupie/config.txt` supplies the active settings to Lua.

## Connect the input schema

This checkout has no schema patch. The following untested example assumes RIME loads `rime.lua` and searches `R/lua/` for modules. Back up your settings. Copy the entire `moyupie/lua/` tree to `R/lua/moyupie/lua/`, preserving subdirectories. Merge this into `R/rime.lua`.

```lua
moyupie_filter = require("moyupie.lua.moyupie")
moyupie_keys = {
  init = moyupie_filter.processor_init,
  func = moyupie_filter.processor,
  fini = moyupie_filter.processor_fini
}
```

Merge the following into the active schema’s `R/<schema_id>.custom.yaml`. If a `patch` key exists, add only its children. Redeploy and switch back to that schema.

```yaml
patch:
  "engine/filters/+": [lua_filter@moyupie_filter]
  "engine/processors/@before 0": lua_processor@moyupie_keys
```

## Check the result

- Type pinyin in a blank draft. Look for the passage followed by the original candidates. Select the passage and type again to check that reading advances. If only the original list appears, check the module path, active schema and imported copy.
- By default, `Ctrl+Shift+D` toggles modes and `BackSpace` moves back when the composition is empty. If only shortcuts fail, check processor registration and key conflicts.

## References and credits

[Docs](docs/README.md) · [Contributing](CONTRIBUTING.md) · [Issues](https://github.com/Boulea7/MoyuPie/issues) · [Changelog](CHANGELOG.md) · [Releases](https://github.com/Boulea7/MoyuPie/releases)

Thanks to [RIME](https://rime.im/), [librime](https://github.com/rime/librime), [librime-lua](https://github.com/hchunhui/librime-lua). Inspired by [librime-lua-water](https://github.com/unfiled0/librime-lua-water). MoyuPie is licensed under [GPL-3.0](LICENSE). For learning and entertainment. Review what you insert and use at your own risk.
