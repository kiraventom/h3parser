#!/usr/bin/env python3
"""Полный парсер сейва HoMM3/HotA (.GM1): карта, объекты, маски клеток, города.

Что реально читается из файла (см. SAVE_FORMAT.md):

  * заголовок H3SVG: версия игры, имя/описание карты, размер карты;
  * таблица прототипов объектов: `[u16 len][имя .def][тело 33]` (1502 записи),
    тело: 2 байта + 4 + 2 + три 6-байтных маски (проходимость/посещение/триггер)
    + u32 id типа;
  * список экземпляров объектов: записи по 5 байт `[x:u8][y:u8][z:u8][def:u16]`
    (u32-счётчик = 8901 на разобранной карте; сюда входят города, шахты,
    банки, святыни и 5463 объекта декора);
  * маска клеток (туман/видимость): 32400 записей по 2 байта
    (`visibility` — битмаска игроков, `has_adjacent_monster`);
  * города (свой сканер, сверяется с h3sed): `[id][owner][..][type][x][y][z]`
    + 56 байт гарнизона + `[u16 namelen][имя в cp1251]`;
  * герои — через вендорный h3sed (сверочный эталон, а не цель парсера).

Террейн «тип под каждой клеткой» в сейве ЕСТЬ (найдено 2026-11-27): это поле
`terrain_type` — первый байт каждой из 32 400 записей `Tile` (записи переменной
длины, 22 байта + 4 байта на объект отрисовки; см. SAVE_FORMAT.md §5, карту
байтов строит `tools/gm1map.py`). Поэтому `--terrain` печатает сетку **из
файла**, с трассировкой каждой клетки до offset поля.

Старая РЕКОНСТРУКЦИЯ из декора (`AVLdun/AVcact/AVLyuc` = песок, `avlxgr` =
трава, остальные семейства — по близости к якорям, затем сглаживание 11×11)
оставлена только для сравнения под флагом `--terrain-reconstructed` и
результатом не считается.

Использование:

    python3 tools/gm1parse.py SAVE.GM1 --json out.json
    python3 tools/gm1parse.py SAVE.GM1 --terrain        # 180 строк по 180 чисел (из файла)
    python3 tools/gm1parse.py SAVE.GM1 --terrain-names  # то же именами
    python3 tools/gm1parse.py SAVE.GM1 --terrain-reconstructed   # старая реконструкция
    python3 tools/gm1parse.py SAVE.GM1 --objects        # строка на объект
    python3 tools/gm1parse.py SAVE.GM1 --masks          # маска клеток
    python3 tools/gm1parse.py SAVE.GM1 --summary
"""
import argparse
import collections
import json
import os
import re
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from h3parser.i18n import add_language, select_language, tr as translate  # noqa: E402
from h3parser._diagnostics import terrain_label, ui  # noqa: E402

__version__ = "1.1"

# --------------------------------------------------------------------------
# Террейны HoMM3 (порядок из игры/map editor)
# --------------------------------------------------------------------------
TERRAIN_NAMES = {
    0: "dirt", 1: "sand", 2: "grass", 3: "snow", 4: "swamp", 5: "rough",
    6: "subterranean", 7: "lava", 8: "water", 9: "rock", 10: "highlands",
    11: "wasteland",          # новый террейн HotA 1.7 (в SoD его нет)
}

# Семейства декора карты и их террейн. Якоря («однозначные» имена H3):
#   AVLdun*  — барханы (sand)
#   AVcact*  — кактусы (sand)
#   AVLyuc*  — юкка (sand)
#   avlxgr*  — трава (grass)
#   AVLmtg*  — «гора на траве» (grass)
# Остальные семейства классифицируются статистически: см. build_terrain().
SAND_ANCHORS = ("dun", "cact", "yuc")
GRASS_ANCHORS = ("xgr", "mtg")

TOWN_DEF_RX = re.compile(r"^av(c|chf)", re.I)   # AVCramf0/AVCcasf0/AVChfor0 ...
DEF_NAME_RX = re.compile(rb".{4,40}\.def$", re.I)
DEF_SUFFIX_RX = re.compile(rb"\.def", re.I)


