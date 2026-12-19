# MoyuPie 摸鱼派

[简体中文](README.md) · [繁體中文](README.zh-TW.md) · [English](README.en.md) · 日本語 · [Русский](README.ru.md)

[RIME](https://rime.im/) の変換候補の先頭に、読みかけの文章を少しずつ表示します。例えば `nihao` と打って「你好」が第 1 候補になる場合、倍率が 1× なら約 2 文字を取り出します。元の候補がないときは文章も表示されません。

モード | 第 1 候補（選ぶと確定する文字） | コメント
--- | --- | ---
通常 | 春風 | 空欄
偽装（出力用の文章がある場合） | 週報 | 春風

**まずは空の下書きで試してください。** 偽装モードでも出力用の文字列が空だと、読んでいる文章がそのまま確定します。テーマによってはコメントが表示されません。

## 文章を取り込む

librime-lua に対応した [RIME フロントエンド](https://rime.im/download/) をインストールし、中国語が入力できることを確認します。以下の `R` はユーザーディレクトリです。

- Windows · [Weasel](https://github.com/rime/weasel) · `%APPDATA%\Rime`
- macOS · [Squirrel](https://github.com/rime/squirrel) · `~/Library/Rime`

リポジトリのルートから Python 3 で設定ツールを起動します。仮想環境の利用をおすすめします。

```sh
python -m pip install -r moyupie/config_app/requirements.txt
python moyupie/config_app/main.py
```

1. **+ Add TXT** を押し、**Browse...** でテスト用のファイルを選び、**Add** を押します。オンラインの記事には **+ Add RSS** や **+ Add Webpage** が使えます。
2. 読みたい項目を選び、まだ有効でなければ **Switch** を押します。**Active Source Settings** の **Speed**（0.5～10×）を調整し、**Save Configuration** を押します。
3. `R/moyupie_books/` にコピーがあることを確認します。ホームディレクトリの `.moyupie/sources.json` に一覧が保存され、Lua は `.moyupie/config.txt` から現在の設定を読み込みます。

## 入力スキーマに組み込む

スキーマ用のパッチは同梱されていません。次の例は実機未検証で、RIME が `rime.lua` を読み込み、`R/lua/` からモジュールを探す環境を想定しています。設定をバックアップし、`moyupie/lua/` を階層ごと `R/lua/moyupie/lua/` にコピーして、`R/rime.lua` に以下を追記します。

```lua
moyupie_filter = require("moyupie.lua.moyupie")
moyupie_keys = {
  init = moyupie_filter.processor_init,
  func = moyupie_filter.processor,
  fini = moyupie_filter.processor_fini
}
```

使用中のスキーマの `R/<schema_id>.custom.yaml` に以下を追加します。すでに `patch` があればその下の項目だけを追加します。再デプロイして同じスキーマを選び直します。

```yaml
patch:
  "engine/filters/+": [lua_filter@moyupie_filter]
  "engine/processors/@before 0": lua_processor@moyupie_keys
```

## 動作確認

- 空の下書きでピンインを入力し、文章の後に元の候補が並ぶか確認します。文章を確定してもう一度入力し、続きが出るか試します。元の候補しか出ない場合は、モジュールのパス、使用中のスキーマ、取り込んだファイルを確認します。
- 初期設定では `Ctrl+Shift+D` でモードを切り替え、未確定の入力がないときに `BackSpace` で前の箇所に戻れます。キーだけが効かない場合は、プロセッサの登録とキーの競合を確認します。

## 参考資料と謝辞

[資料](docs/README.md) · [貢献](CONTRIBUTING.md) · [課題](https://github.com/Boulea7/MoyuPie/issues) · [更新履歴](CHANGELOG.md) · [Releases](https://github.com/Boulea7/MoyuPie/releases)

[RIME](https://rime.im/)、[librime](https://github.com/rime/librime)、[librime-lua](https://github.com/hchunhui/librime-lua) に感謝します。着想の元は [librime-lua-water](https://github.com/unfiled0/librime-lua-water) です。MoyuPie のライセンスは [GPL-3.0](LICENSE) です。学習・娯楽用です。確定する内容を確認し、ご自身の責任でお使いください。
