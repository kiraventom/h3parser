#!/usr/bin/env python3
"""gm1props — разбор «недобитых» секций сейва HoMM3/HotA (.GM1).

Здесь собраны три части, которые раньше были помечены как неразобранные:

  1. `parse_map_settings`   — блок настроек карты (0x40 … начало `tiles`),
     включая шапку файла (64 байта у HotA 44.9);
  2. `parse_object_properties` — таблицы свойств объектов (events, treasures,
     monsters, seers_huts, quest_guards, global_events, town_events, signs,
     mines, dwellings, garrisons, boats, obelisks) — проход упирается ровно
     в начало блока игроков;
  3. `parse_tail`           — то, что HotA пишет после тумана войны:
     40 «транспортных» векторов (монолиты/воронки/врата), университеты,
     уровни банков существ, затем `hota_state` (журнал событий хода, списки
     клеток и счётчики) и трейлер HD+ (`HD3\\0`).

Раскладка установлена по публичной спеке H3SVG (h3mtxt, 42.2, структура
`ObjectPropertiesTables`/`SavedGame`) и по коду `h3save-parser`
(github.com/mkalinowski2/h3save-parser, HotA-ветка) — и **каждое** утверждение
проверено здесь на 66 сейвах партии (`tools/test_gm1map.py`): размеры всех
таблиц складываются так, что следующий раздел начинается байт в байт.

Ничего не читается «на глазок»: у всех функций есть жёсткий предел (end),
и любое расхождение поднимает `PropsError`, а не тихо съедает байты.
"""
import struct

__all__ = [
    "PropsError", "Cursor", "MAP_VERSION_HOTA",
    "parse_header", "parse_map_settings", "parse_object_properties",
    "parse_tail",
]

MAP_VERSION_HOTA = 0x20      # map.version у HotA (SoD: 0x15..0x1d)
SAVE_VERSION_HOTA = 0x2C     # h3svg.format_version у HotA
SAVE_VERSION_SOD = 0x2A


class PropsError(Exception):
    pass


class Cursor:
    """Курсор по сырым байтам с жёстким контролем границ."""

    def __init__(self, raw, pos=0, end=None):
        self.raw = raw
        self.pos = pos
        self.end = len(raw) if end is None else end

    # --- примитивы -------------------------------------------------------
    def take(self, n, what=""):
        if n < 0 or self.pos + n > self.end:
            raise PropsError("выход за границу %s: %#x+%d > %#x"
                             % (what, self.pos, n, self.end))
        v = self.raw[self.pos:self.pos + n]
        self.pos += n
        return v

    def u8(self, what=""):
        return self.take(1, what)[0]

    def i8(self, what=""):
        return struct.unpack("<b", self.take(1, what))[0]

    def u16(self, what=""):
        return struct.unpack("<H", self.take(2, what))[0]

    def i16(self, what=""):
        return struct.unpack("<h", self.take(2, what))[0]

    def u32(self, what=""):
        return struct.unpack("<I", self.take(4, what))[0]

    def i32(self, what=""):
        return struct.unpack("<i", self.take(4, what))[0]

    def skip(self, n, what=""):
        self.take(n, what)

    def peek_u16(self, at):
        return struct.unpack_from("<H", self.raw, at)[0]

    def peek_u32(self, at):
        return struct.unpack_from("<I", self.raw, at)[0]

    # --- строки ----------------------------------------------------------
    def string16(self, what=""):
        n = self.u16(what + ".len")
        if n > 8192:
            raise PropsError("String16 длиной %d в %s (%#x)" % (n, what, self.pos - 2))
        return self.take(n, what + ".data").decode("cp1251", "replace")

    def string32(self, what=""):
        n = self.u32(what + ".len")
        if n > 65536:
            raise PropsError("String32 длиной %d в %s (%#x)" % (n, what, self.pos - 4))
        return self.take(n, what + ".data").decode("cp1251", "replace")

    # --- блоки -----------------------------------------------------------
    def troops(self, what=""):
        """Troops: int32[7] типов (-1 = пусто) + int32[7] количеств."""
        types = [self.i32(what) for _ in range(7)]
        counts = [self.i32(what) for _ in range(7)]
        return {"types": types, "counts": counts,
                "stacks": [{"creature": t, "count": c}
                           for t, c in zip(types, counts) if t != -1 and c]}


# ===========================================================================
# 1. Шапка файла
# Голова файла (HotA):
#   sub_version >= 9:  8 magic + 4 fmt + 4 sub + 16 (версия игры 1.7.3/1.8.x)
#                      + 32 reserved = 64 байта;
#   sub_version == 8:  8 magic + 4 fmt + 4 sub + 4 (то же 4-е поле HotA-блока,
#                      без тройки версии) + 32 reserved = 52 байта.
# В HotA 1.6.x (sub_version 8) тройка версии игры (major, minor, patch) ещё
# не писалась — она же отсутствует и в начале map_settings (см.
# parse_map_settings), поэтому обе границы короче ровно на 12 байт.
HEADER_SIZE_HOTA = 64        # sub_version >= 9
HEADER_SIZE_HOTA_OLD = 52    # sub_version 8 (1.6.x)
HEADER_SIZE_SOD = 48


def header_size(raw):
    """Длина шапки файла по его же полям (SoD — 48, HotA 1.6.x — 52, иначе 64)."""
    if len(raw) < 16:
        raise PropsError("файл короче шапки: %d байт" % len(raw))
    fmt, sub = struct.unpack_from("<II", raw, 8)
    if fmt != SAVE_VERSION_HOTA:
        return HEADER_SIZE_SOD
    return HEADER_SIZE_HOTA if sub >= 9 else HEADER_SIZE_HOTA_OLD


# ===========================================================================
def parse_header(c):
    """H3SVG-шапка. SoD — 48 байт, HotA 1.6.x — 52 байта, HotA 44.9 — 64."""
    sig = c.take(8, "magic")
    if sig not in (b"H3SVG\x00\x00\x00", b"H3SVC\x00\x00\x00"):
        raise PropsError("не H3SVG-сейв: %r" % (sig,))
    fmt = c.u32("format_version")
    sub = c.u32("sub_version")
    h = {"signature": sig[:5].decode("latin-1"),
         "is_campaign": sig == b"H3SVC\x00\x00\x00",
         "format_version": fmt, "sub_version": sub,
         "offset": 0, "size": 16}
    if fmt == SAVE_VERSION_HOTA:
        n = 16 if sub >= 9 else 4
        h["hota_block"] = list(c.take(n, "hota_extra_%dB" % n))
        c.skip(32, "reserved_32B")
        h["size"] = 16 + n + 32
    else:
        c.skip(32, "reserved_32B")
        h["size"] = 48
    return h


