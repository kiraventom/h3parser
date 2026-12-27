# h3parser — разбор сейвов Heroes of Might and Magic III / HotA

Python-инструменты, которые читают сейвы Heroes III (`.GM1`, а также
многопользовательские `.GM2`) **байт в байт**: все 18 секций файла, террейн по
клеткам, объекты, города, герои, туман войны, шахты и жилища, содержимое
сокровищниц и журнал прошлого хода. Террейн берётся из самого сейва, файлы карт
`.h3m` для работы не нужны. Проверено на HotA 1.6.x, 1.7.3 и 1.8.0/1.8.1
(одно- и двухуровневые карты) и на hotseat-партиях `.GM2`; полная раскладка
формата, все поля и отличия версий — в [`docs/SAVE_FORMAT.md`](docs/SAVE_FORMAT.md).

Кроме разбора есть таймлапс партии и плеер к нему: карта рисуется игровыми
спрайтами (города, шахты, жилища, герои, отряды, артефакты), рядом — дата,
ресурсы каждого цвета и графики золота, городов, силы армии и мощи героев.
Наведение на объект открывает попап картинкой, как в игре: экран героя 671×586,
карточки города, шахты, жилища, сокровищницы, утопии драконов, отряда
(с мощью отряда в AI value) и артефакта; изменения к прошлому дню подсвечены
зелёным и красным. Правая кнопка по герою перебирает три режима попапа —
окно героя, весь рюкзак 8×8 и книгу заклинаний на развороте страниц
(страницы обрезаны и увеличены в 1.5, записи сеткой из 4–5 столбцов:
медальон сверху, название и уровень владения под ним, текст чёрный без
обводки).
Правая кнопка по городу листает обзор, гильдию магов, гарнизон и префектуру.
В городе под построенными зданиями есть подписи, а награда уже разграбленной
сокровищницы нарисована наполовину прозрачной. Отдельный пайплайн `h3parser.cli`
собирает по серии автосейвов отчёт по дням (`report.md`, `days.csv/json`,
графики SVG).

![Окно плеера: таймлапс партии по дням, спрайты объектов, ресурсы и графики](docs/screenshots/gui.png)

| Экран героя | Город (замок) | Утопия драконов |
|---|---|---|
| ![Экран героя](docs/screenshots/popup-hero.png) | ![Попап города](docs/screenshots/popup-town.png) | ![Попап утопии драконов](docs/screenshots/popup-utopia.png) |

| Герой: рюкзак (ПКМ) | Герой: книга заклинаний (ПКМ) |
|---|---|
| ![Рюкзак героя](docs/screenshots/popup-backpack.png) | ![Книга заклинаний](docs/screenshots/popup-spellbook.png) |

## Установка

```bash
git clone https://github.com/kiraventom/h3parser.git
cd h3parser
python3 -m venv .venv && . .venv/bin/activate
pip install Pillow              # кадры таймлапса и попапы
pip install PySide6-Essentials  # только для окна-плеера tools/gm1gui.py
```

Python 3.9+ (проверено на 3.12). `h3sed`, шрифты для кадров и заглушки
`polib`/`wx` уже в репозитории — ставить их не нужно. Окно можно запускать
двойным кликом: `gm1gui.sh` (Linux/macOS) или `gm1gui.bat` (Windows) сами
создают `.venv` и ставят зависимости.

### Игровые шрифты в карточках

Укажите корневой каталог установленной игры. Распаковывать архивы не нужно.

```bash
H3_GAME_DIR="/путь/Heroes3" python3 tools/gm1gui.py examples/saves/new
```

В PowerShell перед запуском задайте `$env:H3_GAME_DIR = 'C:\Games\Heroes3'`.
Сначала программа ищет русские шрифты HD Mod в `_HD3_Data/Common/Rus.Fonts`,
затем читает английские прямо из `Data/H3bitmap.lod`. Чтобы сразу выбрать
английские, задайте `H3_FONT_LANG=en`. Для кириллицы в этом режиме сохраняется
обычный шрифт. В проверенной HotA 1.8.1 в `Data/HotA.lod` шрифтов нет.

Если у вас уже есть файлы `BIGFONT.FNT`, `SMALFONT.FNT` и `TIMES08R.FNT`,
можно задать `H3_FONT_DIR` с путём к ним. Тогда программа использует только
этот каталог, даже если указан `H3_GAME_DIR`. Ожидается русская кодировка
CP1251, для английских файлов также задайте `H3_FONT_LANG=en`.

Настройка действует на окно героя, рюкзак, книгу и карточки объектов.
Если файла нет или строка содержит недоступный символ, для всей строки
используется прежний шрифт. Игровые FNT в проект не входят.

## Быстрый старт

В `examples/saves/` лежат по три реальных сейва HotA 1.7.3 и 1.8.1 — всё можно
попробовать без своих файлов.

