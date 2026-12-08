#!/usr/bin/env python3
"""gen_creatures — собирает `data/creatures.json` из метаданных вендорного h3sed.

Зачем: чтобы рисовать в кадре уровень существа в жилище и писать его имя в
подсказке, нужна таблица «id существа (то, что лежит в сейве) → имя, уровень,
город». В сейве лежат только числа; готовая таблица уже есть в `vendor/h3sed`
(MIT, файл `version/hota.py`: `IDS` + `CREATURES` + `CREATURE_LEVELS`), поэтому
мы её не выдумываем, а один раз выгружаем в JSON, чтобы `gm1anim` не тянул
h3sed (ему нужны заглушки polib/wx и весь пакет).

Проверка после генерации: уровни сверяются с ростом жилищ в наших сейвах
(`creature_counts`): 1-й уровень растёт по 12–18, 7-й — по 1. У Factory в HotA
восемь уровней, Dreadnought — 8-й, и рост у него действительно 1.

Запуск: python3 tools/gen_creatures.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "vendor", "stub"))
sys.path.insert(0, os.path.join(ROOT, "vendor", "h3sed", "src"))

from h3sed import metadata                                      # noqa: E402
from h3sed.version import hota                                  # noqa: E402

OUT = os.path.join(ROOT, "data", "creatures.json")

# Базовый недельный прирост (без бонусов) по городам и уровням — колонка
# `Grw` со страницы вики `List_of_creatures`
# (https://heroes.thelazy.net/index.php/List_of_creatures), снята 2026-12-07.
# У базового и улучшенного существа прирост одинаковый, у Factory восемь
# уровней (Dreadnought — 8-й). Проверка — `test_gm1map.py`: на первом дне
# партии в городе без цитадели/замка в жилищах лежит ровно прирост
# (в корпусе 79 сейвов совпало 100 % для построенных жилищ).
GROWTH = {
    "Castle":     [14, 9, 7, 4, 3, 2, 1],
    "Rampart":    [14, 8, 7, 5, 3, 2, 1],
    "Tower":      [16, 9, 6, 4, 3, 2, 1],
    "Inferno":    [15, 8, 5, 4, 3, 2, 1],
    "Necropolis": [12, 8, 7, 4, 3, 2, 1],
    "Dungeon":    [14, 8, 7, 4, 3, 2, 1],
    "Stronghold": [15, 9, 7, 4, 3, 2, 1],
    "Fortress":   [12, 9, 8, 4, 3, 2, 1],
    "Conflux":    [20, 6, 6, 5, 4, 2, 1],
    "Cove":       [16, 9, 7, 4, 3, 2, 1],
    "Factory":    [15, 8, 6, 5, 3, 2, 1, 1],
    "Bulwark":    [15, 9, 7, 4, 3, 2, 1],
}


def build():
    ids = metadata.Store.get("ids", version=hota.NAME)
    creatures = metadata.Store.get("creatures", version=hota.NAME)
    levels = metadata.Store.get("creature_levels", version=hota.NAME)

    # rows[level-1] — [базовое существо, улучшенное, …]; у Cove на третьем
    # уровне два апгрейда (Corsair и Sea Dog), поэтому порядок, а не два поля
    name2level = {}
    for town, rows in levels.items():
        for level, names in enumerate(rows, start=1):
            for pos, name in enumerate(names):
                name2level[name] = (level, town, pos)

    table = {}
    for name in creatures:
        cid = ids.get(name)
        if cid is None:
            continue
        level, town, pos = name2level.get(name, (None, None, 0))
        rows = GROWTH.get(town) or []
        growth = rows[level - 1] if level and 1 <= level <= len(rows) else None
        table[str(cid)] = {"name": name, "level": level, "town": town,
                           "upgraded": bool(pos), "growth": growth}
    return dict(sorted(table.items(), key=lambda kv: int(kv[0])))


def main():
    table = build()
    # по одному существу на строку: файл читаемый и диффается построчно
    lines = ["{"]
    items = list(table.items())
    for i, (cid, row) in enumerate(items):
        comma = "," if i + 1 < len(items) else ""
        lines.append('  "%s": %s%s' % (cid, json.dumps(row, ensure_ascii=False), comma))
    lines.append("}")
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    with_level = sum(1 for v in table.values() if v["level"])
    print("записано %d существ (%d с уровнем) в %s"
          % (len(table), with_level, os.path.relpath(OUT, ROOT)))
    missing = [v["name"] for v in table.values() if not v["level"]]
    if missing:
        print("без уровня (нейтралы): %s" % ", ".join(missing))
    return 0


if __name__ == "__main__":
    sys.exit(main())
