#!/usr/bin/env python3
"""Разовая проба: границы HotA-хвоста по 66 сейвам."""
import sys, os, glob, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gm1map import parse_save
from gm1props import Cursor

SAVES = "examples/saves/old"


def tail_start(raw, fog_end):
    c = Cursor(raw, fog_end)
    c.u32(); c.u32()                       # channels, factions
    for _ in range(40):
        n = c.u16()
        if n > 3000:
            raise ValueError("vec %d n=%d" % (_, n))
        c.skip(4 * n)
    vecs_end = c.pos
    uni = c.u16()
    c.skip(uni * 16)
    uni_end = c.pos
    banks = c.u16()
    for _ in range(banks):
        vn = c.peek_u16(c.pos + 89)
        c.skip(91 + 4 * vn)
    return {"vecs": vecs_end, "uni_end": uni_end, "banks": banks,
            "state": c.pos}


def main():
    for f in sorted(glob.glob(os.path.join(SAVES, "*.GM1")))[:6] + \
             sorted(glob.glob(os.path.join(SAVES, "*.GM1")))[-3:]:
        r = parse_save(f)
        raw = r["raw"]
        secs = {s["name"]: s for s in r["sections"]}
        hd3 = raw.rfind(b"HD3\x00")
        try:
            t = tail_start(raw, secs["fog_of_war"]["offset"] + 64800)
        except Exception as e:
            print(os.path.basename(f), "ERR", e)
            continue
        st = t["state"]
        head = struct.unpack_from("<II", raw, st)
        print("%-9s vecs=%#x uni=%#x banks=%-4d state=%#x hd3=%#x state_size=%-6d "
              "first_u32=%d second_u32=%d"
              % (os.path.basename(f), t["vecs"], t["uni_end"], t["banks"],
                 st, hd3, hd3 - st, head[0], head[1]))


if __name__ == "__main__":
    main()