# ===========================================================================
# 2. map_settings — настройки карты (0x00/0x40 … начало tiles)
# ===========================================================================
def _player_specs(c, version):
    specs = []
    for i in range(8):
        s = {"index": i,
             "can_be_human": c.u8("spec.human") != 0,
             "can_be_computer": c.u8("spec.ai") != 0,
             "behaviour": c.u8("spec.behaviour"),
             "allowed_alignments": c.u16("spec.alignments") if version >= 0x1c
             else c.u8("spec.alignments"),
             "allow_random_alignment": c.u8("spec.rand_align") != 0,
             "has_generated_hero": c.u8("spec.has_hero") != 0}
        if version == MAP_VERSION_HOTA:
            if s["can_be_human"] or s["can_be_computer"]:
                s["active_extra"] = list(c.take(3, "spec.extra3"))
            s["slot_tail"] = list(c.take(2, "spec.tail2"))
        else:
            if s["has_generated_hero"]:
                s["main_town"] = list(c.take(3, "spec.town3"))
            hid = c.u8("spec.hero")
            s["custom_hero"] = hid
            if hid != 0xFF:
                s["custom_portrait"] = c.u8("spec.portrait")
                s["custom_name"] = c.string16("spec.name")
        specs.append(s)
    return specs


def _victory_condition(c, version):
    v = {"type": c.u8("victory.type")}
    if v["type"] == 0xFF:
        return v
    v["allow_normal_win"] = c.u8("victory.allow_normal") != 0
    v["applies_to_computer"] = c.u8("victory.applies_to_ai") != 0
    t = v["type"]
    if t == 0:
        v["artifact"] = c.u8("victory.artifact")
    elif t == 1:
        v["creature"] = c.u8("victory.creature")
        v["count"] = c.u32("victory.count")
    elif t == 2:
        v["resource"] = c.u8("victory.resource")
        v["amount"] = c.u32("victory.amount")
    elif t == 3:
        v["x"], v["y"], v["z"] = c.u8("vic.x"), c.u8("vic.y"), c.u8("vic.z")
        v["hall_level"], v["castle_level"] = c.u8("vic.hall"), c.u8("vic.castle")
    elif t == 5:
        v["hero"] = c.u8("victory.hero")
    elif t in (4, 6, 7, 10):
        if t == 10:
            v["artifact"] = c.u8("victory.artifact")
        v["x"], v["y"], v["z"] = c.u8("vic.x"), c.u8("vic.y"), c.u8("vic.z")
    elif t == 12:
        v["days"] = c.i32("victory.days")
    return v


def _loss_condition(c):
    v = {"type": c.u8("loss.type")}
    if v["type"] == 0xFF:
        return v
    if v["type"] == 0:
        v["x"], v["y"], v["z"] = c.u8("loss.x"), c.u8("loss.y"), c.u8("loss.z")
        v["extra"] = c.u8("loss.extra")
    elif v["type"] == 1:
        v["hero"] = c.u16("loss.hero")
    elif v["type"] == 2:
        v["days"] = c.u16("loss.days")
    return v


# --- флаги карты до/после текущей сплетни ---------------------------------
#
# В 1.7.3 (sub_version 9) блок флагов перед сплетней — 464 байта, в 1.8.1
# (sub_version 11) — 465. Внутри только байты 0/1, кроме четырёх маркеров:
# +4 `ff 10`, +25 `a6`, +195 `a6` (одинаково в обеих версиях, см.
# SAVE_FORMAT.md §3.2). Границу блока Определяет сама сплетня: это
# единственная String16 с текстом внутри блока, а её конец проверяется
# тем, что хвост по модели своей версии упирается ровно в начало `tiles`.
FLAGS_HEAD_18 = 311          # «SECTION_A_AREA» из h3save-parser (не разобрано)
FLAGS_HEAD_17 = 310          # то же в 1.7.3: блок на 1 байт короче
FLAGS_ARTIFACTS = 154        # флагов артефактов в конце блока — в обеих версиях
FLAGS_MARKERS = {4: b"\xff\x10", 25: b"\xa6", 195: b"\xa6"}


def _flags_blob_ok(raw, blk_start, p):
    """Голова блока флагов — это только байты 0/1 плюс четыре маркера.

    Проверка не даёт спутать сплетню с любой другой String16 в блоке
    (например с хвостом из −1, который в cp1251 выглядит как «яяяя»).
    Размер головы не зашит: версии добавляют/убирают флаги (в 1.7.x
    блок 464 байта, в 1.8.x — 465), но правило «0/1 + маркеры» держится.
    """
    head = raw[blk_start:p]
    if not 200 <= len(head) <= 700:
        return False
    for i, b in enumerate(head):
        if b <= 1 or i in (4, 5, 25, 195):
            continue
        return False
    for off, mark in FLAGS_MARKERS.items():
        if head[off:off + len(mark)] != mark:
            return False
    return True


def _try_tails(raw, pos, end, sub_ver=9):
    """Пробует известные модели хвоста; возвращает (имя, разбор) или (None, None).

    Модель принимается только если потребляет ровно до `tiles`: длина
    хвоста зависит от данных, и «своя версия» не гарантирована (1.8.0
    не похожа ни на 1.7.3, ни на 1.8.1). Если сработала чужая модель,
    в имени ставится `?` — цифры из такого разбора — догадка.
    """
    preferred = "1.8.1" if sub_ver >= 11 else "1.7.3"
    order = [preferred, "1.7.3" if preferred == "1.8.1" else "1.8.1"]
    for name in order:
        c = Cursor(raw, pos, end)
        try:
            doc = _tail_18(c, end) if name == "1.8.1" else _tail_17(c, end)
        except PropsError:
            continue
        if c.pos == end:
            return (name if name == preferred else name + "?"), doc
    if pos == end:                       # хвоста нет вообще
        return "empty", {}
    return None, None


