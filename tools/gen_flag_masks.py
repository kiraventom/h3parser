#!/usr/bin/env python3
"""gen_flag_masks — маски полотна флага на спрайтах карты.

В спрайтах городов, жилищ и шахт флаг уже нарисован: древко и полотно.
Внутренность полотна в одних спрайтах прозрачная (сквозь неё видно террейн),
в других залита чёрным (жилище гидр) или цветом. Игра заливает её цветом
игрока; чтобы повторить это в таймлапсе, нужна маска — какие пиксели клетки
красить. Полотно в спрайтах игры — всегда один и тот же рисунок: 14×5 с
чёрным контуром (внутренность) или 15×7 целиком, клином влево или вправо от
древка. Поэтому маска ищется по шаблону, а не выписывается руками.

Читает готовые таблицы `data/*.png`, собранные `tools/gen_sprites.py`, и
пишет `data/flag_masks.json`:

    {"town_sprites": {"avccast0": [[x, y, w, h, [[x0, x1], ...]]], ...}}

Координаты — пиксели клетки таблицы, прогоны `[x0, x1]` — по строкам
относительно `(x, y)`, край включён.

    python3 tools/gen_flag_masks.py            # записать data/flag_masks.json
    python3 tools/gen_flag_masks.py --report    # только посчитать, не писать
"""
import argparse
import json
import os
import sys
from collections import deque

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(HERE), "data")

# --- шаблоны полотна (при клетке 32×32) -------------------------------------
# Внутренность: клин влево, 14 px в ширину и 5 в высоту.
CLOTH_INNER = (
    "........######",
    "....#########.",
    "###########...",
    "....#########.",
    "........######",
)
# Целиком, вместе с контуром: 15×7 — так нарисовано жилище гидр (заливка чёрным).
CLOTH_SOLID = (
    "..........####",
    ".....##########",
    "..###########..",
    "############...",
    "..###########..",
    ".....##########",
    ".........#####.",
)


def _mask(rows):
    return frozenset((x, y) for y, row in enumerate(rows)
                     for x, ch in enumerate(row) if ch == "#")


def _mirror(rows):
    return tuple(row[::-1] for row in rows)


# Полотно бывает и правым (зеркальным) клином: у городов флаги стоят по обе
# стороны от ворот, у шахт — как нарисовано.
INNER = (_mask(CLOTH_INNER), _mask(_mirror(CLOTH_INNER)))
SOLID = (_mask(CLOTH_SOLID), _mask(_mirror(CLOTH_SOLID)))

BLACK = 200         # сумма RGB: темнее — «контур полотна»
CLOTH_AREA = 34     # меньше — не полотно, а щель/тень той же формы
BLACK_AREA = 55     # чёрное полотно целиком — не меньше
DARK_BORDER = 0.6   # доля чёрных пикселей вокруг полотна


def normalized(cell):
    """Прозрачные пиксели — все в (0, 0, 0, 0): под альфой 0 цвет разный."""
    cell = cell.convert("RGBA")
    px = cell.load()
    for y in range(cell.height):
        for x in range(cell.width):
            r, g, b, a = px[x, y]
            if a < 10:
                px[x, y] = (0, 0, 0, 0)
    return cell


def near(colour, seed):
    """Тот же цвет: полотно в спрайтах залито одним цветом, без градиента.

    Сравнение идёт с цветом «зерна» области, а не с соседом: иначе заливка
    утянула бы область в соседний цвет.
    """
    return colour == seed


def flat_comps(cell, min_area=25, max_area=400):
    """4-связные области близких цветов, не выходящие на край клетки.

    «Не выходят на край» — значит заперты в спрайте: снаружи фон прозрачный,
    и всё, что с ним связано, краем не считается. Полотно — как раз такая
    запертая область (внутренность в контуре).
    """
    w, h = cell.size
    px = cell.load()
    seen = [[False] * w for _ in range(h)]
    out = []
    for y in range(h):
        for x in range(w):
            if seen[y][x]:
                continue
            colour = px[x, y]
            queue = deque([(x, y)])
            seen[y][x] = True
            pts = []
            edge = False
            while queue:
                cx, cy = queue.popleft()
                pts.append((cx, cy))
                if cx in (0, w - 1) or cy in (0, h - 1):
                    edge = True
                if len(pts) > max_area:
                    break
                for nx, ny in ((cx + 1, cy), (cx - 1, cy),
                               (cx, cy + 1), (cx, cy - 1)):
                    if (0 <= nx < w and 0 <= ny < h and not seen[ny][nx]
                            and near(px[nx, ny], colour)):
                        seen[ny][nx] = True
                        queue.append((nx, ny))
            if not edge and min_area <= len(pts) <= max_area:
                out.append((pts, colour))
    return out


def match(pts, template):
    """Доля пикселей области, попавших в шаблон при лучшем сдвиге.

    1.0 — область целиком лежит в полотне (полотно бывает частично закрыто
    соседним спрайтом, тогда доля меньше).
    """
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    bx, by = min(xs), min(ys)
    bw, bh = max(xs) - bx + 1, max(ys) - by + 1
    tw = max(p[0] for p in template) + 1
    th = max(p[1] for p in template) + 1
    if bw > tw or bh > th:
        return 0.0
    rel = [(x - bx, y - by) for x, y in pts]
    best = 0.0
    for dy in range(-1, th - bh + 2):
        for dx in range(-1, tw - bw + 2):
            hit = sum(1 for x, y in rel if (x + dx, y + dy) in template)
            if hit > best:
                best = hit
                if best == len(pts):
                    return 1.0
    return best / float(len(pts))