# --------------------------------------------------------------------------
# 1. Контейнер: многомемберный gzip с битым CRC (HotA пишет сейв кусками)
# --------------------------------------------------------------------------
def gunzip_save(path):
    """Распаковывает .GM1. Возвращает bytes. CRC/ISIZE не проверяются."""
    with open(path, "rb") as f:
        data = f.read()
    out = bytearray()
    pos, n = 0, len(data)
    while pos < n - 10 and data[pos:pos + 3] == b"\x1f\x8b\x08":
        flg = data[pos + 3]
        p = pos + 10
        if flg & 0x04:                                   # FEXTRA
            xlen = struct.unpack_from("<H", data, p)[0]
            p += 2 + xlen
        if flg & 0x08:                                   # FNAME
            p = data.index(b"\x00", p) + 1
        if flg & 0x10:                                   # FCOMMENT
            p = data.index(b"\x00", p) + 1
        if flg & 0x02:                                   # FHCRC
            p += 2
        dec = zlib.decompressobj(-15)                    # raw deflate, без adler
        try:
            out += dec.decompress(data[p:])
        except zlib.error:
            pass
        if not dec.eof:                                  # поток оборван
            break
        pos = n - len(dec.unused_data) + 8               # пропустить CRC32+ISIZE
    return bytes(out)


# --------------------------------------------------------------------------
# 2. Заголовок: версия, имя/описание карты, размер
# --------------------------------------------------------------------------
PRINTABLE_RUN_RX = re.compile(rb"[\x20-\xff]{3,}")


def parse_header(raw):
    """Версия игры + имя и описание карты + размер карты.

    HotA пишет в заголовок несколько строк с однобайтовыми маркерами
    (`[marker][text]`): ник, дата, имя карты, описание. Описание — самая
    длинная строка; имя карты — строка непосредственно перед ней.
    """
    info = {"magic": raw[:5].decode("latin-1", "replace"),
            "version_major": None, "version_minor": None,
            "map": None, "description": None, "size": None,
            "nick": None, "date": None, "strings": []}
    if len(raw) >= 16:
        info["version_major"] = struct.unpack_from("<I", raw, 8)[0]
        info["version_minor"] = struct.unpack_from("<I", raw, 12)[0]
    runs = []
    for m in PRINTABLE_RUN_RX.finditer(raw[:0x400]):
        if m.start() < 8:                    # "H3SVG" и версия — не строки
            continue
        txt = m.group(0).decode("latin-1", "replace").strip()
        if txt and not txt.startswith("ÿ"):
            runs.append((m.start(), txt))
    info["strings"] = [t for _, t in runs]
    if runs:
        info["nick"] = runs[0][1]
        if len(runs) > 1:
            info["date"] = runs[1][1]
        # описание — самая длинная строка, имя карты — предыдущая
        longest = max(range(len(runs)), key=lambda i: len(runs[i][1]))
        info["description"] = runs[longest][1]
        if longest > 0:
            info["map"] = runs[longest - 1][1]
    blob = raw[:4096].decode("latin-1", "replace")
    msz = re.search(r"\bsize\s+(\d+)", blob)
    if msz:
        info["size"] = int(msz.group(1))
    for txt in info["strings"]:
        if txt.lower().endswith(".h3m"):
            info["map_file"] = txt
            break
    return info


# --------------------------------------------------------------------------
# 3. Таблица прототипов объектов
# --------------------------------------------------------------------------
DEF_BODY_LEN = 33           # тело записи после имени


def find_def_table(raw):
    """Ищет таблицу `[u16 len][имя .def][33 байта]`.

    Возвращает (start, names, body_of, end). Имена — как в файле (bytes).
    """
    cands = []
    for m in DEF_SUFFIX_RX.finditer(raw):
        end = m.end()
        k = m.start()
        while k > m.start() - 48 and 32 <= raw[k - 1] < 127:
            k -= 1
        namelen = end - k
        if 4 <= namelen <= 40 and k >= 2:
            if struct.unpack_from("<H", raw, k - 2)[0] == namelen and DEF_NAME_RX.match(raw[k:end]):
                cands.append((k - 2, raw[k:end]))
    if not cands:
        raise ValueError("таблица прототипов не найдена")

    def chain(start):
        """Последовательный проход по записям от start."""
        pos, names, bodies = start, [], []
        while pos + 2 <= len(raw):
            nlen = struct.unpack_from("<H", raw, pos)[0]
            if not 4 <= nlen <= 40:
                break
            name = raw[pos + 2:pos + 2 + nlen]
            if not DEF_NAME_RX.match(name):
                break
            body_start = pos + 2 + nlen
            if body_start + DEF_BODY_LEN > len(raw):
                break
            names.append(name)
            bodies.append(raw[body_start:body_start + DEF_BODY_LEN])
            pos = body_start + DEF_BODY_LEN
        return pos, names, bodies

    best = (0, None, None, None)
    covered = -1
    for start, _name in sorted(cands):
        if start < covered:          # уже внутри проверенной цепочки
            continue
        pos, names, bodies = chain(start)
        covered = pos
        if len(names) > best[0]:
            best = (len(names), start, names, (pos, names, bodies))
    cnt, start, _n, (pos, names, bodies) = best
    return start, names, bodies, pos