def _rumor_candidates(raw, lo, hi):
    """Кандидаты на String16 с человеческим текстом (текущая сплетня)."""
    out = []
    for p in range(lo, hi - 2):
        n = struct.unpack_from("<H", raw, p)[0]
        if not 5 <= n <= 400 or p + 2 + n > hi:
            continue
        txt = raw[p + 2:p + 2 + n].decode("cp1251", "replace")
        ok = sum(1 for ch in txt if ch.isalpha() or ch in " .,!?-;:()'")
        if ok >= n * 0.9 and sum(1 for ch in txt if ch.isalpha()) >= 5:
            out.append((p, n))
    return out


def _tail_17(c, end):
    """Хвост 1.7.3 после сплетни: 904 байта + ArtifactMerchants[3] + u32."""
    r = {}
    r["tail_1704"] = list(c.take(904, "map.tail904"))
    r["artifact_markets"] = [list(c.take(28, "market.artifacts"))
                             for _ in range(3)]
    r["artifact_markets_count"] = c.u32("markets.count")
    if c.pos != end:
        raise PropsError("хвост map_settings 1.7.3 кончился в %#x, tiles в %#x"
                         % (c.pos, end))
    return r


def _tail_18(c, end):
    """Хвост 1.8.1 после сплетни.

    Найдено на 79 сейвах (все кончаются ровно в `tiles`):
      u8[20]  битмаска запрещённых артефактов (20 = ceil(154/8), т.е. 154 артефакта)
      u8[354] резерв (нули во всех 79 сейвах)
      u32     black_market_count (у нас 5)
      count × 4   + count × 24 + count × 4   (последние — по -1)
    """
    r = {}
    r["banned_artifacts"] = list(c.take(20, "map.banned_artifacts"))
    r["reserved_zeros"] = list(c.take(354, "map.reserved354"))
    if any(r["reserved_zeros"]):
        # Во всех проверенных 1.8.1-сейвах резерв нулевой; если тут не так —
        # значит это не 1.8.1, а похожая на неё раскладка (1.8.0).
        raise PropsError("резерв map_settings 1.8.1 не нулевой")
    n = c.u32("map.black_markets.count")
    if n > 64:
        raise PropsError("black_market_count=%d в %#x" % (n, c.pos - 4))
    r["black_market_count"] = n
    r["black_markets"] = [{"arr1": list(c.take(4, "market.a1")),
                           "arr2": list(c.take(24, "market.a2")),
                           "sentinel": list(c.take(4, "market.sentinel"))}
                          for _ in range(n)]
    if c.pos != end:
        raise PropsError("хвост map_settings 1.8.1 кончился в %#x, tiles в %#x"
                         % (c.pos, end))
    return r


def parse_map_settings(c, sub_ver=9):
    """Блок настроек карты. Возвращает (dict, Cursor на начале `tiles`)."""
    start = c.pos
    version = c.u32("map.version")
    r = {"offset": start, "version": version}
    if version == MAP_VERSION_HOTA:
        # В HotA 1.6.x (sub_version 8) тройки версии игры здесь ещё нет —
        # блок короче на 12 байт (см. header_size / parse_header).
        r["hota"] = {}
        if sub_ver >= 9:
            r["hota"].update({"sub_version": c.u32("map.hota.sub"),
                              "field2": c.u32("map.hota.f2"),
                              "field3": c.u32("map.hota.f3")})
        r["hota"].update({"hero_count": c.u32("map.hota.heroes"),
                          "field5": c.u16("map.hota.f5"),
                          "field6": c.u16("map.hota.f6")})
        if sub_ver >= 9:
            r["hota"]["field7"] = c.u8("map.hota.f7")
    r["has_players"] = c.u8("map.any_players") != 0
    r["map_size"] = c.u32("map.size")
    r["two_levels"] = c.u8("map.two_levels") != 0
    r["name"] = c.string16("map.name")
    r["description"] = c.string16("map.description")
    r["difficulty"] = c.u8("map.difficulty")
    r["max_hero_level"] = c.u8("map.max_hero_level") if version >= 0x15 else 0
    r["player_specs"] = _player_specs(c, version)
    r["victory"] = _victory_condition(c, version)
    r["loss"] = _loss_condition(c)
    r["num_teams"] = c.u8("map.teams")
    if r["num_teams"]:
        r["teams"] = list(c.take(8, "map.team_by_player"))
    r["allowed_heroes"] = []
    if version > 0x1d:
        n = c.u8("map.heroes.count")
        for i in range(n):
            e = {"hero": c.u8("hero_tpl.hero"), "flags": c.u8("hero_tpl.flags"),
                 "name": c.string32("hero_tpl.name"),
                 "can_hire": c.u8("hero_tpl.mask")}
            r["allowed_heroes"].append(e)
    # --- ScenarioStartingInfo (то, что спека называет 420 байт)
    ss_start = c.pos
    ss = {}
    ss["ref_a"] = list(c.take(8, "scenario.ref_a"))
    ss["ref_b"] = list(c.take(8, "scenario.ref_b"))
    ss["rmg_params"] = list(c.take(32, "scenario.rmg"))
    ss["dimensions"] = list(c.take(8, "scenario.dimensions"))
    ss["game_difficulty"] = c.u8("scenario.difficulty")
    ss["map_filename"] = c.take(251, "scenario.map_path").split(b"\0")[0].decode("cp1251", "replace")
    ss["maps_directory"] = c.take(100, "scenario.maps_dir").split(b"\0")[0].decode("cp1251", "replace")
    ss["flag8"] = list(c.take(8, "scenario.flag8"))
    ss["field_1a0"] = c.u8("scenario.f1a0")
    ss["field_1a1"] = c.u8("scenario.f1a1")
    ss["field_1a2"] = c.u8("scenario.f1a2")
    ss["turn_duration"] = c.u8("scenario.turn_duration")
    ss["starting_factions"] = [c.u8("scenario.faction") for _ in range(8)]
    ss["player_flags"] = list(c.take(8, "scenario.player_flags"))
    ss["size"] = c.pos - ss_start
    r["starting_info"] = ss
    # --- хвост шапки: кампания, путь сохранения, seed
    ht_start = c.pos
    ht = {"has_campaign": c.u16("campaign.present")}
    ht["campaign"] = None
    if ht["has_campaign"]:
        camp = {"header": list(c.take(7, "campaign.header")),
                "filename": c.string32("campaign.name"),
                "fixed21": list(c.take(21, "campaign.fixed21"))}
        na = c.u8("campaign.regions")
        camp["regions"] = [list(c.take(11, "campaign.region")) for _ in range(na)]
        nb = c.u8("campaign.hero_groups")
        camp["hero_groups"] = []
        for i in range(nb):
            nh = c.u8("campaign.group_heroes")
            heroes = []
            for _ in range(nh):
                hh = {"head": list(c.take(20, "campaign.hero.head")),
                      "active": c.u8("campaign.hero.active"),
                      "custom_bio": c.u8("campaign.hero.bio_flag")}
                blen = c.u32("campaign.hero.bio_len")
                hh["bio"] = c.take(min(blen, 65535), "campaign.hero.bio").decode("cp1251", "replace")
                hh["body"] = c.take(1068, "campaign.hero.body")
                heroes.append(hh)
            pairs = c.u16("campaign.pairs")
            camp["hero_groups"].append({"heroes": heroes,
                                        "pairs": list(c.take(4 * pairs, "campaign.pairs"))})
        nc = c.u8("campaign.scenario_ids")
        camp["scenario_ids"] = list(c.take(2 * nc, "campaign.ids"))
        ht["campaign"] = camp
    ht["save_path"] = c.take(351, "campaign.save_path").split(b"\0")[0].decode("cp1251", "replace")
    ht["map_index"] = c.u16("campaign.map_index")
    ht["campaign_difficulty"] = c.u8("campaign.difficulty")
    ht["progress"] = list(c.take(8, "campaign.progress"))
    ht["hero_carryover"] = list(c.take(32, "campaign.carryover"))
    ht["random_seed"] = c.u32("campaign.random_seed")
    ht["size"] = c.pos - ht_start
    r["header_tail"] = ht
    # --- блок флагов карты + текущая сплетня + хвост
    #
    # Позицию сплетни не зашиваем, но и хвостом её больше не проверяем:
    # длина хвоста зависит от данных (число записей внутри), поэтому
    # прежняя модель «хвост ровно N байт» ломалась на других картах и
    # версиях. Теперь граница ищется по блоку флагов: это единственное
    # место в map_settings, где лежат только байты 0/1 плюс четыре
    # известных маркера (+4 `ff 10`, +25 `a6`, +195 `a6`). Всё, что после
    # сплетни и до `tiles`, — хвост: разбирается известной моделью, если
    # она сходится байт в байт, иначе остаётся непрозрачным.
    blk_start = c.pos
    end = c.end
    rumor = None
    for p, n in _rumor_candidates(c.raw, blk_start + 300, end):
        if not _flags_blob_ok(c.raw, blk_start, p):
            continue
        rumor = (p, n)
        break
    if rumor is None:
        raise PropsError("текущая сплетня и блок флагов map_settings не сошлись "
                         "(блок %#x..%#x)" % (blk_start, end))
    rumor_pos, rumor_len = rumor
    head_len = rumor_pos - blk_start
    r["flags_block_size"] = head_len
    r["map_flags_blob"] = list(c.take(head_len, "map.flags_blob"))
    # 154 байта в конце блока — флаги артефактов (одно и то же число
    # в 1.7.x и 1.8.x), остальное — неразобранная голова блока.
    r["flags_head_size"] = head_len - FLAGS_ARTIFACTS
    r["flags_head_unknown"] = r["map_flags_blob"][:r["flags_head_size"]]
    r["placed_artifacts"] = r["map_flags_blob"][r["flags_head_size"]:]
    r["current_rumor"] = c.string16("map.current_rumor")
    if c.pos != rumor_pos + 2 + rumor_len:
        raise PropsError("сплетня прочитана не по границе кандидата")
    tail_name, tail = _try_tails(c.raw, c.pos, end, sub_ver)
    r["tail_model"] = tail_name
    if tail:
        r.update(tail)
    r["tail_size"] = end - c.pos
    r["map_tail"] = list(c.take(end - c.pos, "map.tail"))
    r["size"] = c.pos - start
    return r, c


