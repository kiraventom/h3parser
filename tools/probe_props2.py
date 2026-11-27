#!/usr/bin/env python3
"""Разовая проба: пошаговый разбор object_properties по спеке H3SVG (42.2)."""
import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gm1map import parse_save

SAVES = "examples/saves/old"


class R:
    def __init__(self, raw, p):
        self.raw, self.p = raw, p

    def u8(self):
        v = self.raw[self.p]; self.p += 1; return v

    def i8(self):
        v = struct.unpack_from("<b", self.raw, self.p)[0]; self.p += 1; return v

    def u16(self):
        v = struct.unpack_from("<H", self.raw, self.p)[0]; self.p += 2; return v

    def u32(self):
        v = struct.unpack_from("<I", self.raw, self.p)[0]; self.p += 4; return v

    def i32(self):
        v = struct.unpack_from("<i", self.raw, self.p)[0]; self.p += 4; return v

    def skip(self, n):
        self.p += n

    def bytes(self, n):
        v = self.raw[self.p:self.p + n]; self.p += n; return v

    def string16(self):
        n = self.u32()
        if n > 10000:
            raise ValueError("string16 len %d @ %#x" % (n, self.p - 4))
        return self.bytes(n)

    def string32(self):
        n = self.u32()
        if n > 10000:
            raise ValueError("string32 len %d @ %#x" % (n, self.p - 4))
        return self.bytes(n)


def troops(r):
    types = [r.i32() for _ in range(7)]
    counts = [r.i32() for _ in range(7)]
    return types, counts


def event_base(r):
    has_guard = r.u8()
    g = None
    if has_guard:
        msg = r.string16()
        hc = r.u8()
        cr = troops(r) if hc else None
        g = (msg, hc, cr)
    exp = r.i32()
    sp = r.i32()
    morale = r.i8()
    luck = r.i8()
    res = [r.i32() for _ in range(7)]
    prim = [r.i8() for _ in range(4)]
    n = r.u8()
    sec = [(r.u8(), r.u8()) for _ in range(n)]
    n = r.u8()
    arts = [r.u8() for _ in range(n)]
    n = r.u8()
    spells = [r.u8() for _ in range(n)]
    n = r.u8()
    crs = []
    for _ in range(n):
        typ = r.u16()
        cnt = struct.unpack_from("<h", r.raw, r.p)[0]
        r.skip(2)
        crs.append((typ, cnt))
    return dict(has_guard=has_guard, exp=exp, sp=sp, morale=morale, luck=luck,
                res=res, prim=prim, sec=sec, arts=arts, spells=spells, crs=crs)


def quest(r):
    t = r.u8()
    payload = None
    if t == 1:
        payload = r.i32()
    elif t == 2:
        payload = [r.i8() for _ in range(4)]
    elif t == 3:
        payload = r.u32()
    elif t == 4:
        payload = r.u32()
    elif t == 5:
        n = r.u8()
        payload = [struct.unpack_from("<h", r.raw, r.p + 2 * i)[0] for i in range(n)]
        r.skip(2 * n)
    elif t == 6:
        n = r.u8()
        payload = []
        for _ in range(n):
            payload.append((struct.unpack_from("<h", r.raw, r.p)[0],
                            struct.unpack_from("<H", r.raw, r.p + 2)[0]))
            r.skip(4)
    elif t == 7:
        payload = [r.i32() for _ in range(7)]
    elif t == 8:
        payload = r.u8()
    elif t == 9:
        payload = r.u8()
    elif t != 0:
        raise ValueError("quest type %d" % t)
    deadline = None
    strings = None
    if t != 0:
        deadline = r.u32()
        strings = [r.string32(), r.string32(), r.string32()]
    return dict(type=t, payload=payload, deadline=deadline, strings=strings)


def reward(r):
    # 12 байт: тип(?) — разберём как 3 x i32
    return r.bytes(12)


def main(name="323.GM1"):
    r0 = parse_save(os.path.join(SAVES, name))
    secs = {s["name"]: s for s in r0["sections"]}
    op = secs["object_properties"]
    raw = r0["raw"]
    end = op["offset"] + op["size"]
    r = R(raw, op["offset"])

    def table(label, cnt_reader, item_reader):
        start = r.p
        n = cnt_reader()
        print("%-22s @ %#08x count=%-5d" % (label, start, n), end=" ")
        items = []
        try:
            for i in range(n):
                items.append(item_reader(r))
        except Exception as e:
            print("ОШИБКА на записи %d (%#x): %s" % (i, r.p, e))
            return None
        print("-> %#08x (%d байт)" % (r.p, r.p - start))
        return items

    ev = table("events", r.u16, event_base)
    if ev is None:
        return
    tr = table("treasures", r.u16, lambda rr: (rr.string16(), (lambda hc: troops(rr) if hc else None)(rr.u8())))
    if tr is None:
        return
    mo = table("monsters", r.u16, lambda rr: (rr.string16(), [rr.i32() for _ in range(7)], rr.u8()))
    if mo is None:
        return
    sh = table("seers_huts", r.u16, lambda rr: (quest(rr), reward(rr), rr.u8(), rr.u8(), rr.u8()))
    if sh is None:
        return
    qg = table("quest_guards", r.u16, lambda rr: (quest(rr), rr.u8()))
    if qg is None:
        return
    print("позиция после quest_guards: %#x, до конца секции %d байт" % (r.p, end - r.p))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "323.GM1")
