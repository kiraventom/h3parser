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


def build():
    ids = metadata.Store.get("ids", version=hota.NAME)
    creatures = metadata.Store.get("creatures", version=hota.NAME)
    levels = metadata.Store.get("creature_levels", version=hota.NAME)

    name2level = {}
    for town, rows in levels.items():
        for level, names in enumerate(rows, start=1):
            for name in names:
                name2level[name] = (level, town)

    table = {}
    for name in creatures:
        cid = ids.get(name)
        if cid is None:
            continue
        level, town = name2level.get(name, (None, None))
        table[str(cid)] = {"name": name, "level": level, "town": town}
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
