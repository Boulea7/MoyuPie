# MoyuPie 摸鱼派

[简体中文](README.md) · [繁體中文](README.zh-TW.md) · [English](README.en.md) · [日本語](README.ja.md) · Русский

MoyuPie добавляет отрывок книги в начало списка вариантов ввода [RIME](https://rime.im/). Если при наборе `nihao` первым обычно идёт 你好, то при скорости 1× расширение запросит примерно два символа. Если вариантов нет, отрывок не появится.

Режим | Первый вариант (текст для вставки) | Комментарий
--- | --- | ---
Обычный | 春风 | Пусто
Маскировка при наличии текста для вставки | 周报 | 春风

**Сначала попробуйте в пустом черновике.** Если в источнике для вставки нет текста, даже в режиме маскировки в документ попадёт отрывок книги. Некоторые темы скрывают комментарии.

## Как добавить книгу

Установите [клиент RIME](https://rime.im/download/) с поддержкой librime-lua и проверьте ввод на китайском языке. Далее `R` обозначает каталог пользователя RIME.

- Windows · [Weasel](https://github.com/rime/weasel) · `%APPDATA%\Rime`
- macOS · [Squirrel](https://github.com/rime/squirrel) · `~/Library/Rime`

В корне репозитория запустите утилиту настройки с помощью Python 3. Желательно использовать виртуальное окружение.

```sh
python -m pip install -r moyupie/config_app/requirements.txt
python moyupie/config_app/main.py
```

1. Нажмите **+ Add TXT**, выберите пробный файл через **Browse...** и нажмите **Add**. Для материалов из сети используйте **+ Add RSS** или **+ Add Webpage**.
2. Выберите источник. Если он не активен, нажмите **Switch**. В разделе **Active Source Settings** задайте **Speed** (0,5–10×) и нажмите **Save Configuration**.
3. Проверьте копию в `R/moyupie_books/`. В домашнем каталоге файл `.moyupie/sources.json` хранит список источников, а из `.moyupie/config.txt` модуль Lua читает текущие настройки.

## Подключение к схеме ввода

В репозитории нет готового патча схемы. Пример ниже не проверялся на устройстве и предполагает, что RIME загружает `rime.lua` и ищет модули в `R/lua/`. Сохраните резервную копию настроек. Скопируйте содержимое `moyupie/lua/` со всеми подкаталогами в `R/lua/moyupie/lua/`. Добавьте в `R/rime.lua` следующий код.

```lua
moyupie_filter = require("moyupie.lua.moyupie")
moyupie_keys = {
  init = moyupie_filter.processor_init,
  func = moyupie_filter.processor,
  fini = moyupie_filter.processor_fini
}
```

Добавьте эти настройки в `R/<schema_id>.custom.yaml` активной схемы. Если ключ `patch` уже есть, добавьте только вложенные строки. Выполните повторное развёртывание RIME и снова выберите схему.

```yaml
patch:
  "engine/filters/+": [lua_filter@moyupie_filter]
  "engine/processors/@before 0": lua_processor@moyupie_keys
```

## Проверка

- В пустом черновике введите слово пиньинем. За отрывком должны идти обычные варианты. Выберите отрывок и повторите ввод, чтобы увидеть продолжение. Если видны только обычные варианты, проверьте путь к модулям, активную схему и копию книги.
- По умолчанию `Ctrl+Shift+D` переключает режимы, а `BackSpace` возвращает к предыдущему фрагменту, когда строка ввода пуста. Если не работают только эти клавиши, проверьте регистрацию обработчика и конфликты сочетаний клавиш.

## Материалы и благодарности

[Документация](docs/README.md) · [Участие](CONTRIBUTING.md) · [Задачи](https://github.com/Boulea7/MoyuPie/issues) · [Изменения](CHANGELOG.md) · [Releases](https://github.com/Boulea7/MoyuPie/releases)

Спасибо разработчикам [RIME](https://rime.im/), [librime](https://github.com/rime/librime), [librime-lua](https://github.com/hchunhui/librime-lua). Идею подсказал проект [librime-lua-water](https://github.com/unfiled0/librime-lua-water). MoyuPie распространяется по лицензии [GPL-3.0](LICENSE). Проект предназначен для учёбы и развлечения. Проверяйте текст перед вставкой и используйте программу на свой риск.