def def_masks(body):
    """Три 6-байтные маски и id типа из тела записи прототипа."""
    # тело: [u8][u8][u32][u16] + 3x6 масок + u32 id + u16 + u8*3
    if len(body) < 26:
        return None, None
    blocking = body[8:14]
    visitor = body[14:20]
    trigger = body[20:26]
    type_id = struct.unpack_from("<I", body, 26)[0] if len(body) >= 30 else None
    return (blocking, visitor, trigger), type_id


# --------------------------------------------------------------------------
# 4. Список экземпляров объектов
# --------------------------------------------------------------------------
OBJ_REC_LEN = 5             # [x:u8][y:u8][z:u8][def:u16]


def find_objects(raw, table_end, ndefs, window=96):
    """Ищет список `[x][y][z][u16 def]` сразу после таблицы прототипов."""
    best = (0, None, None)
    for start in range(table_end, min(table_end + window, len(raw) - OBJ_REC_LEN)):
        i = start
        objs = []
        while i + OBJ_REC_LEN <= len(raw):
            x, y, z = raw[i], raw[i + 1], raw[i + 2]
            idx = struct.unpack_from("<H", raw, i + 3)[0]
            if not (x <= 255 and y <= 255 and z <= 1 and idx <= ndefs + 8):
                break
            objs.append((start, x, y, z, idx))
            i += OBJ_REC_LEN
        if len(objs) > best[0]:
            best = (len(objs), start, objs)
    start, objs = best[1], best[2] or []
    # перед списком лежит u32 — число объектов; хвост добит нулевыми записями
    # (на 323.GM1: count 8901, разобранных записей 8910 — 9 записей-заполнителей).
    if start and start >= 4:
        declared = struct.unpack_from("<I", raw, start - 4)[0]
        if 0 < declared <= len(objs):
            objs = objs[:declared]
    return start, objs


# --------------------------------------------------------------------------
# 5. Маска клеток (туман/состояние): по 2 байта на клетку
# --------------------------------------------------------------------------
# Значения обеих колонок — битмаски игроков и служебные флаги, т.е. мелкие
# числа. В 1.7.3 это {0, 1, 30, 31}; в 1.8.1 битмаска стала настоящей
# (0…15 при 4 игроках) — поэтому «узкий» набор значений больше не годится,
# берём «любое число ≤ 31» и выбираем колонку по гладкости.
TILE_STATE_MAX = 31
TILE_STATE_TRANS = bytes(1 if b <= TILE_STATE_MAX else 0 for b in range(256))
TILE_STATE_TRANS_NARROW = bytes(1 if b in (0, 1, 30, 31) else 0 for b in range(256))


def find_tile_state_candidates(raw, ncells, narrow=False):
    """Все кандидаты на регион состояния клеток, лучшие — первыми.

    Регион в файле — 2 байта на клетку (`[u8 state][u8 flags]`). Возвращает
    список (offset, bytes|None, info) по убыванию гладкости колонки:
    гладкая колонка — это и есть маска (туман/видимость).
    """
    flags = raw.translate(TILE_STATE_TRANS_NARROW if narrow else TILE_STATE_TRANS)
    span_len = 2 * ncells
    out = []
    for m in re.finditer(rb"\x01{%d,}" % span_len, flags):
        s, e = m.span()
        # регион = [несколько байт выравнивания] + ncells записей по 2 байта;
        # массив выравниваем по КОНЦУ региона (там он кончается ровно).
        start = e - 2 * ncells
        for parity in (0, 1):
            off = start + parity
            if off < s or off + 2 * (ncells - 1) >= e:
                continue
            win = raw[off::2][:ncells]
            if len(win) < ncells:
                continue
            # гладкость вдоль строки — главный признак правильной колонки
            same = sum(1 for i in range(1, ncells) if win[i] == win[i - 1])
            score = same / (ncells - 1)
            info = {"region_start": s, "region_end": e,
                    "stride": 2, "parity": parity,
                    "smoothness": round(score, 3),
                    "cells_30_31": sum(1 for b in win if b in (30, 31))}
            out.append((score, off, bytes(win), info))
    out.sort(key=lambda t: -t[0])
    return [(off, win, info) for _, off, win, info in out]


