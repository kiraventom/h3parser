#!/usr/bin/env python3
"""Проверка `tools/gm1map.py` на двух наборах сейвов (двух корпусах).

Запуск: python3 tools/test_gm1map.py            (~2 мин; код возврата 0 — всё PASS)
        python3 tools/test_gm1map.py old        только 1.7.3 (66 сейвов)
        python3 tools/test_gm1map.py new        только 1.8.1 (79 сейвов)

Корпуса:
  * **old** — HotA 1.7.3 (`sub_version` 9): 66 сейвов партии Jebus Outcast 8p,
    180×180, один уровень, 198 слотов героев, деревня 1 433 428…1 464 785 байт;
  * **new** — HotA 1.8.1 (`sub_version` 11): 79 сейвов партии Jebus Outcast
    [1 hero] L+U, 108×108, **два уровня**, 215 слотов героев, ~990 КБ.

Проверки (нумерованы одинаково для обоих корпусов, ожидания — из CORPUS):
  1. все сейвы разобраны без падений, < 3 c на сейв
  2. карта секций покрывает 100 % файла, дыр/нахлёстов/`unknown` нет
  3. дата в файле (game_tail) совпадает с именем сейва (месяц/неделя/день)
  4. террейн: cells значений 0..11, каждое трассируется до байта в секции tiles
  5. террейн одинаков во всех сейвах корпуса (карта не меняется)
  6. согласие с декором: барханы/кактусы/юкка на песке, трава на траве
  7. города: число из имени корпуса, есть объект-замок, стоят на суше
  8. герои: слотов из корпуса, целый размер записи, блок владельцев
  9. --diff двух дней объясняет разницу на уровне полей
 10. согласие с уже сданным gm1parse: те же шаблоны/объекты и та же маска
 11. «пятна» (map_settings / object_properties / хвост) упираются в стык
 11b. шахты и жилища стоят на своих объектах (>= 95 %)
 12. поля записи героя: hero_id/owner/опыт-уровень (+h3sed там, где он умеет)
 13. два уровня: cells = levels×size², уровни не смешиваются по террейну
 14. под-версия: страйд пандоры, хвост хижины, размер записи героя, флаги карты
 15. туман: 2 байта на клетку, второй байт — 0/1, первый — битмаска игроков
"""
import glob
import os
import struct
import subprocess
import sys
import tempfile
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gm1parse                                    # noqa: E402
import gm1map                                      # noqa: E402
import gm1props                                    # noqa: E402


def _env(name, default):
    return os.environ.get(name) or default


# Каталоги корпусов: по умолчанию — рабочие пути автора, но их можно
# переопределить окружением (GM1_SAVES_OLD / GM1_SAVES_NEW и *_COUNT).
REPO = os.path.dirname(HERE)
SAVES_OLD = _env("GM1_SAVES_OLD", os.path.join(REPO, "examples", "saves", "old"))
SAVES_NEW = _env("GM1_SAVES_NEW", os.path.join(REPO, "examples", "saves", "new"))
# Многопользовательские сейвы (.GM2) в репозиторий не кладутся: путь задаётся
# окружением (GM1_SAVES_GM2), а без него проверка 19 просто пропускается.
SAVES_GM2 = _env("GM1_SAVES_GM2", os.path.join(REPO, "examples", "saves", "gm2"))
# GM1_STRICT_CORPUS=1 — требовать полный корпус (66 / 79 сейвов).
# По умолчанию корпус берётся какой есть (например, примеры в examples/saves).
STRICT = _env("GM1_STRICT_CORPUS", "").lower() in ("1", "true", "yes")

CORPUS = {
    "old": {
        "label": "HotA 1.7.3",
        "dir": SAVES_OLD,
        "glob": os.path.join(SAVES_OLD, "*.GM1"),
        "count": int(_env("GM1_COUNT_OLD", 66)),
        "cells": 32400,
        "levels": 1,
        "slots": 198,
        "hero_size": 1159,
        "towns": 37,
        "sub_version": 9,
        "flags_block": 464,
        "pandora_stride": 13,
        "seer_trailer": 56,
        "final_block": 39,
        "diff": ("111", "323"),
        "h3sed": True,
        # уровни террейна: для одного уровня ограничений нет
        "terrain_levels": None,
    },
    "new": {
        "label": "HotA 1.8.1",
        "dir": SAVES_NEW,
        "glob": os.path.join(SAVES_NEW, "*.GM1"),
        "count": int(_env("GM1_COUNT_NEW", 79)),
        "cells": 23328,
        "levels": 2,
        "slots": 215,
        "hero_size": 1160,
        "towns": 21,
        "sub_version": 11,
        "flags_block": 465,
        "pandora_stride": 21,
        "seer_trailer": 61,
        "final_block": 80,
        "diff": ("111", "342"),
        "h3sed": False,
        # уровень 0 — наземный (dirt/sand/grass/lava), уровень 1 — подземный
        "terrain_levels": (frozenset({0, 1, 2, 7}), frozenset({6, 9})),
    },
}

FAILS = []


def check(name, ok, detail=""):
    print("%-5s %-62s %s" % ("PASS" if ok else "FAIL", name, detail))
    if not ok:
        FAILS.append(name)


def skip(name, detail=""):
    """Проверка, которой нет данных (не FAIL и не PASS)."""
    print("%-5s %-62s %s" % ("SKIP", name, detail))