def border_dark(cell, pts):
    """Доля тёмных непрозрачных пикселей вокруг области (контур полотна)."""
    px = cell.load()
    inside = set(pts)
    around = set()
    for x, y in pts:
        for p in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if p not in inside:
                around.add(p)
    dark = total = 0
    for x, y in around:
        if 0 <= x < cell.width and 0 <= y < cell.height:
            r, g, b, a = px[x, y]
            total += 1
            if a >= 200 and r + g + b < BLACK:
                dark += 1
    return dark / float(total or 1)


def pole_ok(cell, pts):
    """Сбоку от полотна — древко: непрозрачная полоса во всю его высоту.

    Полотно смотрит от древка наружу, поэтому древко бывает и справа
    (клин влево), и слева (клин вправо — так нарисованы вторые флаги городов
    и часть шахт); проверяются обе стороны.
    """
    px = cell.load()
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    for x in (x0 - 3, x0 - 2, x0 - 1, x1 + 1, x1 + 2, x1 + 3):
        if not 0 <= x < cell.width:
            continue
        if all(px[x, y][3] >= 200 for y in range(y0, y1 + 1)):
            return True
    return False


def cloth_of(cell):
    """Маски полотна на клетке: [(список (x, y))]."""
    cell = normalized(cell)
    out = []
    for pts, colour in flat_comps(cell):
        opaque = colour[3] >= 200
        black = opaque and sum(colour[:3]) < BLACK
        if black:
            # чёрное полотно: внутренность 14×5 в контуре (жилище гидр) или
            # 15×7 целиком, контуром наружу
            ok = (max(match(pts, t) for t in INNER) >= 0.85
                  or (len(pts) >= BLACK_AREA
                      and max(match(pts, t) for t in SOLID) >= 0.85))
        else:
            # прозрачная или залитая цветом внутренность: вокруг чёрный контур
            ok = (len(pts) >= CLOTH_AREA
                  and max(match(pts, t) for t in INNER) >= 0.90
                  and border_dark(cell, pts) >= DARK_BORDER)
        if ok and pole_ok(cell, pts):
            out.append(pts)
    return out


def box_of(pts):
    """Маска в компактном виде: [x, y, w, h, строки из «#» и «.»]."""
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    x0, y0 = min(xs), min(ys)
    w, h = max(xs) - x0 + 1, max(ys) - y0 + 1
    rows = []
    for i in range(h):
        row = sorted(x - x0 for x, y in pts if y == y0 + i)
        rows.append("".join("#" if x in row else "." for x in range(w)))
    return [x0, y0, w, h, rows]


def _dump(meta, fh):
    """JSON, где каждая клетка — одна строка: файл читается глазами."""
    fh.write("{\n")
    keys = list(meta)
    for i, key in enumerate(keys):
        comma = "," if i < len(keys) - 1 else ""
        value = meta[key]
        if not isinstance(value, dict):
            fh.write(' %s: %s%s\n'
                     % (json.dumps(key, ensure_ascii=False),
                        json.dumps(value, ensure_ascii=False), comma))
            continue
        fh.write(' %s: {\n' % json.dumps(key, ensure_ascii=False))
        names = list(value)
        for j, name in enumerate(names):
            fh.write("  %s: %s%s\n"
                     % (json.dumps(name, ensure_ascii=False),
                        json.dumps(value[name], ensure_ascii=False),
                        "," if j < len(names) - 1 else ""))
        fh.write(" }%s\n" % comma)
    fh.write("}\n")


def table_cells(table):
    """Клетки таблицы: ключ → картинка клетки целиком."""
    with open(os.path.join(DATA, table + ".json"), encoding="utf-8") as fh:
        meta = json.load(fh)
    sheet = Image.open(os.path.join(DATA, table + ".png")).convert("RGBA")
    cw, ch = meta["cell_width"], meta["cell_height"]
    key = {"town_sprites": "towns", "dwelling_sprites": "dwellings",
           "mine_sprites": "mines", "object_sprites": "objects"}.get(table)
    if table == "mine_sprites":
        names = {"%s/%s" % (res, terr): idx
                 for res, by in meta["mines"].items()
                 for terr, idx in by.items()}
    else:
        names = meta.get(key) or {}
    return {str(name): sheet.crop((idx * cw, 0, (idx + 1) * cw, ch))
            for name, idx in names.items()}


TABLES = ("town_sprites", "dwelling_sprites", "mine_sprites")


def build(report=False):
    masks = {}
    for table in TABLES:
        table_masks = {}
        empty = []
        for name, cell in sorted(table_cells(table).items()):
            boxes = [box_of(pts) for pts in cloth_of(cell)]
            if boxes:
                table_masks[name] = sorted(boxes)
            else:
                empty.append(name)
        masks[table] = table_masks
        print("%-17s клеток %3d, с полотном %3d, полотен %3d%s"
              % (table, len(table_cells(table)), len(table_masks),
                 sum(len(v) for v in table_masks.values()),
                 (", без полотна: " + ", ".join(empty)) if empty else ""))
    if report:
        return masks
    path = os.path.join(DATA, "flag_masks.json")
    out = {"note": "маски полотна флага на спрайтах карты; собраны "
                   "tools/gen_flag_masks.py по data/*_sprites.png",
           "index": "таблица -> имя клетки -> [[x, y, w, h, строки из «#» "
                    "и «.»]]: левый верхний угол и рисунок полотна в "
                    "пикселях клетки"}
    out.update(masks)
    with open(path, "w", encoding="utf-8") as fh:
        _dump(out, fh)
    print("записано", path)
    return masks


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--report", action="store_true",
                    help="только посчитать, файл не писать")
    build(ap.parse_args().report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
