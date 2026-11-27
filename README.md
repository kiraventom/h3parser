# h3parser — разбор сейвов Heroes of Might and Magic III / HotA (.GM1)

Инструменты на Python, которые читают сейв-файлы Heroes III (`.GM1`) **байт в
байт**: карта всех 18 секций файла, террейн по клеткам, объекты, города, герои,
туман войны, шахты и жилища, журнал прошлого хода — плюс генератор таймлапса
партии и пайплайн отчётов по дням.

Поддерживаются оба встреченных варианта HotA:

| корпус | игра | карта | сейвов проверено |
|---|---|---|---|
| `old` | HotA 1.7.3 (`sub_version` 9, HotA-блок `1,7,3,2`) | 180×180, один уровень | 66 |
| `new` | HotA 1.8.1 (`sub_version` 11, HotA-блок `1,8,1,2`) | 108×108, **два уровня** | 79 |

Раскладка формата (все поля, смещения, отличия версий и список исключённых
гипотез) — в [`docs/SAVE_FORMAT.md`](docs/SAVE_FORMAT.md).

## Что умеет

* **`tools/gm1map.py`** — карта всех байтов файла: 18 секций, покрытие 100 %,
  дыр и «неизвестных» участков нет. Достаёт террейн из самих записей `Tile`,
  считает `--diff` двух дней на уровне полей, печатает настройки карты, таблицы
  свойств объектов, игроков, слоты героев, хвост HotA.
* **`tools/gm1props.py`** — самодостаточный разбор «трудных» блоков
  (`map_settings`, 13 таблиц `object_properties`, хвост HotA, записи героев).
  Любое расхождение границ — исключение `PropsError`, а не молча съеденные байты.
* **`tools/gm1anim.py`** — таймлапс партии: террейн, города, шахты/жилища, герои,
  туман (по игроку или объединение), плашка месяц/неделя/день, графики золота,
  городов и армии, стрелки движений за прошлый ход. На выходе mp4 или PNG-кадры.
* **`tools/gm1parse.py`** — более старый парсер «что в сейве есть» (заголовок,
  таблица прототипов, объекты, маски, города; герои — через вендорный `h3sed`).
  Оставлен для сверки: тесты `gm1map` сравнивают с ним шаблоны, объекты и маску.
* **`h3parser/`** — пайплайн отчётов по партии: сила игроков по дням, захваты
  городов, артефакты и навыки, графики SVG, `report.md`/`days.csv`/`days.json`.
  Подробности — в [`h3parser/README.md`](h3parser/README.md).
* **`tools/probe_*.py`** — разовые скрипты, которыми снимался формат (дампы
  секций, поиск границ, статистика байтов). Оставлены как история реверса:
  запускаются вручную, в тестах не участвуют.

Террейн берётся **из сейва**, а не из `.h3m`: это первое поле записи `Tile`
(подробности в `docs/SAVE_FORMAT.md` §5). Файлы карт для работы не нужны.

## Установка

```bash
git clone https://github.com/kiraventom/h3parser.git
cd h3parser

python3 -m venv .venv && . .venv/bin/activate
pip install Pillow            # нужен только для --terrain-png и gm1anim
```

* Python 3.9+ (проверено на 3.12).
* `ffmpeg` в `PATH` — только для сборки mp4 из `gm1anim.py`.
* Всё остальное уже в репозитории: `h3sed` (MIT) лежит в `vendor/h3sed`,
  заглушки `polib`/`wx` — в `vendor/stub` и подключаются, только если настоящих
  пакетов в системе нет. Ставить `h3sed`, `polib`, `wxPython` не нужно.

## Быстрый старт на примерах из репозитория

В `examples/saves/` лежат по три реальных сейва каждого варианта — можно всё
попробовать, не имея своих файлов.

