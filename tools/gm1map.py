#!/usr/bin/env python3
"""gm1map — полная байтовая карта сейва HoMM3/HotA (.GM1/.GM2) + настоящий террейн.

Формат установлен по публичной спецификации H3SVG (h3mtxt, ветка `h3svg`,
doc/h3svg_specification.MD — версия игры 42.2) и **перепроверен на 66 сейвах**
партии: раскладка HotA 44.9 отличается от SoD, отличия помечены в
`docs/SAVE_FORMAT.md` и проверяются кодом (см. `tools/test_gm1map.py`).

Главное, чего не хватало раньше: террейн **есть в файле** — это поле
`terrain_type` записи `Tile` (первый байт каждой из 32 400 записей).
Записи переменной длины, поэтому поиск «непрерывного массива на 32 400 байт»
не мог ничего найти. Террейн читается из файла, а не реконструируется.

Использование:

    python3 tools/gm1map.py SAVE.GM1 --sections     # карта секций (100 % файла)
    python3 tools/gm1map.py SAVE.GM1 --summary      # краткая сводка
    python3 tools/gm1map.py SAVE.GM1 --terrain      # 180 строк по 180 чисел 0..10
    python3 tools/gm1map.py SAVE.GM1 --terrain-names
    python3 tools/gm1map.py SAVE.GM1 --terrain-json out.json
    python3 tools/gm1map.py A.GM1 --diff B.GM1      # различия по полям
    python3 tools/gm1map.py SAVE.GM1 --json out.json

Читаются и одиночные сейвы (`.GM1`), и многопользовательские (`.GM2`, hotseat):
раскладка одна и та же, отличается только ширина битмаски видимости в
`fog_of_war` (5 бит в одиночной партии, до 8 — в многопользовательской).
"""
import argparse
import json
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gm1parse import (gunzip_save, find_def_table, TILE_STATE_TRANS,
                      parse_header as parse_header_basic)  # noqa: E402
import gm1props                                                 # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from h3parser.i18n import add_language, select_language, tr  # noqa: E402
from h3parser._diagnostics import section_label, terrain_label, ui  # noqa: E402

__version__ = "2.0"

HEADER_SIZE = 0x40      # HotA 44.9: 8 magic + 4 fmt + 4 sub + 16 + 32 reserved

TERRAIN_NAMES = {
    0: "dirt", 1: "sand", 2: "grass", 3: "snow", 4: "swamp", 5: "rough",
    6: "subterranean", 7: "lava", 8: "water", 9: "rock", 10: "highlands",
    11: "wasteland",     # новое в HotA (1.7): пустошь
}

TILE_FIXED = 22          # Tile без списка objects_to_render
TILE_RENDER_ENTRY = 4    # { object_idx:u16, tile_coordinates:u8, z_buffer:u8 }
MAX_RENDER = 64

# Tile+6 и Tile+7 — два байта флагов. В docs/SAVE_FORMAT.md они описаны как
# «flags u8[2]», но смысл битов удалось установить (см. §5): +6 — зеркала и
# анимация, +7 — доступ. Бит 0 второго байта и есть «в эту клетку нельзя
# войти»: на 6 сейвах он не стоит ни на одной клетке дороги, ни под одним
# героем и ни на одной клетке-входе объекта (бит 4 того же байта).
TILE_MIRROR_OFF = 6
TILE_ACCESS_OFF = 7
TILE_ACCESS_BLOCKED = 0x01      # непроходимая клетка
TILE_ACCESS_WATER_EDGE = 0x02   # клетка у воды (борт корабля)
TILE_ACCESS_ENTRANCE = 0x10     # клетка-вход объекта: сюда встаёт герой
TILE_MIRROR_CAN_DIG = 0x40      # здесь можно копать Грааль
TILE_MIRROR_ANIMATED = 0x80     # анимированный террейн

# --- клетка отряда монстров в списке objects -------------------------------
# Запись списка объектов — `[x u8][y u8][z u8][def u16]`. У артефактов,
# ресурсов и декора x,y — ровно та клетка, на которой объект лежит (у артефакта
# на его x,y стоит бит «клетка-вход», 331 из 332 в 111.GM1). У отрядов
# монстров x записан на клетку ПРАВЕЕ: игровая клетка отряда — (x-1, y).
#
# Без сдвига монстры встают на непроходимые клетки (69 из 470 в 111.GM1),
# делят клетку с артефактом (33) и расходятся с флагом тумана «рядом монстр»
# на 1.5–4 тыс. клеток. Со сдвигом — ни одного такого случая во всех 271 сейвах
# (107 465 монстров, HotA 1.6–1.8.1), а запись Tile (`object_idx` в +12)
# указывает ровно на (x-1, y) во всех 80 579 случаях, где отряд ещё на карте.
# Подробности — docs/SAVE_FORMAT.md §6.1 «Клетка отряда монстра».
MONSTER_OBJECT_TYPES = (54, 71, 72, 73, 74, 75, 162, 163, 164)
MONSTER_TILE_DX = -1

# Объекты, чьё состояние лежит в клетке-входе (`Tile+14`, см. `object_states`):
# 16 — сокровищницы HotA/SoD, 25 — утопия драконов (у обоих запись в
# `tail.creature_banks`), 104 — университет (`tail.universities`), 102 — древо
# знаний (в битах стейта — чем платить за уровень).
HERO_OBJECT_TYPE = 34
BANK_OBJECT_TYPES = (16, 25)
UNIVERSITY_OBJECT_TYPE = 104
TREE_OBJECT_TYPE = 102


def object_tile(type_id, x, y):
    """Клетка, на которой игра держит объект из списка `objects`.

    Для всех объектов, кроме отрядов монстров, это их собственные x,y из
    файла. У монстров (`MONSTER_OBJECT_TYPES`) x в файле на единицу больше,
    поэтому клетка — (x-1, y); см. комментарий к `MONSTER_OBJECT_TYPES`.
    """
    return (x + MONSTER_TILE_DX if type_id in MONSTER_OBJECT_TYPES else x, y)


TOWN_FIXED = 567         # запись города HotA без имени (382 по спеке 42.2 + 185)
TOWN_NAME_OFF = 70       # u16 длина имени от начала записи
TOWN_NAME_AT = 72        # сами байты имени
TOWN_TAIL = TOWN_FIXED - TOWN_NAME_AT   # 495 байт после имени
TOWN_NAME_MAX = 32      # у HotA имя города до 32 байт (в 1.8.1 есть 17-буквенные)
# Маска построенных зданий: H3Bitfield<48> — 6 байт, бит на здание (0..43,
# см. SAVE_FORMAT.md §9b). Смещение — от начала хвоста (после имени).
TOWN_BUILT_AT = 97
TOWN_BUILT_BYTES = 6
TOWN_BUILDINGS_MAX = 44  # 0..43: гильдии 0-4, ратуши, форты, жилища и их апгрейды
# Сколько существ ждёт найма в каждом жилище города: 7 × u16 в начале хвоста
# (см. SAVE_FORMAT.md §9в). На первом дне партии там лежит ровно недельный
# прирост, дальше накапливается и уменьшается наймом.
TOWN_AVAIL_AT = 0
TOWN_AVAIL_SLOTS = 7
TOWN_SPELLS_AT = 113     # 5 уровней по 6 i32 после двух масок построек
TOWER_LIBRARY_BIT = 22

PLAYER_SIZE_SOD = 145    # Player по спеке 42.2
PLAYER_SIZE_HOTA = 149   # Player HotA 44.9 (4 лишних байта; проверено: h3sed 149)
PLAYER_COUNT = 8

HERO_SLOTS_HOTA = 198    # слотов героев в HotA 1.7 (в SoD было 156)
HERO_SLOTS_SOD = 156

TAIL_FIXED = 130         # хвост после hero_can_be_hired_by до fog_of_war
# Байт владельца — битовая маска: младшие 3 бита — игрок (0..7), 0x40 — флаг
# «герой не на карте» (встречается 0x40 и 0x41), 0xFF — слот выключен.
HERO_OWNER_ALLOWED = frozenset(list(range(8)) + [0x40 | p for p in range(8)] + [0xFF])

FOG_ENTRY = 2            # TileVisibility: visibility u8 + has_adjacent_monster u8
# Второй байт клетки — флаг «рядом монстр», он всегда 0/1. По нему и
# проверяется найденный туман: сама битмаска видимости бывает любой
# (0…0xFF при 8 игроках), а флаг — нет.
FOG_NEIGHBOUR_MAX = 1
# Дата хода (day/week/month u16) в game_tail — якорь второго прохода
# поиска тумана: см. find_fog_and_tail() и docs/SAVE_FORMAT.md §20.
DATE_OFF_IN_TAIL = 11
TURN_DATE_RX = re.compile(rb"[\x01-\x07]\x00[\x01-\x04]\x00[\x01-\x0c]\x00")
# Шаблон выше может совпасть на 2 байта раньше даты: перед `is_cheater`
# (он ноль) лежит последний байт `u8[3]` = 2, и тройка `02 00 day week month`
# тоже подходит под «мелкие числа». Поэтому считаем якорь с обоих смещений.
DATE_ANCHORS = (DATE_OFF_IN_TAIL - 2, DATE_OFF_IN_TAIL)