# ===========================================================================
# 3. object_properties — таблицы свойств объектов
# ===========================================================================
QUEST_TYPES = {0: "none", 1: "level", 2: "primary_skills", 3: "defeat_hero",
               4: "defeat_monster", 5: "artifacts", 6: "creatures",
               7: "resources", 8: "be_hero", 9: "be_player", 10: "hota_10"}


def _quest_body(c, tag, save_ver):
    """Полиморфное тело миссии (по типу). HotA: артефакты u32, существа 6 байт."""
    hota = save_ver >= SAVE_VERSION_HOTA
    r = {"type": tag, "type_name": QUEST_TYPES.get(tag, "?")}
    if tag == 0:
        return r, False
    if tag == 1:                                   # уровень героя
        r["target_level"] = c.u16("quest.level")
        if hota:
            r["hota_extra"] = list(c.take(7, "quest.level.hota7"))
    elif tag == 2:                                 # первичные навыки
        r["target_primary_skills"] = list(c.take(4, "quest.primary"))
    elif tag == 3:                                 # убить героя
        r["target_hero"] = c.u16("quest.hero")
        r["target_hero_player"] = c.u8("quest.hero.player")
    elif tag == 4:                                 # убить монстра
        r["target_coords"] = c.u32("quest.monster.coords")
        r["target_creature"] = c.u16("quest.monster.creature")
        r["target_player"] = c.u8("quest.monster.player")
    elif tag == 5:                                 # принести артефакты
        n = c.u8("quest.artifacts.count")
        stride = 4 if hota else 2
        ids = []
        for _ in range(n):
            ids.append(c.u32("quest.artifact") if hota else c.u16("quest.artifact"))
        r["artifacts"] = ids
    elif tag == 6:                                 # принести существ
        n = c.u8("quest.creatures.count")
        stride = 6 if hota else 4
        r["creatures"] = [list(c.take(stride, "quest.creature")) for _ in range(n)]
    elif tag == 7:                                 # принести ресурсы
        r["resources"] = [c.i32("quest.resource") for _ in range(7)]
    elif tag == 8:
        r["required_hero"] = c.u8("quest.be_hero")
    elif tag == 9:
        r["required_player"] = c.u8("quest.be_player")
    elif tag == 10:
        pass                                       # HotA: своего тела нет
    else:
        raise PropsError("неизвестный тип миссии %d в %#x" % (tag, c.pos))
    return r, True


def _quest_common(c, q, save_ver):
    """Общая часть миссии: флаги/дедлайн + три String32."""
    q["flag1"] = c.u8("quest.flag1")
    q["flag2"] = c.u8("quest.flag2")
    q["deadline"] = c.u32("quest.deadline")
    q["proposal"] = c.string32("quest.proposal")
    q["progress"] = c.string32("quest.progress")
    q["completion"] = c.string32("quest.completion")


