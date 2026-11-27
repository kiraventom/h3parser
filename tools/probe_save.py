#!/usr/bin/env python3
"""Поиск массива террейна в распакованном сейве HoMM3/HotA (.GM1).

Зачем: чтобы понять, на каком террейне стоит город (песок = центр), и какие
объекты есть на карте. h3sed террейн не отдаёт, поэтому ищем его сами в сыром
сейве.

Что перебирается (все варианты дали пусто на первых сейвах 1.7.3):
  1. непрерывное окно 32400 байт со значениями <= lim (1 байт на клетку);
  2. то же для stride 1..44 (клетка внутри записи фиксированного размера);
  3. упаковка по 2 клетки в байт (нибблы), по 4 (2 бита) — не проверялась;
  4. вложенный .h3m: искали u32 32400 (tiles count) и u32 180*180 — нет;
  5. вложенный zlib/deflate — нет.

Использование: python3 tools/probe_save.py <save.GM1>
"""
import collections
import logging
import sys

import numpy as np

sys.path.insert(0, "vendor/h3sed/src")
sys.path.append("vendor/stub")
logging.getLogger("h3sed").setLevel(logging.CRITICAL)
from h3sed.metadata import Savefile  # noqa: E402


def load(path):
    sf = Savefile(path)
    return np.frombuffer(sf.raw, dtype=np.uint8), sf


def flat_windows(raw, n=32400, lims=(10, 12, 16, 20, 31)):
    print("== непрерывные окна %d байт" % n)
    for lim in lims:
        p = (raw <= lim).astype(np.int32)
        cs = np.concatenate(([0], np.cumsum(p)))
        s = cs[n:] - cs[:-n]
        m = int(s.max())
        print("   lim<=%2d: максимум %5d/%d (%.2f)" % (lim, m, n, m / n))


def strided_windows(raw, n=32400, stride_max=44, lim=16):
    print("== окна %d с шагом (stride 1..%d, lim<=%d)" % (n, stride_max, lim))
    hits = []
    for stride in range(1, stride_max + 1):
        for r in range(stride):
            col = raw[r::stride]
            if len(col) < n:
                break
            p = (col <= lim).astype(np.int32)
            cs = np.concatenate(([0], np.cumsum(p)))
            s = cs[n:] - cs[:-n]
            idx = np.nonzero(s == n)[0]
            if len(idx):
                off = int(idx[0]) * stride + r
                arr = raw[off:off + stride * n:stride]
                hist = sorted(collections.Counter(arr.tolist()).items())[:10]
                hits.append((stride, r, off, hist))
    for h in hits:
        print("   stride=%d res=%d offset=%d значения=%s" % h)
    if not hits:
        print("   ничего")


def main():
    path = sys.argv[1]
    raw, sf = load(path)
    print("файл: %s  распаковано: %d  карта: %s" % (path, raw.size, sf.mapdata.get("name")))
    flat_windows(raw)
    strided_windows(raw)
    print("== вложенный .h3m / zlib")
    for val in (32400, 180):
        pat = val.to_bytes(4, "little")
        print("   u32 %d: %d вхождений" % (val, raw.tobytes().count(pat)))
    print("   zlib-потоков: 0 (см. docs/SAVE_FORMAT.md §1)")


if __name__ == "__main__":
    main()