def find_tile_state(raw, ncells):
    """Первый (самый гладкий) кандидат: (offset, bytes|None, info)."""
    cands = find_tile_state_candidates(raw, ncells)
    if not cands:
        return None, None, {}
    return cands[0]


# --------------------------------------------------------------------------
# 6. Города (собственный сканер; сверяется с h3sed)
# --------------------------------------------------------------------------
TOWN_FIXED = 546            # базовая длина записи города (HotA), + длина имени


def _valid_army(raw, off):
    ids = struct.unpack_from("<7I", raw, off)
    counts = struct.unpack_from("<7I", raw, off + 28)
    if len(set(ids)) == 0:
        return False
    for i in range(7):
        if ids[i] == 0xFFFFFFFF:
            if counts[i] != 0:
                return False
        else:
            if ids[i] > 512 or counts[i] == 0 or counts[i] > 0xFFFFFF:
                return False
    return True


def _town_at(raw, off, w, h):
    """Проверяет запись города в offset. Возвращает dict или None.

    Раскладка (совпадает с той, что использует h3sed):
      +0 faction, +1..2 ?, +3 type, +4 x, +5 y, +6 z, +7..8 ?,
      +9..36 7 x u32 id существ, +37..64 7 x u32 количество,
      +65..68 ?, +69..70 u16 длина имени, +71 имя (cp1251),
      дальше постройки/константы до +546+namelen.
    """
    if off < 0 or off + TOWN_FIXED > len(raw):
        return None
    faction, typ, x, y, z = raw[off], raw[off + 3], raw[off + 4], raw[off + 5], raw[off + 6]
    if faction not in (0, 1, 2, 3, 4, 5, 6, 7, 255):
        return None
    if typ > 11 or x >= w or y >= h or z > 1:
        return None
    if not _valid_army(raw, off + 9):
        return None
    nlen = struct.unpack_from("<H", raw, off + 69)[0]
    if not 1 <= nlen <= 16 or off + 71 + nlen > len(raw):
        return None
    name_raw = raw[off + 71:off + 71 + nlen]
    # имена в HotA — cp1251, вплоть до 0xFF ('я'), но без управляющих байт
    if name_raw[0] < 0x20 or any(b < 0x20 for b in name_raw):
        return None
    army = []
    ids = struct.unpack_from("<7I", raw, off + 9)
    counts = struct.unpack_from("<7I", raw, off + 37)
    for i in range(7):
        if ids[i] == 0xFFFFFFFF or not counts[i]:
            army.append(None)
        else:
            army.append({"id": ids[i], "count": counts[i]})
    return {"offset": off, "faction": faction, "type": typ,
            "x": x, "y": y, "z": z,
            "name": name_raw.decode("cp1251", "replace"),
            "army": army, "end": off + TOWN_FIXED + nlen}


def parse_towns(raw, w, h, objects=None, defs=None):
    """Города: объекты-замки из списка объектов + проверка записи города.

    В списке объектов города отмечены дефом `AVC*/AVChfo*` и стоят по
    конвенции (x_объекта = x_города + 2, y совпадает). Найденная запись
    города проверяется по структуре (армия/имя/тип), поэтому ложных
    срабатываний нет. Если якорей нет — полный скан (медленнее).
    """
    towns = {}
    if objects and defs:
        anchors = []
        for x, y, z, idx in objects:
            name = defs[idx] if idx < len(defs) else ""
            if TOWN_DEF_RX.match(name):
                anchors.append((x, y, z))
        for (ax, ay, az) in anchors:
            for tx in (ax - 2, ax, ax + 2):
                if not (0 <= tx < w and 0 <= ay < h):
                    continue
                pat = bytes((tx, ay, az))
                p = raw.find(pat)
                while p >= 0:
                    t = _town_at(raw, p - 4, w, h)
                    if t and (t["x"], t["y"], t["z"]) == (tx, ay, az):
                        towns[t["offset"]] = t
                        break
                    p = raw.find(pat, p + 1)
    if not towns:                      # резервный полный скан
        off = 0
        while off + TOWN_FIXED <= len(raw):
            t = _town_at(raw, off, w, h)
            if t:
                towns[t["offset"]] = t
                off = t["end"]
            else:
                off += 1
    return [towns[k] for k in sorted(towns)]