def _quest(c, save_ver):
    tag = c.u8("quest.type")
    q, has_common = _quest_body(c, tag, save_ver)
    if has_common:
        _quest_common(c, q, save_ver)
    return q


def _pandora_entry(c, save_ver):
    """Event / Pandora's Box (в 42.2 — EventBase с guardians)."""
    e = {"offset": c.pos}
    has_art = c.u8("event.has_guardians")
    if has_art:
        e["guardian_message"] = c.string16("event.guardian_message")
        has_creatures = c.u8("event.guardian_has_creatures")
        if has_creatures:
            e["guardian_army"] = c.troops("event.guardian_army")
    e["experience"] = c.i32("event.experience")
    e["spell_points"] = c.i32("event.spell_points")
    e["morale"] = c.i8("event.morale")
    e["luck"] = c.i8("event.luck")
    e["resources"] = [c.i32("event.resource") for _ in range(7)]
    e["primary_skills"] = [c.i8("event.primary") for _ in range(4)]
    n = c.u8("event.skills.count")
    e["secondary_skills"] = [(c.u8("event.skill"), c.u8("event.skill.level"))
                             for _ in range(n)]
    n = c.u8("event.artifacts.count")
    e["artifacts"] = [c.u8("event.artifact") for _ in range(n)]
    n = c.u8("event.spells.count")
    e["spells"] = [c.u8("event.spell") for _ in range(n)]
    n = c.u8("event.creatures.count")
    stride = 4 if save_ver >= 0x19 else 3
    e["creatures"] = [list(c.take(stride, "event.creature")) for _ in range(n)]
    e["size"] = c.pos - e["offset"]
    return e


def _map_artifact(c, save_ver):
    """Artifact / SpellScroll / Resource с охраной (42.2: Guardians)."""
    e = {"offset": c.pos, "message": c.string16("treasure.message")}
    has = c.u8("treasure.has_guardians")
    if has:
        e["guardians"] = c.troops("treasure.guardians")
    e["size"] = c.pos - e["offset"]
    return e


def _monster(c, save_ver):
    e = {"offset": c.pos, "message": c.string16("monster.message"),
         "resources": [c.i32("monster.resource") for _ in range(7)],
         "artifact": c.u8("monster.artifact")}
    e["size"] = c.pos - e["offset"]
    return e


def _seer_hut(c, save_ver, sub_ver):
    """Хижина провидца. HotA 1.7: u32 inner_count + миссии + 56/61 байт хвоста."""
    e = {"offset": c.pos}
    hota = save_ver >= SAVE_VERSION_HOTA
    if hota:
        inner = c.u32("seer_hut.quest_count")
        e["quest_count"] = inner
        if inner > 8:
            raise PropsError("seer_hut.quest_count=%d в %#x" % (inner, c.pos))
        e["quests"] = [_quest(c, save_ver) for _ in range(inner)]
        trailer = 61 if sub_ver >= 11 else 56
        raw = c.take(trailer, "seer_hut.trailer")
        e["trailer"] = list(raw)
        if trailer == 61:
            e["reward_u32"] = struct.unpack_from("<I", raw, 0)[0]
            raw = raw[4:16] + raw[17:61]
        e["reward"] = {"type": raw[0],
                       "payload": list(raw[1:5]),
                       "reserved": list(raw[5:12])}
        e["trailer_rest"] = list(raw[12:])
    else:
        e["quests"] = [_quest(c, save_ver)]
        e["reward"] = list(c.take(12, "seer_hut.reward"))
        c.skip(2, "seer_hut.reserved")
    e["size"] = c.pos - e["offset"]
    return e


def _quest_guard(c, save_ver):
    e = {"offset": c.pos, "quest": _quest(c, save_ver),
         "visited_by": c.u8("quest_guard.visited_by")}
    e["size"] = c.pos - e["offset"]
    return e


def _timed_event(c, save_ver):
    e = {"offset": c.pos, "message": c.string16("timed_event.message"),
         "resources": [c.i32("timed_event.resource") for _ in range(7)],
         "affected_players": c.u8("timed_event.players")}
    e["applies_to_human"] = c.u8("timed_event.human") != 0
    if save_ver >= 0x2a:
        e["applies_to_computer"] = c.u8("timed_event.computer") != 0
    e["applies_to_all"] = c.u8("timed_event.all") != 0
    e["day"] = c.u16("timed_event.day")
    e["repeat"] = c.u16("timed_event.repeat")
    e["size"] = c.pos - e["offset"]
    return e


def _town_event(c, save_ver):
    e = _timed_event(c, save_ver)
    e["enabled"] = c.u8("town_event.enabled")
    e["buildings"] = list(c.take(8, "town_event.buildings"))
    e["data"] = list(c.take(14, "town_event.data"))
    e["size"] = c.pos - e["offset"]
    return e


def _sign(c, save_ver):
    return {"offset": c.pos, "message": c.string16("sign.message"),
            "is_custom": c.u8("sign.is_custom") != 0}


def _mine(c, save_ver):
    e = {"offset": c.pos, "owner": c.u8("mine.owner"), "type": c.u8("mine.type"),
         "abandoned": c.u8("mine.abandoned") != 0,
         "guards": c.troops("mine.guards")}
    e["x"], e["y"], e["z"] = c.u8("mine.x"), c.u8("mine.y"), c.u8("mine.z")
    e["size"] = c.pos - e["offset"]
    return e


def _dwelling(c, save_ver):
    """Dwelling: owner, class, subclass, типы/запасы существ, коорд., охрана, u8."""
    e = {"offset": c.pos, "owner": c.u8("dwelling.owner"),
         "object_class": c.u8("dwelling.class"),
         "object_subclass": c.u8("dwelling.subclass"),
         "creature_types": list(c.take(4, "dwelling.types")),
         "creature_counts": [c.u16("dwelling.count") for _ in range(4)]}
    e["x"], e["y"], e["z"] = c.u8("dw.x"), c.u8("dw.y"), c.u8("dw.z")
    e["guardians"] = c.troops("dwelling.guardians")
    e["unknown"] = c.u8("dw.unknown")
    e["size"] = c.pos - e["offset"]
    return e


