#!/usr/bin/env python3
"""Разовая проба: дамп/исследование секции object_properties."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gm1map import parse_save

SAVES = "examples/saves/old"


def hexdump(raw, start, end, base=None, width=16):
    base = start if base is None else base
    for p in range(start, end, width):
        chunk = raw[p:p + width]
        hx = " ".join("%02x" % b for b in chunk)
        asc = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        print("%08x  %-47s  %s" % (p, hx, asc))


if __name__ == "__main__":
    name = sys.argv[1] if len(sys.argv) > 1 else "323.GM1"
    r = parse_save(os.path.join(SAVES, name))
    secs = {s["name"]: s for s in r["sections"]}
    op = secs["object_properties"]
    print("# object_properties %#x .. %#x (%d)" % (op["offset"], op["offset"] + op["size"], op["size"]))
    start = int(sys.argv[2], 0) if len(sys.argv) > 2 else op["offset"]
    end = int(sys.argv[3], 0) if len(sys.argv) > 3 else op["offset"] + op["size"]
    hexdump(r["raw"], start, end)