def u16(raw, off):
    return struct.unpack_from("<H", raw, off)[0]


def u32(raw, off):
    return struct.unpack_from("<I", raw, off)[0]


class Gm1Error(Exception):
    pass


# ---------------------------------------------------------------------------
# 1. Секция Tile: 32 400 записей переменной длины
# ---------------------------------------------------------------------------
def tile_size(raw, off):
    """Размер записи Tile в off (или None, если там не Tile)."""
    if raw[off] > max(TERRAIN_NAMES):
        return None
    n = u32(raw, off + 18)
    if n > MAX_RENDER:
        return None
    return TILE_FIXED + TILE_RENDER_ENTRY * n


def walk_tiles(raw, start, count, end):
    """Проход по записям Tile от start. Возвращает список offset'ов или None."""
    offs = []
    p = start
    for _ in range(count):
        size = tile_size(raw, p)
        if size is None:
            return None
        offs.append(p)
        p += size
        if p > end:
            return None
    return offs if p == end else None


def _looks_like_tail_start(raw, p, n):
    """Дешёвый префильтр: у хвоста HotA впереди порталы.

    Это u32 monolith_channels, u32 faction_count и 40 × u16 count.
    Счётчики маленькие, поэтому проверяем их до дорогого parse_tail.
    """
    if p + 8 + 80 > n:
        return False
    total = 0
    q = p + 8
    for _ in range(40):
        if q + 2 > n:
            return False
        cnt = u16(raw, q)
        q += 2 + 4 * cnt
        if cnt > 512 or q > n:
            return False
        total += cnt
    return total <= 4096


def _parse_tail_at(raw, p, sub_version, n):
    """Хвост HotA, который разбирается ровно до конца файла (иначе None)."""
    if p + 8 + 80 > n:
        return None
    # два u32 (monolith_channels, faction_count) — дешёвый отсев
    if u32(raw, p) > 256 or u32(raw, p + 4) > 256:
        return None
    if not _looks_like_tail_start(raw, p, n):
        return None
    cur = gm1props.Cursor(raw, p, n)
    try:
        tail, _ = gm1props.parse_tail(
            cur, n, gm1props.SAVE_VERSION_HOTA, sub_version)
    except gm1props.PropsError:
        return None
    return tail if cur.pos == n else None


def find_fog_and_tail(raw, ncells, sub_version, n):
    """Находит начало тумана и разобранный хвост HotA.

    Туман — 2 байта на клетку: битмаска видимости игроков + флаг «рядом
    монстр». Ширину битмаски задаёт число игроков партии: в одиночной игре
    это 5 бит (значения ≤ 31), в многопользовательской (.GM2) — до 8 бит, и
    там встречается 60 и больше. Поэтому «регион мелких байтов» сам по себе
    границу тумана не задаёт (см. `docs/SAVE_FORMAT.md` §20).

    Отсюда два прохода:

    1. быстрый — регион, где ВСЕ байты ≤ 31; в нём перебираем позиции
       начала хвоста и берём первую, после которой `parse_tail` доходит
       ровно до конца файла (так разбирались все сейвы до .GM2);
    2. общий — если такого региона нет, опорой служит сам хвост: ищем
       позиции с настоящей датой в `game_tail` (day 1..7 / week 1..4 /
       month 1..12), проверяем, что второй байт тумана — 0/1, и снова
       требуем, чтобы `parse_tail` дошёл ровно до конца файла.

    Так граница тумана не зависит ни от ширины битмаски, ни от карты.
    """
    span = FOG_ENTRY * ncells

    # --- проход 1: регион «все байты ≤ 31»
    flags = raw.translate(TILE_STATE_TRANS)
    tried = 0
    for m in re.finditer(rb"\x01{%d,}" % span, flags):
        s, e = m.span()
        for p in range(s + span, e + 1):
            tried += 1
            tail = _parse_tail_at(raw, p, sub_version, n)
            if tail is not None:
                return p - span, tail

    # --- проход 2: опора — дата в game_tail (TAIL_FIXED байт перед туманом)
    seen = set()
    for m in TURN_DATE_RX.finditer(raw):
        for anchor in DATE_ANCHORS:
            p = m.start() - anchor + TAIL_FIXED + span
            if p in seen or p + 8 + 80 > n or p - span < 0:
                continue
            seen.add(p)
            # второй байт клетки тумана — «рядом монстр», только 0/1
            if max(raw[p - span + 1:p:2]) > FOG_NEIGHBOUR_MAX:
                continue
            tried += 1
            tail = _parse_tail_at(raw, p, sub_version, n)
            if tail is not None:
                return p - span, tail

    raise Gm1Error("туман + хвост не найдены (проверено %d кандидатов)" % tried)


def find_tiles_start(raw, count_off, ncells):
    """Ищет начало секции Tile: ровно ncells записей, кончающихся в count_off.

    ncells — число или список кандидатов (одноуровневая карта / двухуровневая).
    Возвращает (start, offsets, ncells); при списке побеждает тот кандидат,
    при котором проход упирается ровно в счётчик шаблонов.
    """
    cands = ncells if isinstance(ncells, (list, tuple)) else [ncells]
    for n in cands:
        for lo, hi in ((0x800, 0x1000), (0x400, 0x2000), (0x100, 0x4000)):
            for start in range(lo, hi):
                if raw[start] > max(TERRAIN_NAMES):
                    continue
                offs = walk_tiles(raw, start, n, count_off)
                if offs:
                    return start, offs, n
    raise Gm1Error("начало секции Tile не найдено (кандидатов клеток: %s)"
                   % ", ".join(str(n) for n in cands))


def tiles_terrain(raw, offs):
    """Значения terrain_type по клеткам (по одной на запись Tile)."""
    return [raw[o] for o in offs]


def tiles_blocked(res):
    """Непроходимые клетки уровня: 1 байт на клетку (1 — войти нельзя).

    Источник — флаг доступа в самой записи Tile (`+7`, бит 0x01). Это не
    догадка по объектам, а то, что игра положила в сейв: маска уже учитывает
    и декор (деревья, горы), и скалы, и воду. Проверка — `test_gm1map.py`, п.22:
    ни одна клетка дороги, ни один герой и ни одна клетка-вход не попадают
    в непроходимые.

    Клетки лежат подряд, как и записи Tile: сначала уровень 0 (w²), потом 1.
    """
    raw = res["raw"]
    return bytes(1 if raw[o + TILE_ACCESS_OFF] & TILE_ACCESS_BLOCKED else 0
                 for o in res["tiles"]["offsets"])


def tiles_entrances(res):
    """Клетки-входы объектов (флаг 0x10): сюда встаёт герой, чтобы посетить."""
    raw = res["raw"]
    return bytes(1 if raw[o + TILE_ACCESS_OFF] & TILE_ACCESS_ENTRANCE else 0
                 for o in res["tiles"]["offsets"])


