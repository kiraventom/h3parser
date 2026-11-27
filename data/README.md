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