def run_corpus(tag):
    cfg = CORPUS[tag]
    saves = sorted(glob.glob(cfg["glob"]))
    print("=== корпус %s: %s, %d сейвов" % (tag, cfg["label"], len(saves)))
    if not saves:
        check("[%s] 0. найдены сейвы" % tag, False, "пусто: %s" % cfg["glob"])
        return
    if len(saves) != cfg["count"] and STRICT:
        check("[%s] 0. найдены %d сейвов" % (tag, cfg["count"]), False,
              "найдено %d в %s" % (len(saves), cfg["dir"]))
        return
    check("[%s] 0. найдены сейвы" % tag, True,
          "%d файлов в %s%s"
          % (len(saves), cfg["dir"],
             "" if len(saves) == cfg["count"]
             else " (в полном корпусе %d)" % cfg["count"]))

    parsed = {}
    times = []
    errors = []
    for path in saves:
        name = os.path.basename(path)
        t = time.time()
        try:
            parsed[name] = gm1map.parse_save(path)
        except Exception as exc:                    # noqa: BLE001
            errors.append("%s: %s: %s" % (name, type(exc).__name__, exc))
            continue
        times.append(time.time() - t)
    times.sort()
    check("[%s] 1. все сейвы разобраны без падений" % tag, not errors,
          "" if errors else "медиана %.2f c, максимум %.2f c"
          % (times[len(times) // 2], times[-1]))
    for e in errors[:5]:
        print("      ", e)
    check("[%s] 1b. разбор быстрее 3 c на сейв" % tag,
          not times or times[-1] < 3.0,
          "максимум %.2f c" % (times[-1] if times else 0))
    if errors:
        return

    first = parsed[os.path.basename(saves[0])]

    # 2. покрытие
    bad = []
    for name, res in parsed.items():
        secs = sorted(res["sections"], key=lambda s: s["offset"])
        pos = 0
        for s in secs:
            if s["offset"] != pos or s["size"] <= 0:
                bad.append("%s: дыра/нахлёст у %s" % (name, s["name"]))
                break
            pos += s["size"]
        if pos != res["raw_size"]:
            bad.append("%s: сумма %d != %d" % (name, pos, res["raw_size"]))
        if any(s["name"] == "unknown" for s in secs):
            bad.append("%s: есть секция unknown" % name)
        if any(s["confidence"] == "low" for s in secs):
            bad.append("%s: есть секция с низкой уверенностью" % name)
    check("[%s] 2. карта секций покрывает 100 %% файла" % tag, not bad,
          "" if bad else "сумма размеров = размер файла, unknown = 0")
    for b in bad[:5]:
        print("      ", b)

    # 3. дата в файле == имя сейва
    bad = []
    for name, res in parsed.items():
        stem = os.path.splitext(name)[0]
        t = res["turn"]
        if stem != "%d%d%d" % (t["month"], t["week"], t["day"]):
            bad.append("%s: в файле %d/%d/%d"
                       % (stem, t["month"], t["week"], t["day"]))
    check("[%s] 3. дата из game_tail совпадает с именем сейва" % tag, not bad,
          "" if bad else "%d/%d" % (len(parsed), cfg["count"]))
    for b in bad[:5]:
        print("      ", b)

    # 4. террейн из файла, с трассировкой до байта
    bad = []
    for name, res in parsed.items():
        terr = res["terrain"]
        offs = res["tiles"]["offsets"]
        if len(terr) != cfg["cells"] or len(offs) != cfg["cells"]:
            bad.append("%s: клеток %d" % (name, len(terr)))
            continue
        inv = [v for v in terr if v not in gm1map.TERRAIN_NAMES]
        if inv:
            bad.append("%s: значения вне 0..11: %s" % (name, sorted(set(inv))[:5]))
        tiles = [s for s in res["sections"] if s["name"] == "tiles"][0]
        if any(not (tiles["offset"] <= o < tiles["offset"] + tiles["size"])
               for o in offs):
            bad.append("%s: offset клетки вне секции tiles" % name)
        if any(res["raw"][o] != terr[i] for i, o in enumerate(offs[:5000])):
            bad.append("%s: значение не совпадает с байтом по offset" % name)
    check("[%s] 4. террейн: %d значений с трассировкой до offset" % (tag, cfg["cells"]),
          not bad, "" if bad else "значения и offset'ы согласованы")
    for b in bad[:5]:
        print("      ", b)

    # 5. террейн инвариантен между сейвами
    base = first["terrain"]
    worst = 1.0
    for name, res in parsed.items():
        same = sum(1 for i in range(len(base)) if base[i] == res["terrain"][i])
        worst = min(worst, same / len(base))
    check("[%s] 5. террейн одинаков во всех сейвах (>= 99.9 %%)" % tag,
          worst >= 0.999, "минимум %.4f %%" % (100 * worst))

    # 6. согласие с декором
    bad = []
    stat = {"sand": [0, 0], "grass": [0, 0]}
    for name, res in parsed.items():
        w = res["map_size"]
        terr = res["terrain"]
        names = [n.lower() for n in res["templates"]["names"]]
        for o in res["objects"]["list"]:
            if o["x"] >= w or o["y"] >= w:
                continue
            b = names[o["def"]].split(".")[0]
            cluster = o["z"] * w * w
            t = terr[cluster + o["y"] * w + o["x"]]
            if b.startswith(("avldun", "avcact", "avlyuc")):
                stat["sand"][0] += 1
                stat["sand"][1] += (t == 1)
                if t != 1 and len(bad) < 5:
                    bad.append("%s: %s на %s" % (name, b, gm1map.TERRAIN_NAMES.get(t)))
            elif b.startswith("avlxgr"):
                stat["grass"][0] += 1
                stat["grass"][1] += (t == 2)
                if t != 2 and len(bad) < 5:
                    bad.append("%s: %s на %s" % (name, b, gm1map.TERRAIN_NAMES.get(t)))
    ratio_s = stat["sand"][1] / stat["sand"][0]
    ratio_g = stat["grass"][1] / stat["grass"][0]
    check("[%s] 6. песочный декор на песке, травяной — на траве" % tag,
          ratio_s >= 0.99 and ratio_g >= 0.99,
          "песок %d/%d (%.2f %%), трава %d/%d (%.2f %%)"
          % (stat["sand"][1], stat["sand"][0], 100 * ratio_s,
             stat["grass"][1], stat["grass"][0], 100 * ratio_g))
    for b in bad[:5]:
        print("      ", b)

    # 7. города
    bad = []
    for name, res in parsed.items():
        w = res["map_size"]
        terr = res["terrain"]
        towns = res["towns"]["list"]
        if len(towns) != cfg["towns"]:
            bad.append("%s: городов %d" % (name, len(towns)))
        names = [n.lower() for n in res["templates"]["names"]]
        anchors = set()
        for o in res["objects"]["list"]:
            if names[o["def"]].startswith("avc"):
                anchors.add((o["x"] - 2, o["y"]))     # спрайт замка 3x3
                anchors.add((o["x"], o["y"]))
        for t in towns:
            if (t["x"], t["y"]) not in anchors:
                bad.append("%s: город %s(%d,%d) без объекта-замка"
                           % (name, t["name"], t["x"], t["y"]))
            idx = t["z"] * w * w + t["y"] * w + t["x"]
            if idx < len(terr) and terr[idx] in (8, 9):
                bad.append("%s: город %s стоит на %s"
                           % (name, t["name"], gm1map.TERRAIN_NAMES[terr[idx]]))
            if not t["name"]:
                bad.append("%s: пустое имя города" % name)
    check("[%s] 7. города: %d на сейв, есть объект-замок, стоят на суше"
          % (tag, cfg["towns"]), not bad,
          "" if bad else "%d сейвов x %d городов" % (len(parsed), cfg["towns"]))
    for b in bad[:5]:
        print("      ", b)

    # 8. герои
    bad = []
    for name, res in parsed.items():
        h = res["heroes"]
        if h["count"] != cfg["slots"]:
            bad.append("%s: слотов %d" % (name, h["count"]))
        if h["size"] != cfg["hero_size"]:
            bad.append("%s: размер записи %r" % (name, h["size"]))
        oo = res["owners_offset"]
        owners = res["raw"][oo:oo + h["count"]]
        if any(b not in gm1map.HERO_OWNER_ALLOWED for b in owners):
            bad.append("%s: в блоке владельцев посторонние байты" % name)
    check("[%s] 8. герои: %d слотов по %d байт, блок владельцев"
          % (tag, cfg["slots"], cfg["hero_size"]), not bad,
          "" if bad else "%d x %d байт" % (cfg["slots"], cfg["hero_size"]))
    for b in bad[:5]:
        print("      ", b)

    # 9. --diff двух дней
    a, b = cfg["diff"]
    pa = [p for p in saves if p.endswith("/%s.GM1" % a)][0]
    pb = [p for p in saves if p.endswith("/%s.GM1" % b)][0]
    out = subprocess.run([sys.executable, os.path.join(HERE, "gm1map.py"),
                          pa, "--diff", pb], capture_output=True, text=True)
    txt = out.stdout
    ok = (out.returncode == 0
          and "== terrain: %d клеток, расхождений 0" % cfg["cells"] in txt
          and "== object_templates" in txt
          and "== towns: %d -> %d" % (cfg["towns"], cfg["towns"]) in txt
          and "сменило деф:" in txt)
    check("[%s] 9. --diff объясняет разницу двух дней по полям" % tag, ok,
          "код %d, %d строк" % (out.returncode, len(txt.splitlines())))
    if not ok:
        print(txt[-800:])

    # 10. согласие с уже сданным gm1parse
    bad = []
    for name, res in parsed.items():
        raw = res["raw"]
        start, names, bodies, tend = gm1parse.find_def_table(raw)
        if (start - 4 != res["templates"]["offset"]
                or len(names) != res["templates"]["count"]):
            bad.append("%s: шаблоны расходятся" % name)
        ostart, objs = gm1parse.find_objects(raw, tend, len(names))
        if len(objs) != res["objects"]["count"]:
            bad.append("%s: объекты расходятся (%d vs %d)"
                       % (name, len(objs), res["objects"]["count"]))
        # gm1parse ищет только «регион мелких байт» (и без проверки хвоста),
        # поэтому сверяем регион, а не точное смещение: наш туман должен лежать
        # внутри одного из его регионов-кандидатов.
        cands = gm1parse.find_tile_state_candidates(raw, cfg["cells"])
        span = 2 * cfg["cells"]
        inside = any(i["region_start"] <= res["fog"]["offset"]
                     <= i["region_end"] - span for _, _, i in cands)
        if not inside:
            bad.append("%s: маска клеток вне регионов-кандидатов gm1parse" % name)
    check("[%s] 10. gm1parse и gm1map дают одни и те же якоря" % tag, not bad,
          "" if bad else "шаблоны, объекты и маска клеток совпадают")
    for b in bad[:5]:
        print("      ", b)

    # 11. «пятна» упираются ровно в следующий раздел
    bad = []
    for name, res in parsed.items():
        for key, nxt in (("map_settings", "tiles"),
                         ("object_properties", "players"),
                         ("tail", None)):
            doc = res[key]
            want = ([s for s in res["sections"] if s["name"] == nxt][0]["offset"]
                    if nxt else res["raw_size"])
            if doc["offset"] + doc["size"] != want:
                bad.append("%s: %s кончается в %#x, %s в %#x"
                           % (name, key, doc["offset"] + doc["size"],
                              nxt or "файл", want))
    op = first["object_properties"]
    check("[%s] 11. пятна: map_settings / object_properties / хвост в стык" % tag,
          not bad,
          "" if bad else "все %d сейвов; шахт %d, жилищ %d, банков %d"
          % (len(parsed), op["mines"]["count"], op["dwellings"]["count"],
             first["tail"]["creature_banks"]["count"]))
    for b in bad[:5]:
        print("      ", b)

    # 11b. шахты и жилища стоят на своих объектах
    bad = []
    mine_hits = dwell_hits = 0
    mines_total = dwell_total = 0
    for name, res in parsed.items():
        names = [n.lower() for n in res["templates"]["names"]]
        grid = {}
        for o in res["objects"]["list"]:
            grid.setdefault((o["x"], o["y"], o["z"]), []).append(names[o["def"]])
        for m in res["object_properties"]["mines"]["entries"]:
            mines_total += 1
            hit = any(n.startswith("avm")
                      for dx in range(-2, 3) for dy in range(-2, 3)
                      for n in grid.get((m["x"] + dx, m["y"] + dy, m["z"]), []))
            mine_hits += hit
        for d in res["object_properties"]["dwellings"]["entries"]:
            dwell_total += 1
            hit = any(n.startswith(("avg", "avx", "avh", "avw", "avn", "avc"))
                      for dx in range(-2, 3) for dy in range(-2, 3)
                      for n in grid.get((d["x"] + dx, d["y"] + dy, d["z"]), []))
            dwell_hits += hit
    check("[%s] 11b. шахты и жилища стоят на своих объектах (>= 95 %%)" % tag,
          mine_hits >= 0.95 * mines_total and dwell_hits >= 0.95 * dwell_total,
          "шахты %d/%d (%.1f %%), жилища %d/%d (%.1f %%)"
          % (mine_hits, mines_total, 100.0 * mine_hits / mines_total,
             dwell_hits, dwell_total, 100.0 * dwell_hits / dwell_total))
    for b in bad[:5]:
        print("      ", b)

    # 12. поля записи героя
    bad = []
    slots_checked = 0
    army_checked = 0
    exp_levels = {}
    exp_conflicts = 0
    for path in saves:
        name = os.path.basename(path)
        res = parsed[name]
        lst = res["heroes"]["list"]
        for slot, h in enumerate(lst):
            slots_checked += 1
            if h["hero_id"] != slot:
                bad.append("%s: слот %d, hero_id %d" % (name, slot, h["hero_id"]))
            if h["on_map"]:
                if not h["name"] or h["level"] < 1 or h["move_points_max"] <= 0:
                    bad.append("%s: слот %d герой на карте без имени/уровня/хода"
                               % (name, slot))
                if not (0 <= h["x"] < res["map_size"]) or not (0 <= h["y"] < res["map_size"]):
                    bad.append("%s: слот %d координаты (%d,%d) вне карты"
                               % (name, slot, h["x"], h["y"]))
                if h["owner"] not in gm1map.HERO_OWNER_ALLOWED:
                    bad.append("%s: слот %d owner %d" % (name, slot, h["owner"]))
                prev = exp_levels.get(h["experience"])
                if prev is not None and prev != h["level"]:
                    exp_conflicts += 1
                exp_levels[h["experience"]] = h["level"]
        if cfg["h3sed"]:
            heroes, err = gm1parse.parse_heroes(path)
            if err:
                bad.append("%s: h3sed: %s" % (name, err))
                continue
            by_coord = {(h["x"], h["y"], h["z"]): h for h in lst if h["on_map"]}
            for h in heroes:
                if not (h["on_map"] and h["name"]):
                    continue
                d = by_coord.get((h["x"], h["y"], h["z"]))
                if d is None:
                    bad.append("%s: герой (%d,%d) из h3sed не найден по координатам"
                               % (name, h["x"], h["y"]))
                    continue
                if [a["count"] for a in h["army"]] != [s["count"] for s in d["army_filled"]]:
                    bad.append("%s: армия %s расходится с h3sed" % (name, d["name"]))
                army_checked += 1
    check("[%s] 12. герои: hero_id/координаты/опыт-уровень%s"
          % (tag, " (+армия против h3sed)" if cfg["h3sed"] else ""),
          not bad and exp_conflicts == 0,
          "" if bad else "%d слотов, армий сверено %d, опыт→уровень без "
          "противоречий (%d значений)"
          % (slots_checked, army_checked, len(exp_levels)))
    for b in bad[:5]:
        print("      ", b)

    # 12b. навыки идут в том порядке, в каком их рисует окно героя:
    #      массив `skill_order` (+1118) — значение 1-based на id навыка.
    #      Раньше брался порядок по возрастанию id, и в окне навыки стояли
    #      не так, как в игре.
    bad = []
    order_checked = 0
    for name, res in parsed.items():
        off = gm1props.HERO_FIELDS["skill_order"]
        for h in res["heroes"]["list"]:
            rec = res["raw"][h["offset"]:h["offset"] + res["heroes"]["size"]]
            levels = rec[gm1props.HERO_FIELDS["skill_levels"]:][:gm1props.HERO_SKILLS]
            order = rec[off:off + gm1props.HERO_SKILLS]
            have = [i for i, lv in enumerate(levels) if lv]
            if len(have) < 2:
                continue
            if sorted(order[i] for i in have) != list(range(1, len(have) + 1)):
                bad.append("%s: слот %d — порядок навыков не перестановка"
                           % (name, h["slot"]))
                continue
            want = [i for _, i in sorted((order[i], i) for i in have)]
            if [s["id"] for s in h["skills"]] != want:
                bad.append("%s: слот %d — навыки %s вместо %s"
                           % (name, h["slot"],
                              [s["id"] for s in h["skills"]], want))
            order_checked += 1
    check("[%s] 12b. навыки идут в порядке окна героя (skill_order)" % tag,
          not bad, "" if bad else "героев с 2+ навыками: %d" % order_checked)
    for b in bad[:5]:
        print("      ", b)

    # 13. два уровня
    bad = []
    limits = cfg["terrain_levels"]
    for name, res in parsed.items():
        if res["levels"] != cfg["levels"]:
            bad.append("%s: уровней %d" % (name, res["levels"]))
            continue
        if res["cells"] != cfg["levels"] * res["map_size"] ** 2:
            bad.append("%s: клеток %d при size %d и %d уровнях"
                       % (name, res["cells"], res["map_size"], res["levels"]))
        if res["fog"]["count"] != res["cells"]:
            bad.append("%s: туман на %d клеток" % (name, res["fog"]["count"]))
        if limits:
            per = res["map_size"] ** 2
            for lvl in range(res["levels"]):
                chunk = set(res["terrain"][lvl * per:(lvl + 1) * per])
                if not chunk <= limits[lvl]:
                    bad.append("%s: уровень %d содержит террейн %s"
                               % (name, lvl, sorted(chunk - limits[lvl])))
        # записи Tile двух уровней не должны пересекаться по offset
        offs = res["tiles"]["offsets"]
        if offs != sorted(offs):
            bad.append("%s: записи Tile идут не подряд" % name)
    check("[%s] 13. два уровня: cells = levels×size², уровни не смешаны" % tag,
          not bad, "" if bad else "%d уровней, %d клеток"
          % (cfg["levels"], cfg["cells"]))
    for b in bad[:5]:
        print("      ", b)

    # 14. под-версия: страйды и размеры, которые меняются между 1.7.3 и 1.8.1
    bad = []
    for name, res in parsed.items():
        ms = res["map_settings"]
        st = res["tail"]["state"]
        if res["header_doc"]["sub_version"] != cfg["sub_version"]:
            bad.append("%s: sub_version %s"
                       % (name, res["header_doc"]["sub_version"]))
        if ms["flags_block_size"] != cfg["flags_block"]:
            bad.append("%s: блок флагов карты %d" % (name, ms["flags_block_size"]))
        if st["pandora_stride"] != cfg["pandora_stride"]:
            bad.append("%s: страйд пандоры %d" % (name, st["pandora_stride"]))
        if st["final_block"]["size"] != cfg["final_block"]:
            bad.append("%s: финальный блок %d" % (name, st["final_block"]["size"]))
        sh = res["object_properties"]["seers_huts"]["entries"]
        for e in sh:
            if len(e.get("trailer", [])) != cfg["seer_trailer"]:
                bad.append("%s: хвост хижины %d" % (name, len(e.get("trailer", []))))
        if res["heroes"]["size"] != cfg["hero_size"]:
            bad.append("%s: запись героя %d" % (name, res["heroes"]["size"]))
    check("[%s] 14. под-версия %d: страйды пандоры/хижины/героя и флаги карты"
          % (tag, cfg["sub_version"]), not bad,
          "" if bad else "пандоры %d, хвост хижины %d, герой %d, флаги %d"
          % (cfg["pandora_stride"], cfg["seer_trailer"], cfg["hero_size"],
             cfg["flags_block"]))
    for b in bad[:5]:
        print("      ", b)

    # 15b. записи игроков
    bad = []
    for name, res in parsed.items():
        for p in res["players"]["list"]:
            if p["color"] != p["index"]:
                bad.append("%s: у записи %d цвет %d"
                           % (name, p["index"], p["color"]))
            if p["num_heroes"] > 8 or len(p["towns"]) != p["num_towns"]:
                bad.append("%s: игрок %d: героев %d, городов %d != %d"
                           % (name, p["index"], p["num_heroes"],
                              len(p["towns"]), p["num_towns"]))
            if any(r < 0 for r in p["resources"]):
                bad.append("%s: игрок %d: отрицательные ресурсы %s"
                           % (name, p["index"], p["resources"]))
            if any(t >= cfg["towns"] for t in p["towns"]):
                bad.append("%s: игрок %d: id города вне карты"
                           % (name, p["index"]))
    check("[%s] 15b. записи игроков: цвет/герои/города/ресурсы" % tag, not bad,
          "" if bad else "8 записей на сейв, num_towns = длине списка городов")
    for b in bad[:5]:
        print("      ", b)

    # 15. туман
    bad = []
    for name, res in parsed.items():
        raw = res["raw"]
        off = res["fog"]["offset"]
        span = 2 * res["cells"]
        vis = raw[off:off + span:2]
        nb = raw[off + 1:off + span:2]
        if len(vis) != res["cells"] or len(nb) != res["cells"]:
            bad.append("%s: туман короткий" % name)
            continue
        if any(b not in (0, 1) for b in nb):
            bad.append("%s: второй байт тумана вне 0/1" % name)
        if max(vis) > 0xFF:
            bad.append("%s: видимость вне байта" % name)
    check("[%s] 15. туман: 2 байта на клетку, флаг монстра 0/1" % tag, not bad,
          "" if bad else "%d клеток x 2 байта, битмаска видимости %s"
          % (cfg["cells"], first["fog"]["info"].get("distinct")))
    for b in bad[:5]:
        print("      ", b)

    # 15d. состояние объектов (что ещё стоит), данные героя/города
    bad = []
    timeline = []
    for name, res in parsed.items():
        objects = res["objects"]["list"]
        count = res["objects"]["count"]
        types = res["templates"]["types"]
        subtypes = res["templates"]["subtypes"]
        if len(types) != len(res["templates"]["names"]):
            bad.append("%s: типов шаблонов %d" % (name, len(types)))
            continue
        snap = gm1map.tile_objects(res)
        present = set(snap["present"])
        if not present or max(present) >= count:
            bad.append("%s: снимок объектов %d значений"
                       % (name, len(present)))
            continue
        monsters = [i for i, o in enumerate(objects) if types[o["def"]] == 54]
        record_count = res["tail"]["state"]["monsters"]["count"]
        if record_count != len(monsters):
            bad.append("%s: записей монстров %d, объектов-монстров %d"
                       % (name, record_count, len(monsters)))
        # у живых монстров тип из шаблона совпадает с подтипом клетки
        for idx in monsters:
            if idx in snap["main"]:
                main = snap["main"][idx]
                if main[0] != 54 or main[1] != subtypes[objects[idx]["def"]]:
                    bad.append("%s: у монстра %d тип/подтип %s"
                               % (name, idx, main[:2]))
                    break
        arts = sum(1 for i, o in enumerate(objects)
                   if i in present and types[o["def"]] == 5)
        mons = sum(1 for i in monsters if i in present)
        timeline.append((res["turn"]["number"], arts, mons))
        for h in res["heroes"]["list"]:
            if not h["on_map"]:
                continue
            if len(h["skills"]) != h["num_secondary_skills"]:
                bad.append("%s: у %s навыков %d != %d"
                           % (name, h["name"], len(h["skills"]),
                              h["num_secondary_skills"]))
            if len({s["id"] for s in h["skills"]}) != len(h["skills"]):
                bad.append("%s: у %s повторяются навыки" % (name, h["name"]))
            if any(not 1 <= s["level"] <= 3 for s in h["skills"]):
                bad.append("%s: у %s уровень навыка вне 1..3"
                           % (name, h["name"]))
            slots = [a["slot"] for a in h["artifacts"]]
            if len(set(slots)) != len(slots) or any(not 0 <= s < 19 for s in slots):
                bad.append("%s: у %s слоты артефактов %s"
                           % (name, h["name"], slots))
            if not 0 <= len(h["backpack"]) <= 64:
                bad.append("%s: у %s рюкзак %d"
                           % (name, h["name"], len(h["backpack"])))
        for t in res["towns"]["list"]:
            if len(t["buildings"]) != t["buildings_count"]:
                bad.append("%s: у города %s список построек %d != %d"
                           % (name, t["name"], len(t["buildings"]),
                              t["buildings_count"]))
            # найм: 7 счётчиков в начале хвоста записи (SAVE_FORMAT.md §9в)
            avail = t.get("available") or []
            if len(avail) != gm1map.TOWN_AVAIL_SLOTS:
                bad.append("%s: у города %s счётчиков найма %d"
                           % (name, t["name"], len(avail)))
            elif any(not 0 <= v <= 5000 for v in avail):
                bad.append("%s: у города %s найм %s" % (name, t["name"], avail))
            elif sum(1 for v in avail if v) > t["buildings_count"]:
                bad.append("%s: у города %s найм непуст без жилищ: %s"
                           % (name, t["name"], avail))
            if any(s["creature"] < 0 or s["count"] <= 0
                   for s in t["garrison"]):
                bad.append("%s: у города %s гарнизон %s"
                           % (name, t["name"], t["garrison"]))
    timeline.sort()
    drops = [(a, b) for a, b in zip(timeline, timeline[1:])
             if b[1] > a[1] or b[2] > a[2]]
    if drops:
        bad.append("артефакты/монстры прибыли: %s" % (drops[:2],))
    check("[%s] 15d. объекты на карте, навыки/артефакты героя, гарнизон и постройки"
          % tag, not bad,
          "" if bad else "%d сейвов, артефакты %d→%d, монстры %d→%d"
          % (len(timeline), timeline[0][1], timeline[-1][1],
             timeline[0][2], timeline[-1][2]))
    for b in bad[:5]:
        print("      ", b)

    # 15e. непроходимые клетки (Tile+7, бит 0). Проверка на то, что бит — именно
    # «войти нельзя», а не что-то ещё: дороги, герои и клетки-входы объектов
    # проходимы всегда (в игре дорога под декором не прокладывается, герой не
    # стоит в стене, а посещать объект герой приходит на клетку-вход).
    bad = []
    stats = []
    for name, res in parsed.items():
        raw = res["raw"]
        w = res["map_size"]
        per = w * w
        blocked = gm1map.tiles_blocked(res)
        entrances = gm1map.tiles_entrances(res)
        if len(blocked) != res["cells"] or len(entrances) != res["cells"]:
            bad.append("%s: масок %d/%d на %d клеток"
                       % (name, len(blocked), len(entrances), res["cells"]))
            continue
        nblocked = sum(blocked)
        if not 0.05 < nblocked / float(res["cells"]) < 0.95:
            bad.append("%s: непроходимых %d из %d — вне разумных границ"
                       % (name, nblocked, res["cells"]))
        roads = [i for i, off in enumerate(res["tiles"]["offsets"])
                 if raw[off + 4]]
        on_road = sum(1 for i in roads if blocked[i])
        if on_road:
            bad.append("%s: %d клеток дороги непроходимы" % (name, on_road))
        both = sum(1 for i in range(res["cells"])
                   if blocked[i] and entrances[i])
        if both:
            bad.append("%s: %d клеток-входов непроходимы" % (name, both))
        for h in res["heroes"]["list"]:
            if not h["on_map"]:
                continue
            cell = h["z"] * per + h["y"] * w + h["x"]
            if blocked[cell]:
                bad.append("%s: герой %s стоит в непроходимой клетке"
                           % (name, h["name"]))
        stats.append((nblocked, len(entrances)))
    # маска не меняется за партию: это свойство карты, а не дня (декор и
    # скалы статичны, а непроходимость отряда-монстра живёт в другой записи)
    masks = {gm1map.tiles_blocked(res) for res in parsed.values()}
    if len(masks) > 1:
        bad.append("маска непроходимости разная в разных сейвах")
    check("[%s] 15e. непроходимые клетки: не на дорогах, не под героями, не на входах"
          % tag, not bad,
          "" if bad else "%d сейвов, %d…%d непроходимых из %d клеток"
          % (len(parsed), min(s[0] for s in stats),
             max(s[0] for s in stats), parsed and next(iter(parsed.values()))["cells"]))
    for b in bad[:5]:
        print("      ", b)

    # 15f. клетка отряда монстров. В списке `objects` у монстра x записан на
    # клетку правее настоящей: игровая клетка — (x-1, y), см.
    # gm1map.MONSTER_OBJECT_TYPES. Проверяются три независимых источника:
    #   * запись Tile (объект-владелец клетки, `object_idx` в +12) — она есть
    #     только у тех отрядов, что ещё стоят на карте (по ней же считается
    #     `tile_objects.main`);
    #   * маска непроходимости (Tile+7, бит 0): отряд стоит на проходимой;
    #   * артефакты: их координаты точны (артефакт ставит бит «клетка-вход»
    #     ровно на свою клетку) — с отрядом они не совпадают.
    bad = []
    nmon = 0
    ntile = 0
    for name, res in parsed.items():
        raw = res["raw"]
        w = res["map_size"]
        per = w * w
        types = res["templates"]["types"]
        objs = res["objects"]["list"]
        blocked = gm1map.tiles_blocked(res)
        main_cell = {}
        for k, off in enumerate(res["tiles"]["offsets"]):
            cls = gm1map.u16(raw, off + 8)
            idx = gm1map.u16(raw, off + 12)
            if cls not in (0, 0xFFFF) and idx < len(objs):
                main_cell.setdefault(idx, (k % w, (k // w) % w, k // per))
        arts = {(o["x"], o["y"], o["z"]) for o in objs
                if types[o["def"]] == 5}
        for i, o in enumerate(objs):
            if types[o["def"]] not in gm1map.MONSTER_OBJECT_TYPES:
                continue
            nmon += 1
            x, y = gm1map.object_tile(types[o["def"]], o["x"], o["y"])
            if not (0 <= x < w and 0 <= y < w):
                bad.append("%s: отряд #%d вне карты: (%d,%d)"
                           % (name, i, x, y))
                continue
            if blocked[o["z"] * per + y * w + x]:
                bad.append("%s: отряд #%d (%d,%d) на непроходимой клетке"
                           % (name, i, x, y))
            if (x, y, o["z"]) in arts:
                bad.append("%s: отряд #%d (%d,%d) на клетке артефакта"
                           % (name, i, x, y))
            tile = main_cell.get(i)
            if tile is not None:
                ntile += 1
                if tile != (x, y, o["z"]):
                    bad.append("%s: отряд #%d: запись Tile дала %s, а (x-1,y) — %s"
                               % (name, i, tile, (x, y, o["z"])))
    check("[%s] 15f. клетка отряда = (x-1, y): запись Tile, непроходимость, артефакты"
          % tag, not bad,
          "" if bad else "%d отрядов, из них %d с записью Tile"
          % (nmon, ntile))
    for b in bad[:5]:
        print("      ", b)

    # 15g. состояние объектов с клетки-входа (Tile+14): номер записи в хвосте.
    # Без него не узнать, какой записи `creature_banks`/`universities`
    # принадлежит объект. Два независимых признака того, что номер верный:
    #   * у университетов индексы — ровно 0…n−1 без повторов (n = число
    #     записей `tail.universities`), у банков — без повторов и в диапазоне;
    #   * бит 25 того же поля («банк разграблен») включается ровно у тех
    #     объектов, чья запись потеряла охрану (все отряды обнулены). Второй
    #     признак лежит в совсем другом месте файла и с первым не связан, так
    #     что сдвиг номера на единицу его немедленно ломает.
    bad = []
    stats = []
    for name, res in parsed.items():
        states = gm1map.object_states(res)
        types = res["templates"]["types"]
        banks = res["tail"]["creature_banks"]["entries"]
        unis = res["tail"]["universities"]["entries"]
        uni_idx, bank_idx = [], []
        for i, o in enumerate(res["objects"]["list"]):
            typ = types[o["def"]]
            if typ not in (gm1map.BANK_OBJECT_TYPES + (gm1map.UNIVERSITY_OBJECT_TYPE,
                                                      gm1map.TREE_OBJECT_TYPE)):
                continue
            state = states.get(i)
            if state is None:
                bad.append("%s: у объекта #%d (тип %d) нет клетки-входа"
                           % (name, i, typ))
                continue
            if typ == gm1map.UNIVERSITY_OBJECT_TYPE:
                uni_idx.append((state["props"] >> 13) & 0x7FF)
            elif typ in gm1map.BANK_OBJECT_TYPES:
                bank_idx.append((state["props"] >> 13) & 0x7FF)
                no = bank_idx[-1]
                if no >= len(banks):
                    bad.append("%s: у банка #%d номер записи %d из %d"
                               % (name, i, no, len(banks)))
                    continue
                cleared_bit = bool(state["props"] & (1 << 25))
                cleared_rec = not banks[no]["guards"]["stacks"]
                if cleared_bit != cleared_rec:
                    bad.append("%s: банк #%d: бит разграбления %s, охрана %s"
                               % (name, i, cleared_bit, cleared_rec))
        if sorted(uni_idx) != list(range(len(unis))):
            bad.append("%s: индексы университетов %s при %d записях"
                       % (name, sorted(uni_idx)[:8], len(unis)))
        if len(set(bank_idx)) != len(bank_idx):
            bad.append("%s: у банков повторяются номера записей" % name)
        stats.append((len(bank_idx), len(banks), len(uni_idx)))
    check("[%s] 15g. стейт с клетки-входа: банки/университеты ↔ записи хвоста"
          % tag, not bad,
          "" if bad else "%d сейвов, банков %d…%d записей %d…%d"
          % (len(stats), min(s[0] for s in stats), max(s[0] for s in stats),
             min(s[1] for s in stats), max(s[1] for s in stats)))
    for b in bad[:5]:
        print("      ", b)


def _write_gm1(raw, path):
    """Пишет байты сейва в один gzip-мембер (формат нашего `gunzip_save`)."""
    comp = zlib.compressobj(9, zlib.DEFLATED, -15)
    body = comp.compress(raw) + comp.flush()
    with open(path, "wb") as f:
        f.write(b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\x03")
        f.write(body)
        f.write(struct.pack("<II", 0, len(raw) & 0xFFFFFFFF))


def _to_hota16(raw):
    """Сейв 1.7.3 -> та же партия в раскладке 1.6.x (`sub_version` 8).

    В 1.6.x HotA не писала тройку версии игры (major, minor, patch):
    ни 16-байтного блока в шапке (там остаётся только одно поле), ни
    12-байтной тройки в начале map_settings; кроме того, у последнего
    байта HotA-полей в map_settings (`field7`) её ещё не было.
    """
    cut = (raw[:0x10] + raw[0x1C:0x44] + raw[0x50:0x58] + raw[0x59:])
    out = bytearray(cut)
    struct.pack_into("<I", out, 12, 8)         # sub_version = 8
    return bytes(out)


def run_versions():
    """Проверки раскладок версий, которые не входят в два корпуса."""
    print("=== раскладки версий (HotA 1.6.x и границы блоков) ===")
    saves = sorted(glob.glob(CORPUS["old"]["glob"]))
    if not saves:
        check("16. sub_version 8: шапка и map_settings короче на 12 байт",
              False, "нет сейвов 1.7.3: %s" % CORPUS["old"]["glob"])
        return

    src = saves[0]
    base = gm1map.parse_save(src)
    raw9 = base["raw"]
    raw8 = _to_hota16(raw9)
    check("15c. `header_size` по sub_version (64 / 52)",
          gm1props.header_size(raw9) == 64 and gm1props.header_size(raw8) == 52,
          "шапка 1.7.3 — 64 байта, 1.6.x — 52")

    tmpdir = tempfile.mkdtemp(prefix="gm1map-v8-")
    path = os.path.join(tmpdir, os.path.basename(src))
    _write_gm1(raw8, path)
    bad = []
    try:
        res = gm1map.parse_save(path)
    except Exception as e:                        # noqa: BLE001
        check("16. sub_version 8: шапка и map_settings короче на 12 байт",
              False, "%s: %s" % (type(e).__name__, e))
        return
    ms, ms0 = res["map_settings"], base["map_settings"]
    if res["header_doc"]["sub_version"] != 8:
        bad.append("sub_version=%r" % (res["header_doc"]["sub_version"],))
    if res["sections"][0]["size"] != 52:
        bad.append("шапка %d байт" % res["sections"][0]["size"])
    for key in ("name", "description", "map_size", "two_levels", "difficulty"):
        if ms[key] != ms0[key]:
            bad.append("%s: %r != %r" % (key, ms[key], ms0[key]))
    if "sub_version" in ms["hota"]:
        bad.append("в 1.6.x в map_settings нет тройки версии")
    if ms["hota"]["hero_count"] != ms0["hota"]["hero_count"]:
        bad.append("hero_count %r != %r" % (ms["hota"]["hero_count"],
                                             ms0["hota"]["hero_count"]))
    if sum(s["size"] for s in res["sections"]) != len(res["raw"]):
        bad.append("секции не покрывают файл")
    if res["towns"]["count"] != base["towns"]["count"]:
        bad.append("городов %d != %d" % (res["towns"]["count"],
                                          base["towns"]["count"]))
    if res["heroes"]["count"] != base["heroes"]["count"]:
        bad.append("слотов героев %d != %d" % (res["heroes"]["count"],
                                               base["heroes"]["count"]))
    if res["cells"] != base["cells"] or res["terrain"] != base["terrain"]:
        bad.append("террейн/клетки разошлись")
    check("16. sub_version 8: шапка и map_settings короче на 12 байт", not bad,
          "" if bad else "сейв 1.7.3 пересобран в 1.6.x, поля совпали")
    for b in bad[:5]:
        print("      ", b)

    # 17. граница блока флагов и терпимость к неизвестному хвосту
    bad = []
    msv = base["map_settings"]
    blob = msv["map_flags_blob"]
    rumor = msv["current_rumor"].encode("cp1251")
    # голова блока флагов: только 0/1 + маркеры — правило, по которому код
    # находит сплетню (размер хвоста в расчёте больше не участвует)
    pos = raw9.find(struct.pack("<H", len(rumor)) + rumor, msv["offset"])
    blk = pos - msv["flags_block_size"] if pos > 0 else 0
    if pos < 0:
        bad.append("сплетня не найдена в сырых байтах")
    else:
        if not gm1props._flags_blob_ok(raw9, blk, pos):
            bad.append("блок флагов не принят своей же проверкой")
        if gm1props._flags_blob_ok(raw9, blk, pos + 40):
            bad.append("проверка блока флагов приняла текст сплетни за флаги")
        if len(blob) != msv["flags_block_size"]:
            bad.append("длина блока флагов %d != %d" % (len(blob), msv["flags_block_size"]))
        if len(msv["placed_artifacts"]) != gm1props.FLAGS_ARTIFACTS:
            bad.append("флагов артефактов %d" % len(msv["placed_artifacts"]))
    # хвост неизвестной версии не должен притворяться известным
    end_wrong = (pos + 500) if pos > 0 else msv["offset"] + 500
    first, _ = gm1props._try_tails(raw9, msv["offset"], end_wrong, 10)
    if first is not None:
        bad.append("модель хвоста принята на неправильной границе (%r)" % (first,))
    check("17. граница сплетни — по блоку флагов, а не по длине хвоста", not bad,
          "" if bad else "правило 0/1+маркеры, неизвестный хвост не подделывается")
    for b in bad[:5]:
        print("      ", b)


def run_wide_mask():
    """18. Туман с широкой битмаской видимости (как в .GM2 на 6 игроков).

    Прежний поиск границы тумана опирался на «регион, где все байты ≤ 31»,
    то есть на 5 игроков одиночной партии. Здесь на настоящем сейве
    выставляются значения 0x3C/0x3F/0xFF (6–8 игроков) — разбор обязан
    найти тот же туман и те же секции, то есть не зависеть от ширины маски.
    """
    print("=== туман многопользовательской партии (маска шире 5 бит) ===")
    saves = sorted(glob.glob(CORPUS["old"]["glob"]))
    if not saves:
        skip("18. туман с видимостью > 31 (как в .GM2)",
             "нет сейвов 1.7.3: %s" % CORPUS["old"]["glob"])
        return
    src = saves[0]
    base = gm1map.parse_save(src)
    raw = bytearray(base["raw"])
    off, span = base["fog"]["offset"], 2 * base["cells"]
    planted = [0x3C, 0x3F, 0xFF]          # 60, 63, 255 — шире 5 бит
    for k, val in enumerate(planted):
        raw[off + 2 * k] = val
    tmpdir = tempfile.mkdtemp(prefix="gm1map-fog-")
    path = os.path.join(tmpdir, os.path.basename(src))
    _write_gm1(bytes(raw), path)
    bad = []
    try:
        res = gm1map.parse_save(path)
    except Exception as e:                        # noqa: BLE001
        check("18. туман с видимостью > 31 (как в .GM2)", False,
              "%s: %s" % (type(e).__name__, e))
        return
    if res["fog"]["offset"] != off:
        bad.append("туман найден в %#x вместо %#x" % (res["fog"]["offset"], off))
    if res["fog"]["state"][:len(planted)] != planted:
        bad.append("видимость не та: %s" % res["fog"]["state"][:len(planted)])
    if [s["name"] for s in res["sections"]] != [s["name"] for s in base["sections"]]:
        bad.append("порядок/имена секций разошлись")
    if sum(s["size"] for s in res["sections"]) != len(raw):
        bad.append("секции не покрывают файл: %d != %d"
                   % (sum(s["size"] for s in res["sections"]), len(raw)))
    if res["turn"] != base["turn"]:
        bad.append("дата %s != %s" % (res["turn"], base["turn"]))
    if res["terrain"] != base["terrain"]:
        bad.append("террейн разошёлся")
    check("18. туман с видимостью > 31 (как в .GM2)", not bad,
          "" if bad else "маска 0x3c/0x3f/0xff: туман и 18 секций на месте")
    for b in bad[:5]:
        print("      ", b)


def run_gm2():
    """19. Корпус многопользовательских сейвов (.GM2), если он задан.

    Проверяется то, чем .GM2 отличается от .GM1: битмаска видимости шире
    5 бит (встречается 60/63), и при этом раскладка файла та же — 18 секций,
    покрытие 100 %, дата из `game_tail` совпадает с именем файла.
    """
    print("=== многопользовательские сейвы (.GM2) ===")
    saves = sorted(glob.glob(os.path.join(SAVES_GM2, "*.GM2")))
    if not saves:
        skip("19. корпус .GM2 разобран целиком",
             "нет файлов: %s (задайте GM1_SAVES_GM2)" % SAVES_GM2)
        return
    bad, vis_max, town_counts = [], 0, []
    for path in saves:
        stem = os.path.splitext(os.path.basename(path))[0]
        try:
            res = gm1map.parse_save(path)
        except Exception as e:                    # noqa: BLE001
            bad.append("%s: %s: %s" % (stem, type(e).__name__, e))
            continue
        raw = res["raw"]
        if len(res["sections"]) != 18:
            bad.append("%s: секций %d" % (stem, len(res["sections"])))
        if sum(s["size"] for s in res["sections"]) != res["raw_size"]:
            bad.append("%s: секции не покрывают файл" % stem)
        off, span = res["fog"]["offset"], 2 * res["cells"]
        if max(raw[off + 1:off + span:2]) > 1:
            bad.append("%s: второй байт тумана вне 0/1" % stem)
        vis_max = max(vis_max, max(raw[off:off + span:2]))
        exp = _save_code_from_name(stem)
        got = (res["turn"]["month"], res["turn"]["week"], res["turn"]["day"])
        if exp and got != exp:
            bad.append("%s: дата %s != %s" % (stem, got, exp))
        town_counts.append(len(res["towns"]["list"]))
    check("19. корпус .GM2 разобран целиком", not bad,
          "" if bad else "%d файлов, видимость до %d, городов %s"
          % (len(saves), vis_max, sorted(set(town_counts))))
    for b in bad[:5]:
        print("      ", b)
    check("19b. .GM2: битмаска видимости шире 5 бит", not bad and vis_max > 31,
          "" if bad else "максимум видимости %d (> 31 — прежний порог)" % vis_max)


def run_large_map_town():
    """На карте 216×216 город при X=204 валиден (#50)."""
    result = gm1map.parse_save(os.path.join(REPO, "examples", "saves", "new", "111.GM1"))
    town = result["towns"]["list"][0]
    start = town["offset"]
    raw = bytearray(result["raw"][start:start + town["size"]])
    raw[5] = 204
    raw[6] = 215
    parsed = gm1map.town_forward(raw, 0, map_size=216)
    check("20. город на карте 216×216", parsed is not None
          and (parsed["x"], parsed["y"]) == (204, 215))
    raw[6] = 216
    check("20b. город за границей карты отклоняется",
          gm1map.town_forward(raw, 0, map_size=216) is None)


def _save_code_from_name(stem):
    """Ожидаемая дата из имени файла — то же правило, что gm1anim.save_code()."""
    if len(stem) not in (3, 4) or not stem.isdigit():
        return None
    month, week, day = int(stem[:-2]), int(stem[-2]), int(stem[-1])
    if not (1 <= month <= 12 and 1 <= week <= 4 and 1 <= day <= 7):
        return None
    return month, week, day


def test_occupied_utopia():
    # 312.GM2: на разграбленной утопии стоит герой 115. Его ID как
    # Tile+14 указывал бы на банк №0 с совершенно другой охраной.
    raw = bytearray(48)
    raw[gm1map.TILE_ACCESS_OFF] = gm1map.TILE_ACCESS_ENTRANCE
    struct.pack_into("<HHHI", raw, 8, 34, 0, 0, 115)
    struct.pack_into("<IBI", raw, 22 + 11, 25, 1, 0xFE06A07F)
    hero = dict(hero_id=115, on_map=True, offset=22, x=77, y=55, z=0)
    res = {"raw": raw, "map_size": 144, "heroes": {"list": [hero]},
           "tiles": {"offsets": [0]},
           "objects": {"count": 1, "list": [{"def": 0}]},
           "templates": {"types": [25], "subtypes": [0]}}
    check("чужой герой не даёт ложный индекс банка", not gm1map.object_states(res))
    hero.update(x=0, y=0)
    state = gm1map.object_states(res)[0]
    check("разграбленная утопия под героем", state["class"] == 25
          and state["props"] == 0xFE06A07F)


def main(argv):
    test_occupied_utopia()
    tags = [a for a in argv[1:] if not a.startswith("-")] or ["old", "new"]
    for tag in tags:
        if tag not in CORPUS:
            print("неизвестный корпус %r (есть: %s)" % (tag, ", ".join(CORPUS)),
                  file=sys.stderr)
            return 2
        run_corpus(tag)
        print()
    run_versions()
    print()
    run_wide_mask()
    print()
    run_gm2()
    run_large_map_town()
    print()
    if FAILS:
        print("ИТОГ: %d проверок FAIL -> %s" % (len(FAILS), ", ".join(FAILS)))
        return 1
    print("ИТОГ: все проверки PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
