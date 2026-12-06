# AI value существ

`creature_ai.json` — таблица «имя существа → AI value» (сколько «стоит» один
юнит). Используется как база силы; дальше на неё накладываются множители от
атаки/защиты героя (см. `h3parser/power.py`).

## Откуда

Источник — таблица существ на вики Heroes 3:
`https://heroes.thelazy.net/index.php/List_of_creatures`

Парсилось так: страница забиралась `webtext -r` в HTML, затем текстом, и из
каждой строки вида

```
[Monk] ... 5  12  7  10  12  30  5  3   582 [Horn of the Abyss]485 [The Shadow of Death]   400 [Gold]  Ranged (12 shots)
```

бралось число перед колонкой цены (`400 [Gold]`) — это AI value.

## Где пришлось править руками

Строки с пометками версий ломают этот шаблон: значение идёт как
`2343 [Horn of the Abyss]1848 [The Shadow of Death]`, и «число перед [Gold]»
оказывается не тем. Добито вручную (HotA-значения):

| существо | AI value |
|---|---|
| Monk | 582 |
| Efreet Sultan | 2343 |
| Psychic Elemental | 1669 |
| Magic Elemental | 2012 |
| Firebird | 4336 |
| Phoenix | 6721 |
| Faerie Dragon | 30501 |
| Snow Elf | 370 |
| Mammoth | 1359 |

Итого 192 записи.

## Как обновлять

Если при разборе в консоли появилось «Незнакомые существа: …», значит в таблице
нет имени — такие юниты считаются по 300 AI (грубо). Порядок:

1. Открыть страницу вики, найти существо, взять AI value (колонка перед ценой).
2. Добавить запись в `creature_ai.json` (ключ — английское имя, как в сейве).
3. Перезапустить `analyze --reparse`.

Проверить покрытие можно так:

```bash
python3 - <<'EOF'
import json, sys
sys.path.insert(0, 'vendor/h3sed/src'); sys.path.append('vendor/stub')
from h3sed.version import hota
have = {k.lower() for k in json.load(open('data/creature_ai.json'))}
print('нет в таблице:', sorted(n for n in hota.CREATURES if n.lower() not in have))
EOF
```

(Список `hota.CREATURES` в h3sed неполный — в сейвах встречаются существа,
которых там нет, например Monk и Efreet Sultan. Поэтому проверять ещё и по
выводу самого пайплайна.)

# `creatures.json` — id существа → имя, уровень, город

Зачем: в записи жилища в сейве лежит только числовой id существа
(`creature_types`), а на карте таймлапса нужно нарисовать цифру уровня и
написать имя в подсказке.

Откуда: метаданные вендорного `vendor/h3sed` (MIT) — `version/hota.py`,
словари `IDS`, `CREATURES`, `CREATURE_LEVELS`. Ничего не дописано руками,
файл пересобирается скриптом:

```bash
python3 tools/gen_creatures.py
```

189 существ; у 171 есть уровень, у 18 нейтралов (Azure Dragon, Peasant,
Satyr и т.п.) `level: null` — в игре у них нет «уровня города». У Factory в
HotA **восемь** уровней, поэтому Dreadnought — 8-й, и его недельный рост в
сейвах действительно 1.

Проверка уровней — по росту жилищ в наших корпусах (`creature_counts`):
1-й уровень 12–18 в неделю, 2-й 8–9, 3-й 7, 4-й 4–5, 5-й 3, 6-й 2, 7-й 1.
Все id, которые встречаются в сейвах, сходятся; исключений нет.

# `res_icons/` — иконки ресурсов для шахт

Семь PNG 32×32 с прозрачным фоном: `wood`, `ore`, `mercury`, `sulfur`,
`crystal`, `gem`, `gold`. `gm1anim` рисует их внутри кружка шахты (иконка
не рисуется, когда на клетку приходится меньше 5 px — там остаётся цветная
точка владельца).

Скачаны с вики Heroes 3, страница `https://heroes.thelazy.net/index.php/Resource`,
исходники — WebP, приведены к PNG 32×32 (обрезка по альфе + LANCZOS):

| файл | исходник |
|---|---|
| `wood.png` | `images/3/39/Resource_wood.webp` |
| `ore.png` | `images/3/33/Resource_ore.webp` |
| `mercury.png` | `images/3/35/Resource_mercury.webp` |
| `sulfur.png` | `images/d/d9/Resource_sulfur.webp` |
| `crystal.png` | `images/5/56/Resource_crystal.webp` |
| `gem.png` | `images/f/f0/Resource_gem.webp` |
| `gold.png` | `images/6/61/Resource_gold.webp` |

**Лицензия:** это игровая графика Heroes of Might and Magic III
(3DO / Ubisoft), на вики она выложена для иллюстрации статей. В репозитории
лежит как маленький ассет для карты; заменить своими картинками можно без
правки кода — достаточно положить PNG 32×32 с теми же именами.

# `artifacts.json`, `spells.json`, `skills.json` — числовые id → имена

Зачем: в записи героя лежат только числа — id надетого артефакта (и `sub` —
id заклинания для свитка), байты книги заклинаний по id, id вторичного навыка
и уровень 1..3. Подсказка окна должна называть их именами.

Откуда: метаданные вендорного `vendor/h3sed` (MIT, `version/hota.py` —
`IDS`, `ARTIFACTS`, `SPECIAL_ARTIFACTS`, `SPELLS`, `SKILLS`). Ничего не
дописано руками; файлы пересобираются одной командой:

```bash
python3 tools/gen_tables.py
```

| файл | что внутри | проверка |
|---|---|---|
| `artifacts.json` | 163 записи: id → имя, включая `1 = Spell Scroll` и `146 = Cannon` | все 94 id артефактов на земле и все id в слотах героев нашлись |
| `spells.json` | 69 заклинаний: id → имя (id — позиция байта в книге) | имена сходятся с h3sed на 1884 героях |
| `skills.json` | 30 навыков: 28 базовых + HotA `Interference`, `Runes` | id/уровни сходятся с h3sed на 1884 героях |

Тонкость: `IDS` — общий словарь на все категории, поэтому «Spell Scroll:
Berserk» имеет не id артефакта, а упакованное значение `1 | spell << 32`;
такие имена в `artifacts.json` не попадают (свиток — это `artifact 1` и
id заклинания в `sub`). В `spells.json` нет id 57: в HotA это не книжное
заклинание, поэтому таблица покрывает 69 позиций из 70.
