#!/usr/bin/env python3
"""Разовая проба: статистика байтов map_settings по 66 сейвам."""
import sys, os, glob, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gm1map import parse_save

SAVES = "examples/saves/old"


def load():
    out = []
    for f in sorted(glob.glob(os.path.join(SAVES, "*.GM1"))):
        r = parse_save(f)
        ta = [s for s in r["sections"] if s["name"] == "tiles"][0]["offset"]
        out.append((os.path.basename(f), r["raw"], ta))
    return out


def stat(saves, start, end):
    cols = {}
    for name, raw, ta in saves:
        for p in range(start, end):
            cols.setdefault(p, set()).add(raw[p])
    return cols


def main():
    saves = load()
    a, b = int(sys.argv[1], 0), int(sys.argv[2], 0)
    cols = stat(saves, a, b)
    for p in range(a, b):
        vals = cols[p]
        s = " ".join("%02x" % v for v in sorted(vals)[:8])
        n = len(vals)
        tag = ""
        if vals == {0}:
            tag = "always0"
        elif vals <= {0, 1}:
            nz = sum(1 for _, raw, _ in saves if raw[p])
            tag = "bool nz=%d/%d" % (nz, len(saves))
        print("%#08x  n=%-3d %-24s %s" % (p, n, s, tag))


if __name__ == "__main__":
    main()