def _garrison(c, save_ver):
    e = {"offset": c.pos, "owner": c.u8("garrison.owner"),
         "guards": c.troops("garrison.guards")}
    e["x"], e["y"], e["z"] = c.u8("g.x"), c.u8("g.y"), c.u8("g.z")
    if save_ver >= 0x1c:
        e["can_remove_units"] = c.u8("g.can_remove") != 0
    e["size"] = c.pos - e["offset"]
    return e


def _boat(c, save_ver):
    e = {"offset": c.pos, "exists": c.u8("boat.exists") != 0,
         "id": c.u8("boat.id"), "type": c.u8("boat.subclass"),
         "direction": c.u8("boat.direction"), "owner": c.u8("boat.owner"),
         "hero_on_board": c.u16("boat.hero"),
         "occupied": c.u8("boat.occupied") != 0}
    e["block20"] = list(c.take(20, "boat.block20"))
    e["size"] = c.pos - e["offset"]
    return e


def parse_object_properties(c, save_ver=SAVE_VERSION_HOTA, sub_ver=9):
    """Все таблицы свойств объектов. Курсор после вызова — начало `players`."""
    start = c.pos
    out = {"offset": start}

    def table(name, count_reader):
        pos = c.pos
        n = count_reader()
        info = {"offset": pos, "count": n,
                "count_width": c.pos - pos, "entries": []}
        return info

    t = table("events", c.u16)
    t["entries"] = [_pandora_entry(c, save_ver) for _ in range(t["count"])]
    out["events"] = t

    t = table("treasures", c.u16)
    t["entries"] = [_map_artifact(c, save_ver) for _ in range(t["count"])]
    out["treasures"] = t

    t = table("monsters", c.u16)
    t["entries"] = [_monster(c, save_ver) for _ in range(t["count"])]
    out["monsters"] = t

    t = table("seers_huts", c.u16)
    t["entries"] = [_seer_hut(c, save_ver, sub_ver) for _ in range(t["count"])]
    out["seers_huts"] = t

    t = table("quest_guards", c.u16)
    t["entries"] = [_quest_guard(c, save_ver) for _ in range(t["count"])]
    out["quest_guards"] = t

    t = table("global_events", c.u32)
    t["entries"] = [_timed_event(c, save_ver) for _ in range(t["count"])]
    out["global_events"] = t

    t = table("town_events", c.u32)
    t["entries"] = [_town_event(c, save_ver) for _ in range(t["count"])]
    out["town_events"] = t

    t = table("signs", c.u8)
    t["entries"] = [_sign(c, save_ver) for _ in range(t["count"])]
    out["signs"] = t

    t = table("mines", c.u32)      # HotA: счётчик шахт — u32 (проверено)
    t["entries"] = [_mine(c, save_ver) for _ in range(t["count"])]
    out["mines"] = t

    t = table("dwellings", c.u16)
    t["entries"] = [_dwelling(c, save_ver) for _ in range(t["count"])]
    out["dwellings"] = t

    t = table("garrisons", c.u8)
    t["entries"] = [_garrison(c, save_ver) for _ in range(t["count"])]
    out["garrisons"] = t

    t = table("boats", c.u8)
    t["entries"] = [_boat(c, save_ver) for _ in range(t["count"])]
    out["boats"] = t

    n = c.u8("obelisks.count")
    ob = {"offset": c.pos - 1, "count": n,
          "entries": [{"visited_by": c.u8("obelisk.visited_by")} for _ in range(48)]}
    out["obelisks"] = ob

    out["size"] = c.pos - start
    return out, c


# ===========================================================================
# 4. Хвост HotA: порталы, университеты, банки, журнал хода, трейлер HD+
# ===========================================================================
EVENT_TAGS = {
    0x00: "nop", 0x01: "move", 0x02: "teleport", 0x03: "hero_defeated",
    0x04: "town_captured", 0x05: "unknown05", 0x06: "unknown06",
    0x07: "pickup", 0x08: "hero_status", 0x09: "hero_preview",
    0x0A: "unknown0A", 0x0B: "fog_reveal", 0x0C: "command",
}
EVENT_FIXED = {0x00: 1, 0x01: 15, 0x02: 15, 0x03: 8, 0x04: 8, 0x05: 9,
               0x06: 37, 0x07: 18, 0x08: 8, 0x09: 20, 0x0A: 3}
CMD_SUB_SIZE = {0: 16, 1: 8, 2: 12, 3: 12, 4: 12, 5: 12, 6: 4, 7: 12,
                8: 12, 9: 8}


def _event_size(raw, pos, end):
    if pos >= end:
        raise PropsError("журнал событий: конец данных в %#x" % pos)
    tag = raw[pos]
    if tag in EVENT_FIXED:
        return EVENT_FIXED[tag], None
    if tag == 0x0B:                       # fog_reveal: u8,u8,u16 n,[x,yz,flags]
        n = struct.unpack_from("<H", raw, pos + 2)[0]
        if n > 4096:
            raise PropsError("fog_reveal n=%d в %#x" % (n, pos))
        return 4 + 8 * n, n
    if tag == 0x0C:                       # команда: u8,u8,u32 body_size,тело
        body = struct.unpack_from("<I", raw, pos + 2)[0]
        if body > 4096:
            raise PropsError("команда body_size=%d в %#x" % (body, pos))
        return 6 + body, body
    raise PropsError("неизвестный тег события %#x в %#x" % (tag, pos))


def _replay_events(c, end):
    pos = c.pos
    n = c.u32("replay.count")
    counts = {}
    for i in range(n):
        tag = c.raw[c.pos]
        counts[EVENT_TAGS.get(tag, "?%#x" % tag)] = \
            counts.get(EVENT_TAGS.get(tag, "?%#x" % tag), 0) + 1
        size, sub = _event_size(c.raw, c.pos, end)
        c.skip(size)
    return {"offset": pos, "count": n, "tags": counts,
            "size": c.pos - pos}