# ---------------------------------------------------------------------------
# 2. Города: обратный проход от конца секции (у записи переменная длина имени)
# ---------------------------------------------------------------------------
def town_forward(raw, start, map_size):
    """Разбирает запись города в start. Возвращает dict или None.

    Раскладка HotA (проверено на 66 сейвах, см. SAVE_FORMAT.md):
      +0 id u8, +1 owner u8, +2 built_this_turn u8, +3 u8, +4 type u8,
      +5 x u8, +6 y u8, +7 z u8, +8 boat_x, +9 boat_y, +10.garrison 56 байт,
      +66 garrisoned_hero, +67 visiting_hero, +68 mage_guild, +69 u8,
      +70 u16 длина имени, +72 имя (cp1251), далее 495 байт хвоста
    """
    if start + TOWN_FIXED > len(raw):
        return None
    owner, typ = raw[start + 1], raw[start + 4]
    x, y, z = raw[start + 5], raw[start + 6], raw[start + 7]
    if owner not in (0, 1, 2, 3, 4, 5, 6, 7, 0xFF):
        return None
    if typ > 11 or x >= map_size or y >= map_size or z > 1:
        return None
    nlen = u16(raw, start + TOWN_NAME_OFF)
    if not 1 <= nlen <= TOWN_NAME_MAX:
        return None
    name = raw[start + TOWN_NAME_AT:start + TOWN_NAME_AT + nlen]
    if not name or any(b < 0x20 for b in name):
        return None
    built_at = start + TOWN_NAME_AT + nlen + TOWN_BUILT_AT
    built = int.from_bytes(raw[built_at:built_at + TOWN_BUILT_BYTES], "little")
    buildings = [i for i in range(TOWN_BUILDINGS_MAX) if built >> i & 1]
    # Гарнизон города: Troops (7 × i32 тип, 7 × i32 количество) сразу после
    # координат, +10 от начала записи. Сверено с h3sed по именам и числам
    # на 25 городах 323.GM1 (SAVE_FORMAT.md §9).
    gtypes = struct.unpack_from("<7i", raw, start + 10)
    gcounts = struct.unpack_from("<7i", raw, start + 38)
    garrison = [{"creature": cid, "count": cnt}
                for cid, cnt in zip(gtypes, gcounts) if cid != -1 and cnt]
    avail_at = start + TOWN_NAME_AT + nlen + TOWN_AVAIL_AT
    available = list(struct.unpack_from("<%dH" % TOWN_AVAIL_SLOTS, raw,
                                        avail_at))
    guild_level = min(raw[start + 68], 5)
    library = typ == 2 and TOWER_LIBRARY_BIT in buildings
    guild_spells = []
    for tier in range(guild_level):
        slots = 5 - tier + int(library)
        spell_ids = struct.unpack_from("<%di" % slots, raw,
                                       avail_at + TOWN_SPELLS_AT + tier * 24)
        guild_spells.append([sid for sid in spell_ids if 0 <= sid <= 69])
    return {"offset": start, "size": TOWN_FIXED + nlen, "nlen": nlen,
            "id": raw[start], "owner": owner, "type": typ,
            "x": x, "y": y, "z": z, "built": built,
            "buildings": buildings,
            "buildings_count": len(buildings),
            "available": available,
            "garrison": garrison,
            "garrisoned_hero": raw[start + 66],
            "visiting_hero": raw[start + 67],
            "built_this_turn": bool(raw[start + 2]),
            "guild_spells": guild_spells,
            "name": name.decode("cp1251", "replace")}


def find_towns(raw, lo, heroes_end, slots, map_size, min_size=1100, max_size=1300):
    """Ищет секцию городов между lo и началом героев.

    Счётчик городов (u8) — перед первой записью. Секция валидна, если
    num_towns записей разбираются подряд, а остаток до блока владельцев
    героев делится на число слотов героев и даёт правдоподобный размер записи.
    Возвращает (num_towns_pos, towns, heroes_start, hero_size) или None.
    """
    for p in range(lo, heroes_end):
        nt = raw[p]
        # Нижняя граница не 20: на маленьких картах (108×108) городов
        # бывает 14–21, прежний диапазон 20…64 их отбрасывал целиком.
        if not 1 <= nt <= 64:
            continue
        pos = p + 1
        towns = []
        ok = True
        for _ in range(nt):
            t = town_forward(raw, pos, map_size)
            if not t:
                ok = False
                break
            towns.append(t)
            pos += t["size"]
        if not ok or pos >= heroes_end:
            continue
        rem = heroes_end - pos
        if rem % slots:
            continue
        size = rem // slots
        if not min_size <= size <= max_size:
            continue
        return p, towns, pos, size
    return None


