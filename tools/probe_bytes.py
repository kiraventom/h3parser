#!/usr/bin/env python3
"""Разовая проба: по-байтовый дамп маленького участка с точными смещениями."""
import sys


def dump(raw, start, end):
    for p in range(start, end):
        print("%#08x  %02x  %3d  %r" % (p, raw[p], raw[p],
                                        chr(raw[p]) if 32 <= raw[p] < 127 else "."))


if __name__ == "__main__":
    raw = open(sys.argv[1], "rb").read()
    dump(raw, int(sys.argv[2], 0), min(int(sys.argv[3], 0), len(raw)))