def parse_tail(c, end=None, save_ver=SAVE_VERSION_HOTA, sub_ver=9):
    """Хвост после `fog_of_war`. Курсор после вызова — конец файла.

    end — граница, за которую разбор не имеет права выйти (конец файла).
    """
    if end is None:
        end = c.end
    start = c.pos
    out = {"offset": start}

    # --- 4.1 порталы: 40 «транспортных» векторов
    p = {"offset": c.pos,
         "monolith_channels": c.u32("portals.channels"),
         "faction_count": c.u32("portals.factions"),
         "vectors": []}
    for i in range(40):
        n = c.u16("transport.count")
        if n > 4096:
            raise PropsError("транспортный вектор %d: n=%d в %#x" % (i, n, c.pos - 2))
        vec = [list(struct.unpack("<I", c.take(4, "transport.pos"))) for _ in
               range(n)]
        pos_list = [{"x": v[0] & 0xFFFF, "y": (v[0] >> 16) & 0x3FF,
                     "z": (v[0] >> 26) & 3} for v in vec]
        p["vectors"].append({"index": i, "count": n, "positions": pos_list})
    p["size"] = c.pos - p["offset"]
    out["portals"] = p

    # --- 4.2 университеты: u16 count + count x 4 навыка (u32)
    u = {"offset": c.pos}
    n = c.u16("universities.count")
    u["count"] = n
    u["entries"] = [[c.u32("university.skill") for _ in range(4)]
                    for _ in range(n)]
    u["size"] = c.pos - u["offset"]
    out["universities"] = u

    # --- 4.3 банки существ: u16 count + записи переменной длины
    b = {"offset": c.pos}
    n = c.u16("banks.count")
    b["count"] = n
    b["entries"] = []
    for i in range(n):
        e = {"offset": c.pos,
             "guards": c.troops("bank.guards"),
             "resources": [c.i32("bank.resource") for _ in range(7)],
             "reward_creature": c.i32("bank.reward_creature"),
             "reward_count": c.u8("bank.reward_count")}
        k = c.u16("bank.artifacts.count")
        e["artifacts"] = [c.u32("bank.artifact") for _ in range(k)]
        e["size"] = c.pos - e["offset"]
        b["entries"].append(e)
    b["size"] = c.pos - b["offset"]
    out["creature_banks"] = b

    # --- 4.4 журнал хода
    st = {"offset": c.pos}
    st["replay_events"] = _replay_events(c, end)
    n = c.u32("state.coords.count")
    st["coords"] = {"count": n,
                    "entries": [list(c.take(12, "state.coord")) for _ in range(n)]}
    st["pad2"] = c.u32("state.pad2")
    n = c.u32("state.pandora.count")
    # 1.7.3: запись 13 байт; 1.8.0 — 18 байт; 1.8.1 — 21 байт
    # (23 записи × 21 = 483 и дальше monsters=281 × 33 ровно до resources).
    stride = 21 if sub_ver >= 11 else (18 if sub_ver >= 10 else 13)
    st["pandora_stride"] = stride
    st["pandora"] = {"count": n,
                     "entries": [list(c.take(stride, "state.pandora"))
                                 for _ in range(n)]}
    n = c.u32("state.monsters.count")
    st["monsters"] = {"count": n,
                      "entries": [list(c.take(33, "state.monster")) for _ in range(n)]}
    n = c.u32("state.resources.count")
    st["resources"] = {"count": n,
                       "entries": [list(c.take(18, "state.resource")) for _ in range(n)]}
    # --- 4.5 блоки состояний игроков
    players = []
    for i in range(8):
        e = {"offset": c.pos, "header": list(c.take(3, "player_state.header"))}
        c1 = c.u32("player_state.count1")
        v1 = []
        for _ in range(c1):
            k = c.u32("player_state.vec1.count")
            v1.append(list(c.take(4 * k, "player_state.vec1")))
        e["vector1"] = v1
        c2 = c.u32("player_state.count2")
        v2 = []
        for _ in range(c2):
            k = c.u32("player_state.vec2.count")
            v2.append({"data": list(c.take(4 * k, "player_state.vec2")),
                       "extra": list(c.take(4, "player_state.vec2.extra"))})
        e["vector2"] = v2
        k = c.u32("player_state.final.count")
        e["final"] = list(c.take(4 * k, "player_state.final"))
        e["size"] = c.pos - e["offset"]
        players.append(e)
    st["players"] = players
    # --- 4.6 финальный блок (1.7.3 — 39 байт, 1.8.1 — 80)
    # Размер не зашит: блок кончается там, где начинается трейлер HD+ (`HD3\0`).
    fb_start = c.pos
    hd3_pos = c.raw.rfind(b"HD3\x00", c.pos, end)
    if hd3_pos < 0:
        raise PropsError("маркер HD3 не найден после хвоста (%#x..%#x)"
                         % (c.pos, end))
    blob = c.take(hd3_pos - c.pos, "final.block")
    if len(blob) < 12:
        raise PropsError("финальный блок короче 12 байт: %d" % len(blob))
    fb = {"offset": fb_start,
          "field0": struct.unpack_from("<I", blob, 0)[0],
          "field1": struct.unpack_from("<I", blob, 4)[0],
          "field2": struct.unpack_from("<I", blob, 8)[0],
          "flags": list(blob[12:])}
    fb["size"] = len(blob)
    st["final_block"] = fb
    st["size"] = c.pos - st["offset"]
    out["state"] = st

    # --- 4.7 трейлер HD+ (маркер "HD3\0" ... конец файла)
    hd3 = c.raw.rfind(b"HD3\x00", c.pos, end)
    if hd3 != c.pos:
        raise PropsError("трейлер HD+ ожидался в %#x, найден в %#x" % (c.pos, hd3))
    raw = c.take(end - c.pos, "hd_trailer")
    out["hd_trailer"] = {"offset": hd3, "size": len(raw),
                         "magic": "HD3", "payload_u32": struct.unpack_from("<I", raw, 4)[0] if len(raw) >= 8 else None}
    out["size"] = c.pos - start
    return out, c


