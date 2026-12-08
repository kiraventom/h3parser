#!/usr/bin/env python3
"""gen_building_icons — собирает `data/building_icons.png` и `.json` из иконок вики.

Зачем: окно города рисует постройки иконками 58×64 — теми же, что игра
показывает на экране города. В сейве лежит только маска зданий (биты), имена
иконок игра не хранит, поэтому пара «бит → файл» выписана руками в
`gm1anim.BUILDING_ICONS`, а здесь собирается сам атлас.

Откуда файлы (скачаны 2026-12-07, лежат в `--raw`):

  * страница `Extracted/Sprites/BuildingIcons` —
    https://heroes.thelazy.net/index.php/Extracted/Sprites/BuildingIcons
    (331 файл, девять городов SoD: префиксы Boc/Bod/Boe/Bof/Boi/Bon/Bor/Bos/Bot);
  * подстраница `BuildingIcons/factory` —
    https://heroes.thelazy.net/index.php/Extracted/Sprites/BuildingIcons/factory
    (ещё 78: Cove `Bocv*`, Factory `Bofc*`, пара чужих кадров).

Запуск:

    python3 tools/gen_building_icons.py --raw /path/к/building_icons

Клетка в атласе — 58×64, спрайт занимает её целиком (фон непрозрачный, как в
игре), индекс — имя файла без расширения.
"""
import argparse
import json
import os
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
CELL = (58, 64)


def build(raw):
    names = sorted(name for name in os.listdir(raw)
                   if name.lower().endswith(".png"))
    if not names:
        raise SystemExit("нет png в %s" % raw)
    atlas = Image.new("RGBA", (CELL[0] * len(names), CELL[1]), (0, 0, 0, 0))
    index = {}
    for i, name in enumerate(names):
        stem = os.path.splitext(name)[0].lower()
        icon = Image.open(os.path.join(raw, name)).convert("RGBA")
        if icon.size != CELL:
            icon = icon.resize(CELL, Image.LANCZOS)
        atlas.paste(icon, (i * CELL[0], 0))
        index[stem] = i
    atlas.save(os.path.join(DATA, "building_icons.png"))
    with open(os.path.join(DATA, "building_icons.json"), "w",
              encoding="utf-8") as fh:
        json.dump({"cell_width": CELL[0], "cell_height": CELL[1],
                   "count": len(index),
                   "index": "имя файла иконки с вики (нижний регистр)",
                   "source": "heroes.thelazy.net Extracted/Sprites/"
                             "BuildingIcons (+ подстраница /factory)",
                   "icons": index}, fh, ensure_ascii=False, indent=1,
                  sort_keys=True)
        fh.write("\n")
    return len(index)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", required=True,
                        help="каталог с png иконок зданий с вики")
    args = parser.parse_args(argv)
    count = build(args.raw)
    print("иконок зданий: %d, клетка %d×%d" % (count, CELL[0], CELL[1]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
