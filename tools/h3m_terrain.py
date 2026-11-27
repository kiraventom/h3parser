#!/usr/bin/env python3
"""Террейн карты из .h3m: тип террейна под каждым городом (и под любыми координатами).

УСТАРЕЛО (2026-11-27): путь через `.h3m` запрещён пользователем, а террейн
в сейве есть — это поле `Tile.terrain_type`, его читает `tools/gm1map.py`
(--terrain). Скрипт оставлен как история; для работы не использовать.

Как работает: не парсим заголовок .h3m (у HotA он расширен и спецификации нет),
а ищем сам блок плиток перебором: 32400 плиток × N байт, где первый байт плитки
(тип террейна) всегда ≤ 10. Такой блок в файле ровно один — это и есть карта.

Использование:
    python3 tools/h3m_terrain.py <карта.h3m> [--save <save.GM1>]

Без `--save` печатает только гистограмму террейна и кандидатов на блок плиток.
С `--save` — тип террейна под каждым городом из сейва (координаты берём через
h3sed) плюс сводка «сколько городов на песке».
"""
import argparse
import collections
import logging
import sys

import numpy as np

sys.path.insert(0, "vendor/h3sed/src")
sys.path.append("vendor/stub")

TERRAIN = {
    0: "dirt", 1: "sand", 2: "grass", 3: "snow", 4: "swamp", 5: "rough",
    6: "subterranean", 7: "lava", 8: "water", 9: "rock", 10: "highlands",
}


def find_tile_block(raw, tiles=32400, max_stride=24, max_terrain=10):
    """Ищет (offset, stride): 32400 плиток подряд, первый байт каждой <= max_terrain."""
    hits = []
    for stride in range(5, max_stride + 1):
        for r in range(stride):
            col = raw[r::stride]
            if len(col) < tiles:
                break
            ok = (col <= max_terrain).astype(np.int32)
            cs = np.concatenate(([0], np.cumsum(ok)))
            sums = cs[tiles:] - cs[:-tiles]
            idx = np.nonzero(sums == tiles)[0]
            if len(idx):
                off = int(idx[0]) * stride + r
                arr = raw[off:off + stride * tiles:stride]
                hits.append((off, stride, sorted(collections.Counter(arr.tolist()).items())))
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("map")
    ap.add_argument("--save", help="сейв для координат городов")
    ap.add_argument("--size", type=int, default=0, help="сторона карты (по умолчанию из сейва)")
    args = ap.parse_args()

    raw = np.frombuffer(open(args.map, "rb").read(), dtype=np.uint8)
    print("файл %s: %d байт" % (args.map, raw.size))

    hits = find_tile_block(raw)
    if not hits:
        print("блок плиток не найден — вероятно другой формат/упаковка")
        return 1
    for off, stride, hist in hits[:5]:
        print("кандидат: offset=%d stride=%d террейны=%s" % (off, stride, hist))
    off, stride, _ = hits[0]
    side = args.size
    if not side and args.save:
        from h3sed.metadata import Savefile
        logging.getLogger("h3sed").setLevel(logging.CRITICAL)
        sf = Savefile(args.save)
        side = int((len(sf.raw) and 0) or 0)  # сторона не хранится в h3sed
    side = side or 180
    terrain = raw[off:off + stride * side * side:stride].reshape(side, side)
    print("карта %dx%d, террейн: %s" % (
        side, side,
        ", ".join("%s=%d" % (TERRAIN.get(v, v), c) for v, c in
                  sorted(collections.Counter(terrain.ravel().tolist()).items()))))

    if args.save:
        logging.getLogger("h3sed").setLevel(logging.CRITICAL)
        from h3sed.metadata import Savefile
        sf = Savefile(args.save)
        print("\nгород -> террейн:")
        counts = collections.Counter()
        for t in sorted(sf.towns, key=lambda t: (t.profile["y"], t.profile["x"])):
            p = dict(t.profile)
            v = int(terrain[p["y"], p["x"]])
            name = TERRAIN.get(v, v)
            counts[name] += 1
            print("  (%3d,%3d) %-14s %s" % (p["x"], p["y"], name, p.get("faction")))
        print("\nитог:", dict(counts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