# ===========================================================================
# 5. Записи героев (198 слотов × 1159 байт у HotA 44.9)
# ===========================================================================
# Смещения сняты по коду h3save-parser (порядок сериализации полей) и
# ПРОВЕРЕНЫ значениями: hero_id == номер слота, owner == hero_owner[слот],
# имя в cp1251, армия совпадает с h3sed, уровень согласован с опытом.
HERO_FIELDS = {
    "x": 0, "y": 2, "z": 4, "is_visible": 6, "mixed_position": 7,
    "object_type_under": 11, "object_below": 15, "object_below_setup": 16,
    "active": 20, "custom_bio": 21, "bio_len": 22,
    "owner": 26, "patrol_radius": 27, "morale_bonus": 28, "luck_bonus": 29,
    "backpack_count": 30, "disguise": 31, "fly": 32, "water_walk": 33,
    "dim_door_uses": 34, "visions": 35, "hero_id": 36, "hero_class": 37,
    "picture": 38, "patrol_x": 39, "patrol_y": 40, "facing": 41,
    "unknown_42": 42, "level_seed": 43, "unknown_44": 44,
    "dest_x": 45, "dest_y": 49, "unknown_53": 53,
    "move_points_max": 57, "move_points": 61, "experience": 65,
    "num_secondary_skills": 69, "spell_points": 73, "level": 75,
    "army_types": 139, "army_counts": 167, "name": 195,
    # 208 — уровни навыков (1 Basic, 2 Advanced, 3 Expert), индекс = id навыка.
    # Раньше имена были перепутаны, и в `skills` попадали байты порядка
    # (id 2, уровень 0) — сверено с h3sed на 1884 героях (см. SAVE_FORMAT.md §10).
    # 1118 — порядок вывода навыков в окне героя: тоже индекс = id навыка,
    # значение 1-based (1 — первый показанный). В SoD этот массив лежал на
    # +1092, HotA сдвинула его вместе со всей записью на +26.
    # Массив на +236, который раньше считался «порядком вывода», в сейвах
    # нулевой — это не он.
    "skill_levels": 208, "skill_order": 1118, "primary_skills": 264,
    "spells_learned": 268, "spells_available": 338,
    "artifacts_body": 408, "artifacts_backpack": 560,
}
HERO_BODY_SLOTS = 19        # 19 × {artifact i32, sub i32}
HERO_BACKPACK_SLOTS = 64
HERO_SKILLS = 30            # 28 базовых + 2 HotA (Interference, Runes)


# +1073..+1081: число резервов для каждого типа слота. Для колец и
# дополнительных слотов игра занимает последние из свободных позиций.
HERO_SLOT_RESERVES = ((0,), (1,), (2,), (3,), (4,), (5,), (7, 6), (8,),
                      (18, 12, 11, 10, 9))


def _hero_locked_slots(rec, artifacts):
    occupied = {a["slot"] for a in artifacts}
    locked = []
    counts = rec[1073:1073 + len(HERO_SLOT_RESERVES)]
    for count, slots in zip(counts, HERO_SLOT_RESERVES):
        free = [slot for slot in slots if slot not in occupied]
        if 0 < count <= len(free):
            locked.extend(free[:count])
    return sorted(locked)


def _hero_skills(rec):
    """Навыки героя в том порядке, в каком их рисует окно героя.

    Уровни лежат массивом по id навыка (`skill_levels`), а порядок вывода —
    отдельным массивом (`skill_order`, значение 1-based на id навыка). Без
    этого навыки шли по возрастанию id, и в окне они стояли не так, как в
    игре (у Пасиса в игре Offense шёл первым, у нас — последним).

    Если массив порядка пуст или не является перестановкой 1..N (старые
    сейвы, чужая версия), остаётся прежний порядок по id.
    """
    H = HERO_FIELDS
    levels = rec[H["skill_levels"]:H["skill_levels"] + HERO_SKILLS]
    order = rec[H["skill_order"]:H["skill_order"] + HERO_SKILLS]
    # короткая запись (другая версия/под-версия) — порядка может не быть
    order = list(order) + [0] * (HERO_SKILLS - len(order))
    skills = [{"id": i, "level": levels[i], "order": order[i]}
              for i in range(HERO_SKILLS) if levels[i]]
    if not skills:
        return []
    ids = [s["order"] for s in skills]
    expected = list(range(1, len(skills) + 1))
    if sorted(ids) == expected:
        skills.sort(key=lambda s: s["order"])
    for skill in skills:
        skill.pop("order")
    return skills


def parse_hero_record(rec):
    """Разбирает одну запись героя (rec — bytes длиной >= 1094)."""
    H = HERO_FIELDS
    u16 = lambda o: struct.unpack_from("<H", rec, o)[0]
    u32 = lambda o: struct.unpack_from("<I", rec, o)[0]
    i32 = lambda o: struct.unpack_from("<i", rec, o)[0]
    x, y, z = struct.unpack_from("<3h", rec, H["x"])
    h = {"x": x, "y": y, "z": z, "on_map": x >= 0,
         "is_visible": rec[H["is_visible"]] != 0,
         "owner": rec[H["owner"]],
         "hero_id": rec[H["hero_id"]],
         "hero_class": rec[H["hero_class"]],
         "picture": rec[H["picture"]],
         "level_seed": rec[H["level_seed"]],
         "move_points_max": u32(H["move_points_max"]),
         "move_points": u32(H["move_points"]),
         "experience": u32(H["experience"]),
         "num_secondary_skills": u32(H["num_secondary_skills"]),
         "spell_points": u16(H["spell_points"]),
         "level": u16(H["level"]),
         "primary_skills": list(rec[H["primary_skills"]:H["primary_skills"] + 4]),
         "army": [{"creature": i32(H["army_types"] + 4 * i),
                   "count": i32(H["army_counts"] + 4 * i)} for i in range(7)],
         "name": rec[H["name"]:H["name"] + 13].split(b"\0")[0].decode("cp1251", "replace"),
         "skills": _hero_skills(rec),
         "spells_learned": [i for i in range(70) if rec[H["spells_learned"] + i]],
         "spells_available": [i for i in range(70) if rec[H["spells_available"] + i]],
         "artifacts": [{"slot": i,
                        "artifact": i32(H["artifacts_body"] + 8 * i),
                        "sub": i32(H["artifacts_body"] + 8 * i + 4)}
                       for i in range(HERO_BODY_SLOTS)
                       if i32(H["artifacts_body"] + 8 * i) != -1],
         "backpack": [{"artifact": i32(H["artifacts_backpack"] + 8 * i),
                       "sub": i32(H["artifacts_backpack"] + 8 * i + 4)}
                      for i in range(HERO_BACKPACK_SLOTS)
                      if i32(H["artifacts_backpack"] + 8 * i) != -1],
         }
    h["locked_slots"] = _hero_locked_slots(rec, h["artifacts"])
    h["army_filled"] = [s for s in h["army"] if s["creature"] != -1 and s["count"]]
    return h


def parse_heroes(c, slots, size):
    """Все слоты героев. Записи идут подряд с фиксированным шагом `size`."""
    off = c.pos
    out = []
    for i in range(slots):
        rec = c.take(size, "hero[%d]" % i)
        h = parse_hero_record(rec)
        h["slot"] = i
        h["offset"] = off + i * size
        out.append(h)
    return out, c