```bash
# карта всех байтов сейва и краткая сводка
python3 tools/gm1map.py examples/saves/old/323.GM1 --sections
python3 tools/gm1map.py examples/saves/old/323.GM1 --summary

# террейн: PNG или JSON с трассировкой каждого байта
python3 tools/gm1map.py examples/saves/old/323.GM1 --terrain-png map.png

# таймлапс: PNG-кадры по дням
python3 tools/gm1anim.py examples/saves/old --frames frames/

# окно-плеер (нужен PySide6): папка передаётся аргументом
python3 tools/gm1gui.py examples/saves/old

# отчёт по партии: report.md, days.csv/json, графики SVG
./run.sh analyze examples/saves/old -o out/my-game
```

## Язык интерфейса и отчёта

У плеера, кадров, отчётов и команд разбора сейва есть параметр `--lang ru`
или `--lang en`. Для запуска двойным кликом можно задать переменную
`H3PARSER_LANG`. Параметр команды имеет приоритет. Без обоих параметров
сохраняются прежние подписи, в том числе английские названия в русских карточках.

```bash
python3 tools/gm1gui.py examples/saves/new --lang ru
python3 tools/gm1anim.py examples/saves/new --lang en --frames out/frames
python3 tools/gm1map.py examples/saves/new/111.GM1 --lang en --summary
python3 tools/gm1parse.py examples/saves/new/111.GM1 --lang ru --heroes
python3 -m h3parser.cli analyze examples/saves/new -o out/report --lang en
```

Перевод применяется при выводе. Названия из сейва переводятся по точному
совпадению со словарём. Произвольный текст карты и неизвестные имена
остаются исходными. JSON и CSV сохраняют формат и значения при смене языка.

В `data/ui_en.json` лежат переводы подписей плеера и эффектов артефактов.
Словарь игровых названий `data/translations.json` уже входит в проект.
Для его пересборки нужны две установки HotA одной версии с английскими
и русскими `Data/HotA_lng.lod` и `HotA.dat`.

```bash
python3 tools/gen_translations.py /path/to/English /path/to/Russian
python3 -m unittest tools.test_localization h3parser.test_report_locale
```

## Тесты

```bash
python3 tools/test_gm1map.py      # разбор формата (по умолчанию examples/saves)
python3 tools/test_gm1anim.py     # кадры таймлапса
python3 tools/test_gm1gui.py      # окно-плеер, без экрана
python3 tools/test_gm1popups.py   # попапы-картинки, без экрана и сейвов
python3 tools/test_gm1timeline.py # план дня между двумя сейвами
```

Каталоги корпусов и их ожидаемый размер задаются переменными `GM1_SAVES_OLD`,
`GM1_SAVES_NEW`, `GM1_SAVES_GM2`, `GM1_COUNT_OLD/NEW`, `GM1_STRICT_CORPUS=1`.

## Что где лежит

| путь | что это |
|---|---|
| `tools/gm1map.py` | карта байтов сейва: секции, террейн, объекты, города, герои, `--diff` двух дней |
| `tools/gm1props.py` | разбор «трудных» блоков (`map_settings`, таблицы свойств, хвост HotA) |
| `tools/gm1anim.py` | кадры таймлапса, спрайты и попапы карты |
| `tools/gm1gui.py` | окно-плеер: дни, зум, попапы, точки графиков |
| `tools/hero_window.py`, `tools/sprite_popups.py` | картинки попапов (Pillow) |
| `h3parser/` | пайплайн отчётов по партии, см. [`h3parser/README.md`](h3parser/README.md) |
| `data/` | игровые таблицы и спрайты, см. [`data/README.md`](data/README.md) |
| `docs/SAVE_FORMAT.md` | раскладка формата сейва, грабли и исключённые гипотезы |
| `examples/` | сейвы, выгрузки парсера и кадры таймлапса |

## Источники

* Публичная спецификация сейва H3SVG (h3mtxt, ветка `h3svg`, игра 42.2) —
  скелет и порядок секций; отличия HotA сняты реверсом и перепроверены на всех
  сейвах.
* `h3save-parser` (github.com/mkalinowski2/h3save-parser) — использован **как
  документация** к отличиям HotA 1.8.x: код не копировался, утверждения
  перепроверены своими тестами и кросс-валидацией (`tools/crossval_h3save.py`).
* `h3sed` (MIT, © Erki Suurjaak) — вендорный парсер для сверки городов и героев;
  лежит в `vendor/h3sed` со своей лицензией.
* Таблицы существ, артефактов, навыков, заклинаний, спрайты городов, жилищ,
  шахт и иконки — с вики [heroes.thelazy.net](https://heroes.thelazy.net/) и из
  документации HotA; сборка атласов — `tools/gen_*.py`, источники каждого файла
  описаны в [`data/README.md`](data/README.md).

## Лицензия

Код проекта — MIT, полный текст в [`LICENSE`](LICENSE). Сторонние компоненты
сохраняют свои лицензии: `vendor/h3sed` — MIT (`vendor/h3sed/LICENSE.md`),
шрифты Inter в `tools/fonts` — SIL OFL 1.1. Сейвы в `examples/`, игровые
спрайты и таблицы — материалы Heroes of Might and Magic III / HotA и вики,
публикуются как примеры входных данных и ассеты для отрисовки; права на них
остаются у правообладателей.