# ---------------------------------------------------------------------------
# 3. Полный разбор сейва
# ---------------------------------------------------------------------------
def parse_save(path):
    raw = gunzip_save(path)
    n = len(raw)
    if n < 0x4000:
        raise Gm1Error("файл слишком короткий после распаковки: %d" % n)
    hdr = parse_header_basic(raw)
    size = int(hdr.get("size") or 180)

    # полные разборы шапки, настроек карты, свойств объектов и хвоста
    hsize = gm1props.header_size(raw)     # 48 SoD / 52 HotA 1.6.x / 64 HotA 1.7+
    head_cur = gm1props.Cursor(raw, 0, hsize)
    header_doc = gm1props.parse_header(head_cur)
    sub_version = header_doc.get("sub_version", 9)

    secs = []

    def add(start, end, name, purpose, conf, note="", residual=0):
        secs.append({"offset": start, "size": end - start, "name": name,
                     "purpose": purpose, "confidence": conf, "note": note,
                     "residual": residual})

    # --- шаблоны объектов: `[u32 count][ [u16 len][имя .def][тело 33] ]*count`
    tpl_start, tpl_names, tpl_bodies, tpl_end = find_def_table(raw)
    # Тело шаблона: +26 u16 тип объекта, +28 u32 подтип (id артефакта,
    # существа в отряде и т.п.; раскладка сверена с h3save-parser, см.
    # SAVE_FORMAT.md §4). Нужны карте: по типу отличаем артефакт от монстра.
    tpl_types = [struct.unpack_from("<H", b, 26)[0] for b in tpl_bodies]
    tpl_subtypes = [struct.unpack_from("<I", b, 28)[0] for b in tpl_bodies]
    tpl_count_off = tpl_start - 4
    if u32(raw, tpl_count_off) != len(tpl_names):
        raise Gm1Error("счётчик шаблонов не совпал с числом записей")

    # --- секция Tile (террейн!) кончается там, где лежит счётчик шаблонов.
    # Карта бывает одноуровневой и двухуровневой (HotA `two_levels`), поэтому
    # число клеток не `size*size`, а `levels*size*size`. Сколько именно —
    # видно по данным: только при верном числе записей проход упирается
    # ровно в u32-счётчик шаблонов.
    # `two_levels` лежит сразу за `map_size` — это поле самой шапки (одно и то же
    # место в 1.7.3 и 1.8.1), его и берём первым кандидатом; полный перебор —
    # только если такое число клеток не сошлось.
    cand_cells = []
    peek_two = raw[hsize + 0x1E] if hsize + 0x1F < n else 0
    if peek_two in (0, 1):
        cand_cells.append(size * size * (2 if peek_two else 1))
    for c_ in (size * size, 2 * size * size):
        if c_ not in cand_cells:
            cand_cells.append(c_)
    tiles_start, tile_offs, ncells = find_tiles_start(raw, tpl_count_off, cand_cells)
    levels = ncells // (size * size)

    # --- map_settings: разбираем сразу после tiles (граница — tiles_start),
    # потому что из него берём настоящие two_levels и число слотов героев.
    ms_cur = gm1props.Cursor(raw, hsize, tiles_start)
    map_settings_doc, _ = gm1props.parse_map_settings(ms_cur, sub_version)
    if ms_cur.pos != tiles_start:
        raise Gm1Error("map_settings кончился в %#x, tiles начинаются в %#x"
                       % (ms_cur.pos, tiles_start))
    if bool(map_settings_doc["two_levels"]) != (levels == 2):
        raise Gm1Error("tiles дали %d уровень(ей), а map_settings.two_levels=%s"
                       % (levels, map_settings_doc["two_levels"]))
    if map_settings_doc["map_size"] != size:
        raise Gm1Error("размер карты в заголовке %d, в map_settings %d"
                       % (size, map_settings_doc["map_size"]))

    # --- экземпляры объектов: `[u32 count][ [x:u8][y:u8][z:u8][def:u16] ]`
    if tpl_end + 4 > n:
        raise Gm1Error("нет счётчика объектов после таблицы шаблонов")
    obj_count = u32(raw, tpl_end)
    if not 1000 <= obj_count <= 100000:
        raise Gm1Error("неверный счётчик объектов: %d" % obj_count)
    obj_start = tpl_end + 4
    obj_end = obj_start + 5 * obj_count
    if obj_end > n:
        raise Gm1Error("список объектов выходит за файл")
    objects = []
    for i in range(obj_count):
        p = obj_start + 5 * i
        idx = u16(raw, p + 3)
        if idx >= len(tpl_names):
            raise Gm1Error("def_index %d вне таблицы шаблонов" % idx)
        objects.append({"x": raw[p], "y": raw[p + 1], "z": raw[p + 2], "def": idx})

    # --- маска клеток (fog of war): ncells записей по 2 байта.
    # Границу тумана не угадываем: конец тумана — это начало хвоста HotA
    # (порталы/университеты/банки/журнал/трейлер), а хвост проверяется
    # тем, что разбирается ровно до конца файла.
    fog_start, tail_doc = find_fog_and_tail(raw, ncells, sub_version, n)
    fog_end = fog_start + FOG_ENTRY * ncells
    fog_state = raw[fog_start:fog_end:2]
    fog_info = {
        "offset": fog_start, "end": fog_end,
        "state": "visibility (битмаска игроков)",
        "neighbours": "has_adjacent_monster",
        "distinct": sorted(set(fog_state))[:16],
    }

    # --- хвост после героев: граф/дата/ресурсы (TAIL_FIXED байт перед маской)
    tail_base = fog_start - TAIL_FIXED
    if tail_base < 0:
        raise Gm1Error("не найден хвост перед маской клеток")
    day = u16(raw, tail_base + 11)
    week = u16(raw, tail_base + 13)
    month = u16(raw, tail_base + 15)
    turn = (month - 1) * 28 + (week - 1) * 7 + day if month else 0

    # --- герои: слоты фиксированного размера, за ними owner[slots], hire[slots].
    # Число слотов HotA пишет сама (`map.hota.hero_count`): 198 в 1.7.3,
    # 215 в 1.8.1. Константа — только резерв, и она проверяется по таблице
    # владельцев ниже.
    slots = (map_settings_doc.get("hota") or {}).get("hero_count") or \
        (HERO_SLOTS_HOTA if (hdr.get("version_major") or 0) >= 44 else HERO_SLOTS_SOD)
    owners_off = tail_base - 2 * slots
    if not all(raw[o] in HERO_OWNER_ALLOWED for o in range(owners_off, owners_off + slots)):
        found = None
        for cand in range(150, 261):
            off = tail_base - 2 * cand
            if off < 0:
                break
            if all(raw[o] in HERO_OWNER_ALLOWED for o in range(off, off + cand)):
                found = cand
        if found is None:
            raise Gm1Error("не найден блок hero_owner")
        slots = found
        owners_off = tail_base - 2 * slots

    heroes_end = owners_off

    # --- города: ищем секцию вперёд (у записи переменная длина имени)
    found = find_towns(raw, obj_end, heroes_end, slots, size)
    if not found:
        raise Gm1Error("записи городов не найдены")
    num_towns_pos, towns, heroes_start, hero_size = found
    num_towns = raw[num_towns_pos]

    # --- игроки: PLAYER_COUNT записей фиксированного размера
    player_size = PLAYER_SIZE_HOTA if (hdr.get("version_major") or 0) >= 44 else PLAYER_SIZE_SOD
    players_start = num_towns_pos - PLAYER_COUNT * player_size
    if players_start < obj_end:
        raise Gm1Error("секция игроков не сходится с секцией свойств объектов")

    # --- игроки: раскладка из §8 SAVE_FORMAT.md (проверено на 145 сейвах)
    player_docs = []
    for i in range(PLAYER_COUNT):
        p = players_start + i * player_size
        ids = [raw[p + 26 + k] for k in range(72)]
        player_docs.append({
            "index": i,
            "color": raw[p],
            "num_heroes": raw[p + 1],
            "active_hero": raw[p + 2],
            "heroes": [raw[p + 3 + k] for k in range(8)],
            "tavern": [raw[p + 11 + k] for k in range(2)],
            "personality": u32(raw, p + 14),
            "days_left": struct.unpack_from("<b", raw, p + 23)[0],
            "num_towns": raw[p + 24],
            "current_town": struct.unpack_from("<b", raw, p + 25)[0],
            "towns": [t for t in ids if t != 0xFF],
            "resources": list(struct.unpack_from("<7i", raw, p + 98)),
        })

    # --- полные разборы двух других «пятен»
    op_cur = gm1props.Cursor(raw, obj_end, players_start)
    props_doc, _ = gm1props.parse_object_properties(
        op_cur, gm1props.SAVE_VERSION_HOTA, sub_version)
    if op_cur.pos != players_start:
        raise Gm1Error("object_properties кончился в %#x, players — в %#x"
                       % (op_cur.pos, players_start))

    hero_cur = gm1props.Cursor(raw, heroes_start, heroes_end)
    hero_docs, _ = gm1props.parse_heroes(hero_cur, slots, hero_size)
    if hero_cur.pos != heroes_end:
        raise Gm1Error("герои кончились в %#x, владельцы — в %#x"
                       % (hero_cur.pos, heroes_end))

    if fog_start + FOG_ENTRY * ncells + tail_doc["size"] != n:
        raise Gm1Error("хвост (%d байт) плюс туман не дают конец файла %#x"
                       % (tail_doc["size"], n))

    # --- сборка секций
    # hota_block — сырые байты: в HotA 1.7+ это версия игры (major, minor, patch)
    # и 4-е поле, в 1.6.x (sub_version 8) — только одно 4-байтное поле.
    hota_ver = header_doc.get("hota_block") or []
    hota_u32 = struct.unpack_from("<%dI" % (len(hota_ver) // 4), bytes(hota_ver), 0) \
        if len(hota_ver) >= 4 else ()
    add(0, hsize, "header",
        "сигнатура H3SVG/H3SVC, format_version 0x2C + sub_version %d, "
        "HotA-блок (%s: %s), 32 байта reserved"
        % (sub_version, "%d байта" % len(hota_ver),
           ", ".join(str(v) for v in hota_u32) or "нет"), "high")
    if map_settings_doc.get("black_market_count") is not None:
        tail_note = ("1.8.1: 20 байт битмаски запрета артефактов, 354 байта "
                     "резерва, %d чёрных рынков (count + count × 32)"
                     % map_settings_doc["black_market_count"])
        tail_resid = (len(map_settings_doc["banned_artifacts"])
                      + len(map_settings_doc["reserved_zeros"]))
    elif map_settings_doc.get("tail_1704") is not None:
        tail_note = ("1.7.3: 904 байта хвоста (?), ArtifactMerchants[3] × 28, "
                     "u32 count")
        tail_resid = len(map_settings_doc["tail_1704"])
    else:
        tail_note = ("%d байт, модель не опознана (байты сохранены в map_tail)"
                     % map_settings_doc["tail_size"])
        tail_resid = map_settings_doc["tail_size"]
    add(hsize, tiles_start, "map_settings",
        "настройки карты: версия карты 0x20 + HotA-поля, размер/два уровня, "
        "String16 имя и описание, PlayerSpecs[8], победа/поражение, команды, "
        "доступные герои, ScenarioStartingInfo (.h3m-файл + каталог), "
        "campaign/путь сохранения/seed, блок флагов карты, текущая сплетня, "
        "хвост (%s)" % tail_note,
        "high",
        "границы подтверждены: конец блока = начало tiles; блок флагов "
        "%d байт (из них %d не идентифицированы), сплетня ищется по тексту и "
        "проверяется тем, что перед ней лежит только блок флагов (0/1 + маркеры)"
        % (map_settings_doc["flags_block_size"],
           map_settings_doc["flags_head_size"]),
        residual=map_settings_doc["flags_head_size"] + tail_resid)
    add(tiles_start, tpl_count_off, "tiles",
        "Tile[%d]: terrain_type u8, terrain_sprite u8, river_type u8, river_sprite u8, "
        "road_type u8, road_sprite u8, flags u8[2], object_class u16, object_subclass u16, "
        "object_idx u16, object_properties u8[4], num_objects_to_render u32, "
        "objects_to_render[n] (4 байта на объект)" % ncells,
        "high", "здесь же лежит ТЕРРЕЙН (terrain_type)")
    add(tpl_count_off, tpl_end, "object_templates",
        "u32 count + ObjectTemplate[count]: [u16 len][имя .def][тело 33]",
        "high")
    add(tpl_end, obj_end, "objects",
        "u32 count + Object[count]: [x u8][y u8][z u8][template_idx u16]",
        "high")
    _op = props_doc
    add(obj_end, players_start, "object_properties",
        "13 таблиц: events/Pandora (%d), treasures %d, monsters %d, seers_huts %d "
        "(миссии HotA: u32 inner_count + полиморфное тело + 56/61 байт хвоста), "
        "quest_guards %d, global_events %d, town_events %d, signs %d, mines %d "
        "(счётчик u32), dwellings %d (75 байт), garrisons %d, boats %d, obelisks %d"
        % (_op["events"]["count"], _op["treasures"]["count"],
           _op["monsters"]["count"], _op["seers_huts"]["count"],
           _op["quest_guards"]["count"], _op["global_events"]["count"],
           _op["town_events"]["count"], _op["signs"]["count"],
           _op["mines"]["count"], _op["dwellings"]["count"],
           _op["garrisons"]["count"], _op["boats"]["count"],
           _op["obelisks"]["count"]),
        "high",
        "проход по таблицам упирается ровно в players_start на 66/66")
    add(players_start, num_towns_pos, "players",
        "Player[8] по %d байт: цвет, герои, таверна, личность, догадка о Граале, "
        "дни без города, список городов (i8[72]), ресурсы i32[7] (+98), битмаски посещений"
        % player_size,
        "high")
    add(num_towns_pos, heroes_start, "towns",
        "u8 num_towns + Town[%d] по %d+len(name) байт: id, owner, type, координаты, "
        "гарнизон, имя (cp1251), найм, постройки, заклинания" % (num_towns, TOWN_FIXED),
        "high", "длина записи установлена обратным проходом от героев")
    add(heroes_start, heroes_end, "heroes",
        "Hero[%d] по %s байт: координаты, владелец, характеристики, армия, имя, "
        "навыки, заклинания, артефакты" % (slots, hero_size if hero_size else "?"),
        "high",
        "поля сверены с h3sed по всем 198 слотам и 66 сейвам (см. test_gm1map.py, п.11)")
    add(owners_off, owners_off + slots, "hero_owner",
        "uint8 slots: владелец каждого слота героя (0x40 = выключен/в таверне)", "high")
    add(owners_off + slots, tail_base, "hero_can_be_hired_by",
        "uint8 slots: битмаска игроков, которые могут нанять героя", "high")
    add(tail_base, fog_start, "game_tail",
        "u8[2], Грааль (x i16, y i16, z i8), u8[3], is_cheater, day/week/month u16, "
        "u8[32], рынок артефактов (28), visited_objects u8[32], шатры u8[8], "
        "картографы (6+3), u8[4]", "medium")
    add(fog_start, fog_end, "fog_of_war",
        "TileVisibility[%d]: visibility u8 (битмаска игроков) + has_adjacent_monster u8"
        % ncells, "high")

    # --- хвост HotA (бывший hota_extra): 5 секций
    _t = tail_doc
    add(fog_end, _t["portals"]["offset"] + _t["portals"]["size"], "portals",
        "u32 monolith_channels (=%d), u32 faction_count (=%d) и TransportVector[40]: "
        "u16 count + count*4 (CoordinatesPacked) — монолиты, воронки, подземные врата"
        % (_t["portals"]["monolith_channels"], _t["portals"]["faction_count"]),
        "high", "ровно 40 векторов; счётчики совпадают по всем 66 сейвам")
    add(_t["universities"]["offset"],
        _t["universities"]["offset"] + _t["universities"]["size"], "universities",
        "u16 count + count × 4 × u32 (id навыков 0..28); на этой карте %d"
        % _t["universities"]["count"], "high")
    add(_t["creature_banks"]["offset"],
        _t["creature_banks"]["offset"] + _t["creature_banks"]["size"],
        "creature_banks",
        "u16 count + count записей: Troops-охрана (56) + ресурсы i32[7] (28) + "
        "существо-награда i32 + u8 + u16 num_artifacts + num_artifacts × u32; "
        "на этой карте %d банков" % _t["creature_banks"]["count"],
        "high", "288 записей одинаковы во всех 66 сейвах (карта не меняется)")
    add(_t["state"]["offset"], _t["state"]["offset"] + _t["state"]["size"],
        "hota_state",
        "журнал прошлого хода: u32 count + события (теги 0x00..0x0C), u32 coords + "
        "count*12, u32, u32 pandora + count*%d, u32 monsters + count*33, "
        "u32 resources + count*18, StatePlayer[8] (3+u32+векторы), финальный блок %d байт"
        % (_t["state"]["pandora_stride"], _t["state"]["final_block"]["size"]),
        "high",
        "события (%d шт. в этом сейве) разбираются ровно по счётчику на всей "
        "выборке обоих наборов; финальный блок кончается там, где начинается HD3"
        % _t["state"]["replay_events"]["count"])
    add(_t["hd_trailer"]["offset"], _t["hd_trailer"]["offset"] + _t["hd_trailer"]["size"],
        "hd_trailer",
        "трейлер HD+ (HotA HD-mod): маркер 'HD3\\0' + u32 + нули; %d байт в этом сейве "
        "(4108…4136 в 1.7.3, 4108 — в начале 1.8.1)" % _t["hd_trailer"]["size"],
        "high", "размер = весь остаток файла — от маркера HD3 до конца")

    # проверка покрытия
    secs.sort(key=lambda s: s["offset"])
    prev = 0
    for s in secs:
        if s["offset"] != prev:
            raise Gm1Error("карта секций не покрывает файл: дыра/нахлёст в %#x" % prev)
        prev = s["offset"] + s["size"]
    if prev != n:
        raise Gm1Error("карта секций кончается в %#x, файл — в %#x" % (prev, n))

    terrain = tiles_terrain(raw, tile_offs)
    res = {
        "file": os.path.abspath(path),
        "raw_size": n,
        "header": hdr,
        "map_size": size,
        "levels": levels,
        "cells": ncells,
        "turn": {"day": day, "week": week, "month": month, "number": turn},
        "sections": secs,
        "tiles": {"offset": tiles_start, "count": len(tile_offs),
                  "offsets": tile_offs},
        "terrain": terrain,
        "terrain_source": "tiles[i].terrain_type",
        "templates": {"offset": tpl_count_off, "count": len(tpl_names),
                      "names": [x.decode("latin-1") for x in tpl_names],
                      "types": tpl_types, "subtypes": tpl_subtypes},
        "objects": {"offset": tpl_end, "count": obj_count,
                    "list": objects},
        "players": {"offset": players_start, "count": PLAYER_COUNT,
                    "size": player_size,
                    "list": player_docs},
        "towns": {"offset": num_towns_pos, "count": num_towns, "list": towns},
        "heroes": {"offset": heroes_start, "count": slots, "size": hero_size,
                   "on_map": sum(1 for h in hero_docs if h["on_map"]),
                   "list": hero_docs},
        "fog": {"offset": fog_start, "count": ncells, "state": list(fog_state),
                "info": fog_info},
        "header_doc": header_doc,
        "map_settings": map_settings_doc,
        "object_properties": props_doc,
        "tail": tail_doc,
        "owners_offset": owners_off,
        "game_tail": {"offset": tail_base},
        "raw": raw,
    }
    return res


# ---------------------------------------------------------------------------
# 3b. Состояние объектов на день: что ещё стоит на карте
# ---------------------------------------------------------------------------
def buried_grail(res):
    """Координаты зарытого Грааля или None, если его нет на карте."""
    offset = res["game_tail"]["offset"]
    x, y, z, _, present = struct.unpack_from("<hhbBB", res["raw"], offset + 2)
    w = res["map_size"]
    if present == 1 and 0 <= x < w and 0 <= y < w and 0 <= z < res["levels"]:
        return x, y, z
    return None


def object_states(res):
    """Состояние объектов — из клетки-входа (`Tile+14`, `object_properties`).

    Поле `+14` записи клетки — не одно число на весь объект: у многоклеточного
    объекта часть клеток несёт служебные значения (0, 1, 2…), а настоящий
    стейт лежит в клетке-**входе** — той, где в `access_flags` стоит `0x10`
    (туда встаёт герой, чтобы посетить объект). Проверено на банках и
    университетах: у всех 29 университетов `323.GM1` и у всех 284 банков
    значения с клеток-входов дают индексы 0…n−1 без повторов.

    Раскладка битов установлена по коду `h3save-parser` и сверена здесь:

    * банк (`тип 16`, утопия `25`, склеп `84`): `+13` — номер записи в
      `tail.creature_banks` (`bank_state_index`, биты 13…23), бит 25 — «банк
      разграблен» (в записи при этом обнуляются отряды охраны);
    * университет (`104`): биты 13… — номер записи в `tail.universities`;
    * древо знаний (`102`): биты 13…14 — `cost_type` (0 — бесплатно,
      1 — 2000 золота, 2 — 10 самоцветов);
    * прочие объекты — просто «сырое» значение поля.

    Возвращает `{индекс объекта: {"props": u32, "class": тип, "subtype":
    подтип, "tile": номер клетки}}`. Объекты без клетки-входа сюда не попадают.
    """
    raw = res["raw"]
    count = res["objects"]["count"]
    heroes = {h["hero_id"]: h for h in res["heroes"]["list"] if h["on_map"]}
    w = res["map_size"]
    out = {}
    for n, off in enumerate(res["tiles"]["offsets"]):
        if not raw[off + TILE_ACCESS_OFF] & TILE_ACCESS_ENTRANCE:
            continue
        oid = u16(raw, off + 12)
        if oid >= count or oid in out:
            continue
        cls = u16(raw, off + 8)
        subtype = u16(raw, off + 10)
        props = u32(raw, off + 14)
        if cls == HERO_OBJECT_TYPE:
            # На занятом входе Tile+14 хранит ID героя. Игра переносит
            # состояние объекта под ним в запись героя до его ухода.
            tpl = res["objects"]["list"][oid]["def"]
            if res["templates"]["types"][tpl] != HERO_OBJECT_TYPE:
                hero = heroes.get(props)
                if not hero or hero["x"] + w * (hero["y"] + w * hero["z"]) != n:
                    continue
                start = hero["offset"]
                fields = gm1props.HERO_FIELDS
                cls = u32(raw, start + fields["object_type_under"])
                if (not raw[start + fields["object_below"]]
                        or cls != res["templates"]["types"][tpl]):
                    continue
                props = u32(raw, start + fields["object_below_setup"])
                subtype = res["templates"]["subtypes"][tpl]
        out[oid] = {"props": props, "class": cls, "subtype": subtype, "tile": n}
    return out


def tile_objects(res):
    """Снимок объектов по секции Tile одного сейва.

    В записи Tile (22 байта, см. SAVE_FORMAT.md §5) есть
    +8  u16 object_class   — тип объекта (5 артефакт, 54 монстр, 53 шахта…),
    +10 u16 object_subtype — подтип (id существа, id артефакта),
    +12 u16 object_idx     — индекс экземпляра в списке objects,
    +14 u32 object_properties — для монстра младшие 12 бит = размер отряда,
    +18 u32 num_objects_to_render + сами записи по 4 байта.

    Младшие 16 бит записи отрисовки — индекс экземпляра объекта. Если объекта
    на карте уже нет (артефакт подобран, монстр убит), его индекс не
    встречается ни в одной клетке: на 180×180 за партию так пропадает
    401 → 261 артефакт и 688 → 359 монстров.

    Возвращает {"present": [индексы], "main": {индекс: [class, subtype, setup]}}.
    """
    raw = res["raw"]
    count = res["objects"]["count"]
    present = set()
    main = {}
    for off in res["tiles"]["offsets"]:
        cls = u16(raw, off + 8)
        oid = u16(raw, off + 12)
        if cls not in (0, 0xFFFF) and 0 <= oid < count:
            main.setdefault(oid, [cls, u16(raw, off + 10), u32(raw, off + 14)])
        for k in range(u32(raw, off + 18)):
            ref = u32(raw, off + TILE_FIXED + TILE_RENDER_ENTRY * k) & 0xFFFF
            if ref < count:
                present.add(ref)
    return {"present": sorted(present), "main": dict(sorted(main.items()))}


# ---------------------------------------------------------------------------
# 4. Печать
# ---------------------------------------------------------------------------
def print_sections(res):
    print(ui("# %s: %d байт после распаковки, карта — %d клеток",
             "# %s: %d uncompressed bytes, %d map tiles")
          % (os.path.basename(res["file"]), res["raw_size"], res["cells"]))
    print("%-10s %10s %10s  %-26s %-8s %s" % ("offset", "end", "size", ui("секция", "section"),
                                              ui("уверен.", "conf."), ui("назначение", "purpose")))
    total = 0
    for s in res["sections"]:
        total += s["size"]
        print("%#010x %#10x %10d  %-26s %-8s %s"
              % (s["offset"], s["offset"] + s["size"], s["size"], s["name"],
                 s["confidence"], section_label(s)))
    print(ui("# сумма секций: %d = размер файла %d: %s", "# section total: %d = file size %d: %s")
          % (total, res["raw_size"], "OK" if total == res["raw_size"] else ui("РАСХОЖДЕНИЕ",
                                                                              "MISMATCH")))
    low = sum(s["size"] for s in res["sections"] if s["confidence"] == "low")
    resid = sum(s.get("residual", 0) for s in res["sections"])
    print(ui("# доля секций с низкой уверенностью: %.2f %% (%d байт)",
             "# low-confidence sections: %.2f %% (%d bytes)")
          % (100.0 * low / res["raw_size"], low))
    print(ui("# не идентифицировано по полям: %.3f %% (%d байт)",
             "# unidentified fields: %.3f %% (%d bytes)")
          % (100.0 * resid / res["raw_size"], resid))


def print_props(res):
    """Сводка по object_properties: таблицы, счётчики, примеры записей."""
    op = res["object_properties"]
    print(ui("# object_properties %#x..%#x (%d байт) — 13 таблиц",
             "# object_properties %#x..%#x (%d bytes) — 13 tables")
          % (op["offset"], op["offset"] + op["size"], op["size"]))
    for key, title in (("events", "events/Pandora"), ("treasures", "treasures"),
                       ("monsters", "monsters"), ("seers_huts", "seers_huts"),
                       ("quest_guards", "quest_guards"),
                       ("global_events", "global_events"),
                       ("town_events", "town_events"), ("signs", "signs"),
                       ("mines", "mines"), ("dwellings", "dwellings"),
                       ("garrisons", "garrisons"), ("boats", "boats")):
        t = op[key]
        print(ui("  %-14s offset %#08x  count %-5d  ширина счётчика %d",
                 "  %-14s offset %#08x  count %-5d  counter width %d")
              % (title, t["offset"], t["count"], t["count_width"]))
    ob = op["obelisks"]
    print(ui("  %-14s offset %#08x  count %-5d  + 48 байт Obelisk[]",
             "  %-14s offset %#08x  count %-5d  + 48 bytes Obelisk[]")
          % ("obelisks", ob["offset"], ob["count"]))
    sh = op["seers_huts"]["entries"]
    if sh:
        e = sh[0]
        print(ui("  хижина провидца: миссий %d, типы %s, награда type=%d",
                 "  seer's hut: %d quests, types %s, reward type=%d")
              % (e["quest_count"], [q["type_name"] for q in e["quests"]],
                 e["reward"]["type"]))
        q = e["quests"][0]
        print(ui("    миссия: %s, дедлайн %d, строки %d/%d/%d символов",
                 "    quest: %s, deadline %d, strings %d/%d/%d characters")
              % (q["type_name"], q["deadline"], len(q["proposal"]),
                 len(q["progress"]), len(q["completion"])))
    if op["mines"]["entries"]:
        m = op["mines"]["entries"][0]
        print(ui("  первая шахта: owner=%d type=%d coords=(%d,%d,%d)",
                 "  first mine: owner=%d type=%d coords=(%d,%d,%d)")
              % (m["owner"], m["type"], m["x"], m["y"], m["z"]))
    if op["dwellings"]["entries"]:
        d = op["dwellings"]["entries"][0]
        print(ui("  первое жилище: class=%d subclass=%d существа=%s запасы=%s (%d,%d)",
                 "  first dwelling: class=%d subclass=%d creatures=%s stock=%s (%d,%d)")
              % (d["object_class"], d["object_subclass"], d["creature_types"],
                 d["creature_counts"], d["x"], d["y"]))


def print_settings(res):
    """Сводка по map_settings."""
    ms = res["map_settings"]
    print(ui("# map_settings %#x..%#x (%d байт)", "# map_settings %#x..%#x (%d bytes)")
          % (ms["offset"], ms["offset"] + ms["size"], ms["size"]))
    print(ui("  версия карты        %#x (HotA), HotA-поля %s",
             "  map version         %#x (HotA), HotA fields %s")
          % (ms["version"], ms["hota"]))
    print(ui("  размер              %d x %d, два уровня: %s",
             "  size                %d x %d, two levels: %s")
          % (ms["map_size"], ms["map_size"], ms["two_levels"]))
    print(ui("  имя карты           %r", "  map name            %r") % ms["name"])
    print(ui("  описание            %r", "  description         %r") % (ms["description"][:80] + "…"
                                       if len(ms["description"]) > 80
                                       else ms["description"]))
    print(ui("  сложность/лимит     %d / %d", "  difficulty/limit    %d / %d") % (ms["difficulty"], ms["max_hero_level"]))
    print(ui("  игроки              %s", "  players             %s")
          % ", ".join("%d:%s%s" % (s["index"],
                                   "H" if s["can_be_human"] else "",
                                   "C" if s["can_be_computer"] else "")
                      for s in ms["player_specs"]))
    print(ui("  победа/поражение    type %#x / %#x", "  victory/loss        type %#x / %#x")
          % (ms["victory"]["type"], ms["loss"]["type"]))
    print(ui("  команд              %d, доступных героев %d",
             "  teams               %d, available heroes %d")
          % (ms["num_teams"], len(ms["allowed_heroes"])))
    ss = ms["starting_info"]
    print(ui("  .h3m-файл           %r в %r (difficulty %d, %d байт)",
             "  .h3m file           %r in %r (difficulty %d, %d bytes)")
          % (ss["map_filename"], ss["maps_directory"], ss["game_difficulty"], ss["size"]))
    print(ui("  кампания            %s", "  campaign            %s") % (ui("есть", "yes") if ms["header_tail"]["has_campaign"] else ui("нет",
                                                                                                        "no")))
    print(ui("  путь сохранения     %r, seed %#x", "  save path           %r, seed %#x")
          % (ms["header_tail"]["save_path"], ms["header_tail"]["random_seed"]))
    print(ui("  флаги карты         %d байт: %d не разобрано (из них маркеры ff 10/a6/a6) "
          "+ %d флагов артефактов",
             "  map flags           %d bytes: %d unknown (including markers ff 10/a6/a6) + %d artifact flags")
          % (ms["flags_block_size"], ms["flags_head_size"],
             len(ms["placed_artifacts"])))
    print(ui("  текущая сплетня     %d байт: %r", "  current rumor       %d bytes: %r")
          % (len(ms["current_rumor"]), ms["current_rumor"][:60]))
    if ms.get("black_market_count") is not None:
        print(ui("  хвост (%s)     запрещено артефактов %d, резерв %d, "
              "чёрных рынков %d",
                 "  tail (%s)     banned artifacts %d, reserved %d, black markets %d")
              % (ms.get("tail_model"),
                 sum(bin(b).count("1") for b in ms["banned_artifacts"]),
                 len(ms["reserved_zeros"]), ms["black_market_count"]))
    elif ms.get("tail_1704") is not None:
        print(ui("  хвост (%s)     %d байт (не разобрано), рынков артефактов %d",
                 "  tail (%s)     %d bytes (unknown), artifact markets %d")
              % (ms.get("tail_model"), len(ms["tail_1704"]),
                 ms["artifact_markets_count"]))
    else:
        print(ui("  хвост               %d байт, модель %s (байты в map_tail)",
                 "  tail                %d bytes, model %s (bytes in map_tail)")
              % (ms["tail_size"], ms.get("tail_model") or ui("не опознана", "unknown")))


def print_players(res):
    """Сводка по игрокам: цвет, герои, города, ресурсы."""
    pl = res["players"]
    print(ui("# players %#x..%#x (%d × %d байт)", "# players %#x..%#x (%d × %d bytes)")
          % (pl["offset"], pl["offset"] + pl["count"] * pl["size"],
             pl["count"], pl["size"]))
    for p in pl["list"]:
        if not (p["num_heroes"] or p["num_towns"] or any(p["resources"])):
            continue
        print(ui("  игрок %d: героев %d %s, городов %d %s, дней без города %d, "
              "ресурсы %s",
                 "  player %d: heroes %d %s, towns %d %s, days without a town %d, resources %s")
              % (p["index"], p["num_heroes"],
                 [h for h in p["heroes"] if h != 0xFF],
                 p["num_towns"], p["towns"], p["days_left"], p["resources"]))


def print_tail(res):
    """Сводка по хвосту HotA."""
    t = res["tail"]
    print(ui("# хвост HotA %#x..%#x (%d байт)", "# HotA tail %#x..%#x (%d bytes)")
          % (t["offset"], t["offset"] + t["size"], t["size"]))
    p = t["portals"]
    used = [(v["index"], v["count"]) for v in p["vectors"] if v["count"]]
    print(ui("  порталы             каналов %d, фракций %d, векторов 40, "
          "непустых %d %s",
             "  portals             channels %d, factions %d, vectors 40, nonempty %d %s") % (p["monolith_channels"], p["faction_count"],
                              len(used), used[:8]))
    u = t["universities"]
    print(ui("  университеты        %d", "  universities        %d") % u["count"])
    b = t["creature_banks"]
    filled = sum(1 for e in b["entries"] if e["guards"]["stacks"])
    print(ui("  банки существ       %d записей (с охраной %d)",
             "  creature banks      %d entries (%d guarded)") % (b["count"], filled))
    st = t["state"]
    ev = st["replay_events"]
    print(ui("  журнал хода         событий %d (%s)", "  turn log            %d events (%s)")
          % (ev["count"], ", ".join("%s=%d" % kv for kv in sorted(ev["tags"].items()))))
    print("  coords/pandora/monsters/resources  %d/%d/%d/%d"
          % (st["coords"]["count"], st["pandora"]["count"],
             st["monsters"]["count"], st["resources"]["count"]))
    print(ui("  блоки игроков       %d x %s байт, финальный блок %d байт",
             "  player blocks       %d x %s bytes, final block %d bytes")
          % (len(st["players"]), st["players"][0]["size"], st["final_block"]["size"]))
    print(ui("  трейлер HD+         %d байт ('HD3', u32=%s)",
             "  HD+ trailer         %d bytes ('HD3', u32=%s)")
          % (t["hd_trailer"]["size"], t["hd_trailer"]["payload_u32"]))


def print_summary(res):
    hdr = res["header"]
    print(ui("файл:      %s", "file:      %s") % res["file"])
    print(ui("распакован:%d байт", "unpacked:  %d bytes") % res["raw_size"])
    print(ui("версия:    %s.%s  карта: %s, %dx%d", "version:   %s.%s  map: %s, %dx%d")
          % (hdr.get("version_major"), hdr.get("version_minor"),
             hdr.get("map"), res["map_size"], res["map_size"]))
    print(ui("дата:      день %d неделя %d месяц %d (номер хода %d)",
             "date:      day %d week %d month %d (turn %d)")
          % (res["turn"]["day"], res["turn"]["week"], res["turn"]["month"],
             res["turn"]["number"]))
    print(ui("секции:    %d (%d байт, покрытие 100 %%)", "sections:  %d (%d bytes, coverage 100 %%)")
          % (len(res["sections"]), res["raw_size"]))
    print(ui("террейн:   %d клеток из секции tiles (offset %#x), значения %s",
             "terrain:   %d tiles from tiles section (offset %#x), values %s")
          % (len(res["terrain"]), res["tiles"]["offset"],
             sorted(set(res["terrain"]))))
    hist = {}
    for t in res["terrain"]:
        hist[t] = hist.get(t, 0) + 1
    print("           " + ", ".join("%s=%d" % (terrain_label(TERRAIN_NAMES.get(k, k)), v)
                                    for k, v in sorted(hist.items())))
    print(ui("шаблоны:   %d", "templates: %d") % res["templates"]["count"])
    print(ui("объекты:   %d", "objects:   %d") % res["objects"]["count"])
    print(ui("города:    %d", "towns:     %d") % res["towns"]["count"])
    print(ui("герои:     %d слотов%s", "heroes:    %d slots%s") % (res["heroes"]["count"],
          "" if res["heroes"]["size"] is None
          else ui(" по %d байт", " of %d bytes each") % res["heroes"]["size"]))


def print_terrain(res, names=False):
    w = res["map_size"]
    grid = res["terrain"]
    for y in range(w):
        row = grid[y * w:(y + 1) * w]
        if names:
            print(" ".join(terrain_label(TERRAIN_NAMES.get(v, str(v)))[:3] for v in row))
        else:
            print(" ".join("%2d" % v for v in row))


TERRAIN_COLORS = {
    0: (150, 110, 70), 1: (230, 205, 130), 2: (90, 160, 70), 3: (235, 240, 245),
    4: (80, 120, 90), 5: (150, 130, 110), 6: (70, 60, 60), 7: (190, 80, 50),
    8: (60, 90, 200), 9: (140, 140, 140), 10: (120, 150, 90), 11: (200, 170, 120),
}


def terrain_png(res, path, scale=4):
    """Рисует сетку террейна (из файла) в PNG, помечает города."""
    from PIL import Image, ImageDraw
    w = res["map_size"]
    img = Image.new("RGB", (w * scale, w * scale))
    draw = ImageDraw.Draw(img)
    for i, v in enumerate(res["terrain"]):
        x, y = (i % w) * scale, (i // w) * scale
        color = TERRAIN_COLORS.get(v, (255, 0, 255))
        draw.rectangle([x, y, x + scale - 1, y + scale - 1], fill=color)
    for t in res["towns"]["list"]:
        x, y = t["x"] * scale, t["y"] * scale
        draw.rectangle([x - 1, y - 1, x + scale, y + scale], outline=(255, 0, 0))
    img.save(path)
    return path


def terrain_json(res, path):
    w = res["map_size"]
    cells = []
    for i, off in enumerate(res["tiles"]["offsets"]):
        cells.append({"x": i % w, "y": i // w,
                      "field_offset": off,
                      "terrain": res["terrain"][i],
                      "terrain_name": TERRAIN_NAMES.get(res["terrain"][i])})
    doc = {"file": res["file"], "map_size": w,
           "tiles_section_offset": res["tiles"]["offset"],
           "source": "tiles[i].terrain_type",
           "cells": cells}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False)
    return path


# ---------------------------------------------------------------------------
# 5. Диф двух дней на уровне полей
# ---------------------------------------------------------------------------
def diff_saves(pa, pb):
    a = parse_save(pa)
    b = parse_save(pb)
    out = []

    def line(txt=""):
        out.append(txt)

    line(ui("A: %s (ход %d)", "A: %s (turn %d)") % (os.path.basename(a["file"]), a["turn"]["number"]))
    line(ui("B: %s (ход %d)", "B: %s (turn %d)") % (os.path.basename(b["file"]), b["turn"]["number"]))
    line()

    # заголовок
    ha, hb = a["header"], b["header"]
    line("== header")
    for key in ("version_major", "version_minor", "map", "size", "nick", "date"):
        if ha.get(key) != hb.get(key):
            line("  %s: %r -> %r" % (key, ha.get(key), hb.get(key)))
    if ha.get("description") != hb.get("description"):
        line(ui("  description: изменилось (%d -> %d символов)",
                "  description: changed (%d -> %d characters)")
             % (len(ha.get("description") or ""), len(hb.get("description") or "")))

    # шаблоны
    na, nb = a["templates"]["names"], b["templates"]["names"]
    line("== object_templates: %d -> %d (%+d)" % (len(na), len(nb), len(nb) - len(na)))
    only_a = [n for n in na if n.lower() not in {x.lower() for x in nb}]
    only_b = [n for n in nb if n.lower() not in {x.lower() for x in na}]
    if only_a:
        line(ui("  исчезли: %s", "  removed: %s") % ", ".join(sorted(set(only_a))[:12]))
    if only_b:
        line(ui("  появились: %s", "  added: %s") % ", ".join(sorted(set(only_b))[:12]))

    # объекты
    oa, ob = a["objects"]["list"], b["objects"]["list"]
    line("== objects: %d -> %d" % (len(oa), len(ob)))
    tnames_a = [x.decode("latin-1").lower() for x in
                [n.encode("latin-1") for n in a["templates"]["names"]]]
    tnames_b = [x.decode("latin-1").lower() for x in
                [n.encode("latin-1") for n in b["templates"]["names"]]]
    changed = 0
    moved = 0
    if len(oa) == len(ob):
        for i, (x, y) in enumerate(zip(oa, ob)):
            if (x["x"], x["y"], x["z"]) != (y["x"], y["y"], y["z"]):
                moved += 1
                if moved <= 8:
                    line(ui("  объект #%d: (%d,%d,%d) -> (%d,%d,%d)",
                            "  object #%d: (%d,%d,%d) -> (%d,%d,%d)")
                         % (i, x["x"], x["y"], x["z"], y["x"], y["y"], y["z"]))
            da, db = tnames_a[x["def"]], tnames_b[y["def"]]
            if da != db:
                changed += 1
                if changed <= 40:
                    line(ui("  объект #%d %s: def '%s' -> '%s'", "  object #%d %s: def '%s' -> '%s'")
                         % (i, (x["x"], x["y"]), da, db))
    line(ui("  сдвинулось: %d, сменило деф: %d", "  moved: %d, changed def: %d") % (moved, changed))

    # террейн (должен быть неизменен)
    ta, tb = a["terrain"], b["terrain"]
    if len(ta) == len(tb):
        diff = [(i, ta[i], tb[i]) for i in range(len(ta)) if ta[i] != tb[i]]
        line(ui("== terrain: %d клеток, расхождений %d%s", "== terrain: %d tiles, differences %d%s")
             % (len(ta), len(diff),
                "" if not diff else ui(" (ВНИМАНИЕ: карта не должна меняться)",
                                       " (WARNING: map should stay unchanged)")))
        for i, x, y in diff[:8]:
            line(ui("  клетка (%d,%d): %s -> %s", "  tile (%d,%d): %s -> %s")
                 % (i % a["map_size"], i // a["map_size"],
                    terrain_label(TERRAIN_NAMES.get(x, x)), terrain_label(TERRAIN_NAMES.get(y, y))))
    else:
        line(ui("== terrain: разные размеры карты (%d vs %d)",
                "== terrain: different map sizes (%d vs %d)") % (len(ta), len(tb)))

    # города
    line("== towns: %d -> %d" % (a["towns"]["count"], b["towns"]["count"]))
    for x, y in zip(a["towns"]["list"], b["towns"]["list"]):
        if (x["name"], x["owner"], x["type"], x["x"], x["y"]) != \
           (y["name"], y["owner"], y["type"], y["x"], y["y"]):
            line(ui("  '%s' (%d,%d): owner %d->%d, type %d->%d, имя '%s'->'%s'",
                    "  '%s' (%d,%d): owner %d->%d, type %d->%d, name '%s'->'%s'")
                 % (x["name"], x["x"], x["y"], x["owner"], y["owner"],
                    x["type"], y["type"], x["name"], y["name"]))
        if x.get("buildings_count") != y.get("buildings_count"):
            line(ui("  '%s' (%d,%d): зданий %d->%d", "  '%s' (%d,%d): buildings %d->%d")
                 % (x["name"], x["x"], x["y"],
                    x.get("buildings_count", 0), y.get("buildings_count", 0)))

    # игроки
    line("== players")
    for i in range(PLAYER_COUNT):
        pa_off = a["players"]["offset"] + i * a["players"]["size"]
        pb_off = b["players"]["offset"] + i * b["players"]["size"]
        ra = [struct.unpack_from("<i", a["raw"], pa_off + 98 + 4 * k)[0] for k in range(7)]
        rb = [struct.unpack_from("<i", b["raw"], pb_off + 98 + 4 * k)[0] for k in range(7)]
        if ra != rb:
            line(ui("  игрок %d ресурсы %s -> %s", "  player %d resources %s -> %s") % (i, ra, rb))

    # маска (смещение может съехать: записи переменной длины до тумана)
    fa, fb = a["fog"]["state"], b["fog"]["state"]
    if len(fa) == len(fb):
        same = sum(1 for i in range(len(fa)) if fa[i] == fb[i])
        line(ui("== fog_of_war: %#x -> %#x, совпадает %d из %d клеток (%.1f %%)",
                "== fog_of_war: %#x -> %#x, %d of %d tiles match (%.1f %%)")
             % (a["fog"]["offset"], b["fog"]["offset"], same, len(fa),
                100.0 * same / len(fa)))
    else:
        line(ui("== fog_of_war: разные размеры (%d vs %d)",
                "== fog_of_war: different sizes (%d vs %d)") % (len(fa), len(fb)))

    line(ui("== дата: ход %d -> %d", "== date: turn %d -> %d") % (a["turn"]["number"], b["turn"]["number"]))
    return "\n".join(out)


# ---------------------------------------------------------------------------
# 6. CLI
# ---------------------------------------------------------------------------
def main(argv=None):
    select_language(argv)
    ap = argparse.ArgumentParser(description=ui("Карта байтов и террейн сейва .GM1/.GM2",
                                                "Byte layout and terrain of a .GM1/.GM2 save"))
    add_language(ap)
    ap.add_argument("save")
    ap.add_argument("--sections", action="store_true", help=ui("карта секций", "section layout"))
    ap.add_argument("--summary", action="store_true", help=ui("краткая сводка", "short summary"))
    ap.add_argument("--terrain", action="store_true", help=ui("террейн числами", "terrain codes"))
    ap.add_argument("--terrain-names", action="store_true", help=ui("террейн именами",
                                                                    "terrain names"))
    ap.add_argument("--terrain-json", metavar="FILE", help=ui("террейн с трассировкой в JSON",
                                                              "write terrain with offsets to JSON"))
    ap.add_argument("--terrain-png", metavar="FILE", help=ui("PNG-карта террейна из файла",
                                                             "write a terrain map to PNG"))
    ap.add_argument("--props", action="store_true",
                    help=ui("таблицы свойств объектов", "object property tables"))
    ap.add_argument("--settings", action="store_true", help=ui("настройки карты", "map settings"))
    ap.add_argument("--tail", action="store_true", help=ui("хвост HotA (порталы/банки/журнал)",
                                                           "HotA tail (portals/banks/turn log)"))
    ap.add_argument("--heroes", action="store_true", help=ui("все слоты героев", "all hero slots"))
    ap.add_argument("--players", action="store_true",
                    help=ui("игроки: герои, города, ресурсы", "players: heroes, towns, resources"))
    ap.add_argument("--json", metavar="FILE", help=ui("полный разбор в JSON",
                                                      "write full parse results to JSON"))
    ap.add_argument("--diff", metavar="OTHER", help=ui("различия с другим сейвом",
                                                       "compare with another save"))
    ap.add_argument("--version", action="version", version=__version__)
    args = ap.parse_args(argv)

    if args.diff:
        print(diff_saves(args.save, args.diff))
        return 0

    res = parse_save(args.save)
    if args.sections:
        print_sections(res)
    if args.summary or not (args.terrain or args.terrain_names or args.json
                            or args.terrain_json):
        print_summary(res)
    if args.props:
        print_props(res)
    if args.players:
        print_players(res)
    if args.settings:
        print_settings(res)
    if args.tail:
        print_tail(res)
    if args.heroes:
        for h in res["heroes"]["list"]:
            if h["on_map"] or h["name"]:
                print("  %3d  %-14s owner=%-3d (%3d,%3d) L%-2d exp=%-8d "
                      "move=%d/%d mana=%-3d A/D/P/K=%s army=%s"
                      % (h["slot"], tr(h["name"]), h["owner"], h["x"], h["y"],
                         h["level"], h["experience"], h["move_points"],
                         h["move_points_max"], h["spell_points"],
                         "/".join(str(v) for v in h["primary_skills"]),
                         ",".join("%d×%d" % (s["count"], s["creature"])
                                  for s in h["army_filled"])))
    if args.terrain:
        print_terrain(res, names=False)
    if args.terrain_names:
        print_terrain(res, names=True)
    if args.terrain_json:
        print(ui("террейн с трассировкой: %s", "terrain with offsets: %s") % terrain_json(res, args.terrain_json))
    if args.terrain_png:
        print(ui("карта террейна: %s", "terrain map: %s") % terrain_png(res, args.terrain_png))
    if args.json:
        doc = dict(res)
        doc.pop("raw", None)
        doc.pop("terrain", None)
        doc["terrain_source"] = res["terrain_source"]
        doc["tiles"] = {"offset": res["tiles"]["offset"], "count": res["tiles"]["count"]}
        doc["fog"] = {"offset": res["fog"]["offset"], "count": res["fog"]["count"],
                      "info": res["fog"]["info"]}
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=1)
        print(ui("разбор: %s", "parse results: %s") % args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
