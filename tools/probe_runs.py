#!/usr/bin/env python3
"""Разовая проба: карта участков секции (нули/не-нули) + контекст."""
import sys


def runs(raw, start, end, minzero=8):
    p = start
    while p < end:
        if raw[p] == 0:
            q = p
            while q < end and raw[q] == 0:
                q += 1
            if q - p >= minzero:
                print("%#08x  zero x%d" % (p, q - p))
                p = q
            else:
                print("%#08x  small-zero x%d %s" % (p, q - p, raw[p:q].hex()))
                p = q
        else:
            q = p
            while q < end and raw[q] != 0:
                q += 1
            print("%#08x  data x%-5d %s" % (p, q - p, raw[p:min(q, p + 32)].hex()))
            p = q


if __name__ == "__main__":
    raw = open(sys.argv[1], "rb").read()
    start = int(sys.argv[2], 0)
    end = min(int(sys.argv[3], 0), len(raw))
    runs(raw, start, end)