# --------------------------------------------------------------------------
# 7. Герои — через вендорный h3sed (эталон для сверки)
# --------------------------------------------------------------------------
def _h3sed_path():
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(here)
    cands = [os.path.join(root, "vendor", "h3sed", "src"),
             os.path.join(root, "vendor", "stub")]
    for p in cands:
        if p not in sys.path:
            sys.path.append(p)
    return cands[0]


def parse_heroes(path, sf=None):
    """Герои через h3sed. Возвращает (list, error_or_None).

    `sf` — уже разобранный Savefile, чтобы не читать сейв дважды.
    """
    try:
        if sf is None:
            _h3sed_path()
            import logging
            logging.getLogger("h3sed").setLevel(logging.CRITICAL)
            from h3sed.metadata import Savefile
            sf = Savefile(path)
    except Exception as exc:                     # pragma: no cover
        return [], "%s: %s" % (type(exc).__name__, exc)
    heroes = []
    for h in sf.heroes:
        p = h.profile
        heroes.append({
            "name": getattr(h, "name", None),
            "x": p.x, "y": p.y, "z": p.z,
            "level": getattr(p, "level", None),
            "faction": getattr(p, "faction", None),
            "on_map": getattr(p, "on_map", None),
            "attack": getattr(p, "attack", None),
            "defense": getattr(p, "defense", None),
            "power": getattr(p, "power", None),
            "knowledge": getattr(p, "knowledge", None),
            "army": [{"name": u.name, "count": u.count} for u in (h.army or []) if u and u.count],
        })
    return heroes, None


# --------------------------------------------------------------------------
# 8. Террейн: настоящий (секция Tile) + реконструкция из декора (резерв)
# --------------------------------------------------------------------------
def decor_family(name):
    """Семейство декора: 'avlxs', 'avldun', 'ava', ...; None для не-декора."""
    base = name.lower().replace(".def", "")
    base = re.sub(r"\d+$", "", base)
    return base or None


def _is_decor(name):
    n = name.lower()
    return n.startswith("avl") or n.startswith("ava") or n.startswith("avgfl")