```bash
# карта всех байтов сейва: 18 секций, покрытие 100 %
python3 tools/gm1map.py examples/saves/old/323.GM1 --sections

# краткая сводка: версия, карта, дата, секции, террейн, объекты
python3 tools/gm1map.py examples/saves/old/323.GM1 --summary

# террейн: числами, именами, PNG или JSON с трассировкой до байта
python3 tools/gm1map.py examples/saves/old/323.GM1 --terrain | head
python3 tools/gm1map.py examples/saves/old/323.GM1 --terrain-names | head
python3 tools/gm1map.py examples/saves/old/323.GM1 --terrain-png map.png
python3 tools/gm1map.py examples/saves/old/323.GM1 --terrain-json map.json

# что изменилось между двумя днями — на уровне полей, а не байтов
python3 tools/gm1map.py examples/saves/old/111.GM1 --diff examples/saves/old/323.GM1

# настройки карты, таблицы свойств объектов, игроки, герои, хвост HotA
python3 tools/gm1map.py examples/saves/old/323.GM1 --settings
python3 tools/gm1map.py examples/saves/old/323.GM1 --props
python3 tools/gm1map.py examples/saves/old/323.GM1 --players
python3 tools/gm1map.py examples/saves/old/323.GM1 --heroes
python3 tools/gm1map.py examples/saves/old/323.GM1 --tail

# двухуровневая карта 1.8.1: 23 328 клеток (2 × 108²)
python3 tools/gm1map.py examples/saves/new/342.GM1 --sections
```

Полный разбор в JSON (осторожно: на 180×180 это ~1.6 МБ):

```bash
python3 tools/gm1map.py examples/saves/old/323.GM1 --json map.json
```

## Таймлапс партии

```bash
python3 tools/gm1anim.py examples/saves/new \
        --out timelapse.mp4 --fps 6 --preset 1080p

# только поверхность, туман глазами игрока 0, кадры в PNG
python3 tools/gm1anim.py examples/saves/new --frames frames/ \
        --level 0 --player 0 --scale 4

# по диапазону дней
python3 tools/gm1anim.py examples/saves/old --from 111 --to 323 --out old.mp4
```

| флаг | что делает |
|---|---|
| `--out FILE.mp4` | собрать ролик (ffmpeg, `yuv420p` — открывается везде) |
| `--frames DIR` | сохранить PNG-кадры (для отладки/гифок) |
| `--fps N` | частота кадров, по умолчанию 6 |
| `--scale N` | пикселей на клетку (по умолчанию из `--preset`) |
| `--preset 1080p\|720p` | подобрать масштаб под высоту кадра |
| `--level 0\|1\|both` | какой уровень рисовать (для двухуровневых карт) |
| `--player all\|0..7` | чей туман показывать (`all` — объединение всех) |
| `--from` / `--to` | границы по номеру сейва (`111`…`342`) |

Кадры детерминированы: один и тот же вход даёт побайтово те же PNG.
Рендер — ~0.01 с на кадр, разбор — ~0.07 с на сейв.

## Отчёты по партии (`h3parser.cli`)

```bash
# каталог с *.GM1 или архив .tar.gz/.zip
./run.sh analyze /path/to/saves -o out/my-game

# если «свой» игрок не красный
./run.sh analyze /path/to/saves -o out/my-game --self 3
```

На выходе `report.md`, `days.csv`, `days.json` (кэш разбора), `power_eff.svg`,
`power_raw.svg`, `towns.svg`. Модель силы и формулы — в `h3parser/README.md`.

## Тесты

Все проверки перезапускаемые, ничего не нужно делать руками.

```bash
# 19 проверок на каждом из двух корпусов (по умолчанию — examples/saves)
python3 tools/test_gm1map.py
python3 tools/test_gm1map.py old        # только 1.7.3
python3 tools/test_gm1map.py new        # только 1.8.1

# таймлапс: кадры, их различия, mp4 и длительность, туман, детерминизм, скорость
python3 tools/test_gm1anim.py

# старый парсер (сверка с h3sed)
python3 tools/test_gm1parse.py
```

Каталоги корпусов и их ожидаемый размер задаются окружением:

| переменная | смысл |
|---|---|
| `GM1_SAVES_OLD` | каталог сейвов 1.7.3 (по умолчанию `examples/saves/old`) |
| `GM1_SAVES_NEW` | каталог сейвов 1.8.1 (по умолчанию `examples/saves/new`) |
| `GM1_COUNT_OLD` / `GM1_COUNT_NEW` | сколько файлов считается полным корпусом (66 / 79) |
| `GM1_STRICT_CORPUS=1` | требовать полный корпус, а не «сколько нашлось» |
| `GM1_ANIM_WORK` | куда `test_gm1anim.py` пишет временные кадры |
| `H3SAVE_PARSER` | путь к клону `h3save-parser` для кросс-валидации |

Кросс-валидация с независимым парсером (он читает только 1.8.x):

```bash
git clone --depth 1 https://github.com/mkalinowski2/h3save-parser
H3SAVE_PARSER=$PWD/h3save-parser python3 tools/crossval_h3save.py
```

