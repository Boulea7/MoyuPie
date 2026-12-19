# MoyuPie 摸鱼派

[简体中文](README.md) · 繁體中文 · [English](README.en.md) · [日本語](README.ja.md) · [Русский](README.ru.md)

在 [RIME](https://rime.im/) 的候選字詞前插入一小段讀物。例如輸入 `nihao`，原本的第一個候選詞是「你好」，速度設為 1× 時就會擷取約兩個字。若原本沒有候選詞，MoyuPie 也不會顯示。

模式 | 第一個候選詞（選取後輸入） | 註解
--- | --- | ---
一般 | 春風 | 空白
偽裝（有可輸出的文字） | 週報 | 春風

**請先在空白草稿中試用。** 偽裝模式下，若輸出來源沒有可用的文字，選取後就會輸入讀物的內容。註解是否顯示取決於輸入法佈景主題。

## 匯入第一篇讀物

安裝支援 librime-lua 的 [RIME 輸入法](https://rime.im/download/)，先確認可以輸入中文。下文以 `R` 代表使用者目錄。

- Windows · [Weasel](https://github.com/rime/weasel) · `%APPDATA%\Rime`
- macOS · [Squirrel](https://github.com/rime/squirrel) · `~/Library/Rime`

在專案根目錄以 Python 3 執行設定工具，建議使用虛擬環境。

```sh
python -m pip install -r moyupie/config_app/requirements.txt
python moyupie/config_app/main.py
```

1. 按 **+ Add TXT**，透過 **Browse...** 選擇測試檔案，再按 **Add**。也可以用 **+ Add RSS** 或 **+ Add Webpage** 匯入網路內容。
2. 選取來源，若尚未啟用就按 **Switch**。在 **Active Source Settings** 調整 **Speed**（0.5–10×），按 **Save Configuration**。
3. 確認 `R/moyupie_books/` 中有副本。家目錄下的 `.moyupie/sources.json` 儲存來源清單，Lua 會從 `.moyupie/config.txt` 讀取目前的設定。

## 設定輸入方案

儲存庫未附方案補丁。以下範例適用於會載入 `rime.lua` 並從 `R/lua/` 查找模組的環境，尚未在實機驗證。請先備份設定。將整個 `moyupie/lua/` 複製到 `R/lua/moyupie/lua/`，保留目錄結構，再將以下內容併入 `R/rime.lua`。

```lua
moyupie_filter = require("moyupie.lua.moyupie")
moyupie_keys = {
  init = moyupie_filter.processor_init,
  func = moyupie_filter.processor,
  fini = moyupie_filter.processor_fini
}
```

將以下設定併入目前方案的 `R/<schema_id>.custom.yaml`。若已有 `patch`，只新增子項目。重新部署後切回該方案。

```yaml
patch:
  "engine/filters/+": [lua_filter@moyupie_filter]
  "engine/processors/@before 0": lua_processor@moyupie_keys
```

## 驗證與疑難排解

- 在空白草稿中輸入拼音，檢查第一個候選詞和原有候選詞。選取讀物後再次輸入，確認閱讀進度有往前移。若只看到原有候選詞，請檢查模組路徑、使用中的方案和讀物副本。
- 預設以 `Ctrl+Shift+D` 切換模式。輸入列空白時按 `BackSpace` 可往回讀。若候選詞正常但快捷鍵無效，請確認處理器已載入，並檢查按鍵是否衝突。

## 參考資料與致謝

[文件](docs/README.md) · [貢獻](CONTRIBUTING.md) · [問題](https://github.com/Boulea7/MoyuPie/issues) · [更新](CHANGELOG.md) · [Releases](https://github.com/Boulea7/MoyuPie/releases)

感謝 [RIME](https://rime.im/)、[librime](https://github.com/rime/librime)、[librime-lua](https://github.com/hchunhui/librime-lua)。靈感來自 [librime-lua-water](https://github.com/unfiled0/librime-lua-water)。專案採用 [GPL-3.0](LICENSE)。僅供學習與娛樂，請自行確認輸入內容並承擔使用責任。