def build_terrain(objects, defs, w, h):
    """Реконструкция сетки террейна из декора карты.

    Алгоритм (детерминированный, только из данных сейва):
      1. Якоря: клетки, занятые `*dun*/*cact*/*yuc*` -> sand(1),
         `*xgr*/*mtg*` -> grass(2).
      2. Каждое остальное семейство декора относим к песку или траве по
         большинству его объектов в радиусе R от якоря соответствующего типа
         (если перевес < 2:1 — семейство не используется).
      3. Клетка получает террейн объекта, который на ней стоит (`direct`);
         пустые клетки — террейн ближайшего объекта с известным семейством
         (`nearest`); если известных объектов нет вообще — доминирующий
         террейн карты (`default`).
    Возвращает (grid[y][x], source[y][x], статистика).
    """
    ncells = w * h
    pts = []          # (x, y, family)
    for x, y, z, idx in objects:
        if x >= w or y >= h:
            continue
        name = defs[idx] if idx < len(defs) else ""
        if _is_decor(name):
            pts.append((x, y, decor_family(name)))
    anchors = {0: set(), 1: set()}
    for x, y, fam in pts:
        if any(a in fam for a in SAND_ANCHORS):
            anchors[1].add((x, y))
        elif any(a in fam for a in GRASS_ANCHORS):
            anchors[0].add((x, y))
    R = 5
    fam_class = {}
    used = collections.Counter()
    for x, y, fam in pts:
        if fam in fam_class:
            continue
        near_sand = sum(1 for (ax, ay) in anchors[1]
                        if abs(ax - x) <= R and abs(ay - y) <= R)
        near_grass = sum(1 for (ax, ay) in anchors[0]
                         if abs(ax - x) <= R and abs(ay - y) <= R)
        if near_sand >= 2 * max(1, near_grass):
            fam_class[fam] = 1
        elif near_grass >= 2 * max(1, near_sand):
            fam_class[fam] = 2
    # классификация семейств по всем их точкам (устойчивее одной точки)
    votes = collections.defaultdict(lambda: [0, 0, 0])   # fam -> [sand, grass, total]
    for x, y, fam in pts:
        v = votes[fam]
        v[2] += 1
        for (ax, ay) in anchors[1]:
            if abs(ax - x) <= R and abs(ay - y) <= R:
                v[0] += 1
                break
        for (ax, ay) in anchors[0]:
            if abs(ax - x) <= R and abs(ay - y) <= R:
                v[1] += 1
                break
    fam_class = {}
    for fam, (s, g, tot) in votes.items():
        if tot == 0:
            continue
        if s >= 0.5 * tot and s >= 2 * g:
            fam_class[fam] = 1
        elif g >= 0.5 * tot and g >= 2 * s:
            fam_class[fam] = 2
    for fam in fam_class:
        used[fam] = votes[fam][2]

    # клетки, где декор стоит непосредственно
    direct_lab = {}
    for x, y, fam in pts:
        cls = fam_class.get(fam)
        if cls is not None:
            direct_lab[(x, y)] = cls

    # плотность каждого класса в окне (2R+1)^2 — сглаживание шума
    R = 5
    dens = {}
    for cls in (1, 2):
        dens[cls] = _box_density([(x, y) for x, y, fam in pts
                                  if fam_class.get(fam) == cls], w, h, R)

    cnt = collections.Counter(c for c in fam_class.values())
    default = cnt.most_common(1)[0][0] if cnt else 1
    grid = [[default] * w for _ in range(h)]
    src = [["default"] * w for _ in range(h)]
    for y in range(h):
        for x in range(w):
            d1, d2 = dens[1][y][x], dens[2][y][x]
            if d1 > d2 and d1 > 0:
                grid[y][x], src[y][x] = 1, "region"
            elif d2 > 0:
                grid[y][x], src[y][x] = 2, "region"
    for (x, y), cls in direct_lab.items():
        grid[y][x], src[y][x] = cls, "direct"
    stats = {"cells": ncells,
             "direct": sum(1 for row in src for c in row if c == "direct"),
             "region": sum(1 for row in src for c in row if c == "region"),
             "default": sum(1 for row in src for c in row if c == "default"),
             "families": {k: used[k] for k in sorted(used)},
             "class_of_family": fam_class,
             "anchors": {"sand_cells": len(anchors[1]),
                         "grass_cells": len(anchors[0])},
             "smoothing_radius": R,
             "default_terrain": default}
    return grid, src, stats


def _box_density(points, w, h, R):
    """Плотность точек в квадрате (2R+1)^2 — через интегральное изображение."""
    I = [[0] * (w + 1) for _ in range(h + 1)]
    for x, y in points:
        I[y + 1][x + 1] += 1
    for y in range(1, h + 1):
        row, prev = I[y], I[y - 1]
        acc = 0
        for x in range(1, w + 1):
            acc += row[x]
            row[x] = prev[x] + acc
    out = [[0] * w for _ in range(h)]
    for y in range(h):
        y0, y1 = max(0, y - R), min(h, y + R + 1)
        for x in range(w):
            x0, x1 = max(0, x - R), min(w, x + R + 1)
            out[y][x] = I[y1][x1] - I[y0][x1] - I[y1][x0] + I[y0][x0]
    return out


