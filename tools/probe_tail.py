#!/usr/bin/env python3
"""Разовая проба: поиск границ таблиц в хвосте object_properties."""
import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gm1map import parse_save

SAVES = "examples/saves/old"


def main(name="323.GM1"):
    r0 = parse_save(os.path.join(SAVES, name))
    secs = {s["name"]: s for s in r0["sections"]}
    op = secs["object_properties"]
    raw = r0["raw"]
    base = op["offset"]
    sec = raw[base:base + op["size"]]
    n = len(sec)
    print("section size %#x" % n)
    # хвост: obelisks 48, num_obelisks(u8), num_boats(u8), num_garrisons(u8)
    print("num_obelisks  %#x = %d" % (n - 0x31, sec[n - 0x31]))
    print("num_boats     %#x = %d" % (n - 0x32, sec[n - 0x32]))
    print("num_garrisons %#x = %d" % (n - 0x33, sec[n - 0x33]))
    dwell_end = n - 0x33
    print("dwell_end     %#x" % dwell_end)

    def valid_dwell(s):
        if s + 75 > n:
            return False
        owner = sec[s]
        cls = sec[s + 1]
        sub = sec[s + 2]
        types = list(sec[s + 3:s + 7])
        counts = struct.unpack_from("<4H", sec, s + 7)
        x, y, z = sec[s + 15], sec[s + 16], sec[s + 17]
        if cls not in (17, 20):
            return False
        if z > 1 or x > 190 or y > 190:
            return False
        return True

    cands = []
    for s in range(0, dwell_end):
        if (dwell_end - s) % 75:
            continue
        if all(valid_dwell(s + 75 * k) for k in range((dwell_end - s) // 75)):
            cands.append(s)
    print("кандидаты начала dwellings:", ["%#x" % c for c in cands])
    for c in cands:
        cnt = (dwell_end - c) // 75
        print("  %#x: %d записей, u16 перед = %#x (%d), байты %s"
              % (c, cnt, struct.unpack_from("<H", sec, c - 2)[0],
                 struct.unpack_from("<H", sec, c - 2)[0],
                 " ".join("%02x" % b for b in sec[c - 8:c])))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "323.GM1")
