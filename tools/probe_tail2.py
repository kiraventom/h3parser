#!/usr/bin/env python3
"""Разовая проба: разбор HotA-хвоста (после банков) до трейлера HD3."""
import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gm1map import parse_save
from gm1props import Cursor

SAVES = "examples/saves/old"

CMD_SUB_SZ = {0: 16, 1: 8, 2: 12, 3: 12, 4: 12, 5: 12, 6: 4, 7: 12, 8: 12, 9: 8}


def event_stream(c, count, verbose=False):
    tags = {}
    for i in range(count):
        tag = c.raw[c.pos]
        tags[tag] = tags.get(tag, 0) + 1
        if tag == 0:
            c.skip(1)
        elif tag in (1, 2):
            c.skip(15)
        elif tag == 3:
            c.skip(8)
        elif tag == 4:
            c.skip(8)
        elif tag == 5:
            c.skip(9)
        elif tag == 6:
            c.skip(37)
        elif tag == 7:
            c.skip(15)
        elif tag == 8:
            c.skip(8)
        elif tag == 9:
            c.skip(19)
        elif tag == 0x0A:
            c.skip(3)
        elif tag == 0x0B:
            n = c.peek_u16(c.pos + 2)
            if n > 2000:
                raise ValueError("fog_reveal n=%d at %#x" % (n, c.pos))
            c.skip(4 + 8 * n)
        elif tag == 0x0C:
            sub = c.peek_u32(c.pos + 6)
            sz = CMD_SUB_SZ.get(sub, 8)
            if sub == 6:
                c.skip(14)
            elif sub == 8:
                c.skip(22)
            elif sub == 9:
                c.skip(18)
            elif sub == 2:
                c.skip(26)
            elif sub == 3:
                c.skip(22)
            elif sub == 7:
                c.skip(22)
            else:
                c.skip(10 + sz)
        else:
            raise ValueError("неизвестный тег события %#x в %#x" % (tag, c.pos))
    return tags


def main(name):
    r = parse_save(os.path.join(SAVES, name))
    raw = r["raw"]
    hd3 = raw.rfind(b"HD3\x00")
    # начало хвоста: считаем от конца секций gm1map
    secs = {s["name"]: s for s in r["sections"]}
    start = secs["hota_extra"]["offset"]
    c = Cursor(raw, start, hd3)
    # 40 векторов и т.д. уже проверено; здесь старт — сразу после банков
    if len(sys.argv) > 2:
        c.pos = int(sys.argv[2], 0)
    n_ev = c.u32("events")
    print("события:", n_ev)
    tags = event_stream(c, n_ev)
    print("теги:", {hex(k): v for k, v in sorted(tags.items())})
    print("после событий", hex(c.pos))
    n = c.u32("coords")
    print("координат:", n)
    c.skip(n * 12)
    print("step2:", c.u32())
    n = c.u32("pandora")
    print("пандора:", n)
    c.skip(n * 18)
    n = c.u32("monsters")
    print("монстры:", n)
    c.skip(n * 33)
    n = c.u32("resources")
    print("ресурсы:", n)
    c.skip(n * 18)
    print("после счётчиков", hex(c.pos), "до HD3", hd3 - c.pos)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "323.GM1")