# --------------------------------------------------------------------------
# 9. Сборка
# --------------------------------------------------------------------------
def real_terrain(raw, w, h):
    """Настоящий террейн из файла: секция `Tile`, поле `terrain_type`.

    Возвращает (grid, offsets, error). grid[y][x] — код террейна 0..11,
    offsets[y][x] — смещение байта terrain_type этой клетки в файле.
    Секция Tile разбирается gm1map.py (см. SAVE_FORMAT.md, раздел «Секция Tile»).
    """
    try:
        import gm1map
    except Exception as exc:                        # pragma: no cover
        return None, None, "gm1map не импортируется: %s" % exc
    try:
        tpl_start, names, bodies, tpl_end = find_def_table(raw)
        tiles_start, offs = gm1map.find_tiles_start(raw, tpl_start - 4, w * h)
    except Exception as exc:                        # pragma: no cover
        return None, None, "%s: %s" % (type(exc).__name__, exc)
    grid = [[0] * w for _ in range(h)]
    offsets = [[0] * w for _ in range(h)]
    for i, off in enumerate(offs):
        grid[i // w][i % w] = raw[off]
        offsets[i // w][i % w] = off
    return grid, offsets, None


def parse_save(path, want_terrain=True, reconstruct_only=False):
    raw = gunzip_save(path)
    header = parse_header(raw)
    w = h = header.get("size") or 180
    table_start, defs_b, bodies, table_end = find_def_table(raw)
    defs = [d.decode("latin-1", "replace") for d in defs_b]
    obj_start, objs = find_objects(raw, table_end, len(defs))
    # маски и id типа берём из тела прототипа (у экземпляра своих флагов нет)
    proto = {}
    for i, body in enumerate(bodies):
        masks, type_id = def_masks(body)
        proto[i] = (type_id, masks)
    objects = []
    for (_off, x, y, z, idx) in objs:
        type_id, masks = proto.get(idx, (None, None))
        objects.append({
            "x": x, "y": y, "z": z,
            "def": defs[idx] if idx < len(defs) else None,
            "def_index": idx,
            "type_id": type_id,
            "blocking": masks[0].hex() if masks else None,
            "visitor": masks[1].hex() if masks else None,
            "trigger": masks[2].hex() if masks else None,
            "flags": None,
        })
    mask_off, mask, mask_info = find_tile_state(raw, w * h)
    towns = parse_towns(raw, w, h,
                        objects=[(o["x"], o["y"], o["z"], o["def_index"])
                                 for o in objects], defs=defs)
    for t in towns:
        t["terrain"] = None
    out = {
        "file": os.path.basename(path),
        "format": "GM1/HotA",
        "version": __version__,
        "raw_size": len(raw),
        "header": header,
        "map": {"width": w, "height": h,
                "name": header.get("map"),
                "description": header.get("description")},
        "def_table": {"offset": table_start, "count": len(defs),
                      "end": table_end, "record_len": 2 + DEF_BODY_LEN},
        "objects": {"offset": obj_start, "count": len(objects),
                    "record_len": OBJ_REC_LEN, "list": objects},
        "towns": towns,
        "tile_state": {"offset": mask_off, "count": w * h,
                       "info": mask_info},
    }
    if mask:
        out["tile_state"]["values"] = [[mask[y * w + x] for x in range(w)]
                                        for y in range(h)]
    if want_terrain:
        grid, offsets, terr_err = (None, None, None)
        if not reconstruct_only:
            grid, offsets, terr_err = real_terrain(raw, w, h)
        if grid is not None:
            out["terrain"] = {
                "source": "tiles[i].terrain_type",
                "note": "террейн прочитан из файла: первый байт записи Tile "
                        "(см. SAVE_FORMAT.md, раздел «Секция Tile»)",
                "legend": {str(k): v for k, v in TERRAIN_NAMES.items()},
                "codes": grid,
                "field_offsets": offsets,
            }
        else:
            grid, src, tstats = build_terrain(
                [(o["x"], o["y"], o["z"], o["def_index"]) for o in objects],
                defs, w, h)
            out["terrain"] = {
                "source": "reconstructed_from_decor",
                "note": "настоящий террейн не прочитан (%s); сетка восстановлена "
                        "из декора карты и результатом не считается" % (terr_err,),
                "legend": {str(k): v for k, v in TERRAIN_NAMES.items()},
                "codes": grid,
                "sources": src,
                "stats": tstats,
            }
        # террейн городов
        for t in out["towns"]:
            if 0 <= t["x"] < w and 0 <= t["y"] < h:
                t["terrain"] = TERRAIN_NAMES.get(grid[t["y"]][t["x"]],
                                                 str(grid[t["y"]][t["x"]]))
    return out, raw


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------
def main(argv=None):
    select_language(argv)
    ap = argparse.ArgumentParser(description=ui("Парсер сейвов HoMM3/HotA (.GM1)",
                                                "HoMM3/HotA save parser (.GM1)"))
    add_language(ap)
    ap.add_argument("save", help=ui("файл .GM1", ".GM1 file"))
    ap.add_argument("--json", metavar="FILE", help=ui("сохранить полный разбор в JSON",
                                                      "write full parse results to JSON"))
    ap.add_argument("--terrain", action="store_true", help=ui("напечатать сетку террейна",
                                                              "print the terrain grid"))
    ap.add_argument("--terrain-names", action="store_true",
                    help=ui("печатать имена террейнов вместо кодов",
                            "show terrain names instead of codes"))
    ap.add_argument("--objects", action="store_true", help=ui("напечатать объекты", "print objects"))
    ap.add_argument("--masks", action="store_true", help=ui("напечатать маску клеток",
                                                            "print the tile mask"))
    ap.add_argument("--heroes", action="store_true", help=ui("напечатать героев", "print heroes"))
    ap.add_argument("--summary", action="store_true", help=ui("краткая сводка", "short summary"))
    ap.add_argument("--no-terrain", action="store_true",
                    help=ui("не строить сетку террейна (быстрее)", "skip the terrain grid (faster)"))
    ap.add_argument("--terrain-reconstructed", action="store_true",
                    help=ui("только для сравнения: сетка, восстановленная из декора "
                         "(не результат, см. SAVE_FORMAT.md)",
                            "for comparison only: reconstruct terrain from decorations (see SAVE_FORMAT.md)"))
    args = ap.parse_args(argv)

    data, raw = parse_save(args.save, want_terrain=not args.no_terrain,
                           reconstruct_only=args.terrain_reconstructed)

    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        print(ui("записано: %s (%d байт)", "wrote: %s (%d bytes)") % (args.json, os.path.getsize(args.json)),
              file=sys.stderr)

    if args.summary or not (args.terrain or args.terrain_names or args.objects
                            or args.masks or args.heroes or args.json):
        h = data["header"]
        print(ui("файл:      %s", "file:      %s") % data["file"])
        print(ui("распакован:%d байт", "unpacked:  %d bytes") % data["raw_size"])
        print(ui("версия:    major %s minor %s", "version:   major %s minor %s") % (h["version_major"], h["version_minor"]))
        print(ui("карта:     %s (%dx%d)", "map:       %s (%dx%d)") % (h.get("map"), data["map"]["width"],
                                         data["map"]["height"]))
        print(ui("прототипы: %d записей @ %#x", "templates: %d entries @ %#x") % (data["def_table"]["count"],
                                               data["def_table"]["offset"]))
        print(ui("объекты:   %d @ %#x", "objects:   %d @ %#x") % (data["objects"]["count"],
                                       data["objects"]["offset"]))
        print(ui("города:    %d", "towns:     %d") % len(data["towns"]))
        print(ui("маска:     %d клеток @ %#x", "mask:      %d tiles @ %#x") % (data["tile_state"]["count"],
                                              data["tile_state"]["offset"] or 0))
        if "terrain" in data:
            tr = data["terrain"]
            if "stats" in tr:
                print(ui("террейн:   %s (direct %d, region %d, default %d)",
                         "terrain:   %s (direct %d, region %d, default %d)")
                      % (tr["source"], tr["stats"]["direct"], tr["stats"]["region"],
                         tr["stats"]["default"]))
            else:
                print(ui("террейн:   %s (%d клеток, значения %s)",
                         "terrain:   %s (%d tiles, values %s)")
                      % (tr["source"],
                         data["map"]["width"] * data["map"]["height"],
                         sorted({v for row in tr["codes"] for v in row})))

    if args.terrain or args.terrain_names:
        if args.terrain_names:
            for row in data["terrain"]["codes"]:
                print(" ".join(terrain_label(TERRAIN_NAMES[v]) for v in row))
        else:
            for row in data["terrain"]["codes"]:
                print(" ".join("%d" % v for v in row))

    if args.objects:
        print("  x   y z def_index type_id blocking      def")
        for o in data["objects"]["list"]:
            print("%3d %3d %d %9d %7s %-12s %s"
                  % (o["x"], o["y"], o["z"], o["def_index"],
                     o.get("type_id"), o.get("blocking") or "-", o["def"] or "?"))

    if args.masks:
        grid = data["tile_state"].get("values")
        if grid:
            for row in grid:
                print(" ".join("%02d" % v for v in row))

    if args.heroes:
        heroes, err = parse_heroes(args.save)
        if err:
            print(ui("h3sed недоступен: %s", "h3sed unavailable: %s") % err, file=sys.stderr)
        for hp in heroes:
            # h3sed leaves coordinates unset for heroes outside the map.
            x, y, z = (hp[k] if hp[k] is not None else "-" for k in ("x", "y", "z"))
            print("%2s %3s %s  lvl %s  %s" % (x, y, z, hp["level"], translate(hp["name"])))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:            # `... | head` — не ругаться трейсбеком
        try:
            sys.stdout.close()
        finally:
            os._exit(0)