Сверяются террейн по уровням, города, герои (координаты/владелец/уровень/опыт/
армия), ресурсы и дата. Расхождение бывает одно и оно объяснимо: к концу партии
у героев побеждённых игроков в файле `owner = 0xFF`, хотя координаты и армия
живые; `h3save-parser` зовёт такие записи «pool», мы показываем их «на карте».

## Примеры в репозитории

```
examples/saves/old/111.GM1, 211.GM1, 323.GM1   вход: HotA 1.7.3, 180x180, один уровень
examples/saves/new/111.GM1, 225.GM1, 342.GM1   вход: HotA 1.8.1, 108x108, два уровня
examples/gm1map/sections_323.txt               выход --sections (18 секций, покрытие 100 %)
examples/gm1map/sections_342_new.txt           то же для двухуровневой карты 1.8.1
examples/gm1map/summary_323.txt                выход --summary
examples/gm1map/diff_111_323.txt               выход --diff (день 1 против дня 66)
examples/gm1map/terrain_323.json               выход --terrain-json (с offset каждого байта)
examples/gm1map/terrain_323.png                выход --terrain-png
examples/gm1map/map_323.json                   выход --json (полный разбор, ~1.6 МБ)
examples/timelapse/homm3-new-181-timelapse.mp4 выход gm1anim (79 кадров, 13 с)
examples/timelapse/homm3-new-181-frame-*.png   три ключевых кадра того же ролика
examples/report/                               выход h3parser.cli: report.md, days.csv/json, SVG
```

## Формат в двух словах

18 секций, порядок фиксирован: `header` → `map_settings` → `tiles` (террейн) →
`object_templates` → `objects` → `object_properties` → `players` → `towns` →
`heroes` → `hero_owner` → `hero_can_be_hired_by` → `game_tail` → `fog_of_war` →
`portals` → `universities` → `creature_banks` → `hota_state` → `hd_trailer`.
Внутри — записи переменной длины, поэтому «массивов на N байт» тут нет и поиск
по смещению от начала файла не работает; всё читается последовательно, а границы
проверяются стыками с следующей секцией.

Главные отличия 1.8.1 от 1.7.3 (полная таблица — `docs/SAVE_FORMAT.md` §18):

| что | 1.7.3 | 1.8.1 |
|---|---|---|
| клеток (`tiles`, туман) | 32 400 | 23 328 = 2 × 108² |
| слотов героев / запись | 198 / 1159 байт | 215 / 1160 байт |
| блок флагов карты | 464 байта | 465 |
| хвост после сплетни | 904 + рынки | 20 + 354 + 4 + 32×n |
| хвост хижины провидца | 56 | 61 |
| запись pandora в журнале | 13 | 21 |
| финальный блок `hota_state` | 39 | 80 |

## Ограничения

* Не разобраны (без имён полей) участки внутри `map_settings`: голова блока
  флагов 310/311 байт и хвосты (904 байта в 1.7.3; 20 + 354 в 1.8.1) — это
  `residual` в `--sections`.
* Хвост записи города (495 байт: постройки, доступные существа, заклинания
  гильдии) читается как сырые байты, в поля не раскладывается.
* Артефакты, существа, навыки и заклинания в выводе — числовыми id.
* `game_tail` размечен по полям, но уверенность средняя: проверены только дата
  и рынок артефактов.
* `boats` и `garrisons` на этих картах пусты — проверить разбор нечем.

## Источники

* Публичная спецификация сейва H3SVG (h3mtxt, ветка `h3svg`, игра 42.2) — скелет
  и порядок секций; отличия HotA сняты реверсом и перепроверены на всех сейвах.
* `h3save-parser` (github.com/mkalinowski2/h3save-parser) — использован **как
  документация** для отличий HotA 1.8.x: код не копировался, все утверждения
  перепроверены своими тестами и кросс-валидацией (`tools/crossval_h3save.py`).
* `h3sed` (MIT, © Erki Suurjaak) — вендорный парсер для сверки городов и героев
  в `tools/gm1parse.py`; лежит в `vendor/h3sed` со своей лицензией.

## Лицензия

Код самого проекта отдельной лицензией не покрыт (все права у автора).
Сторонние компоненты сохраняют свои лицензии: `vendor/h3sed` — MIT
(`vendor/h3sed/LICENSE.md`). Сейвы в `examples/` — файлы игры, публикуются как
примеры входных данных.
