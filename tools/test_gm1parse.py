#!/usr/bin/env python3
"""Проверка `tools/gm1parse.py` по корпусу сейвов 1.7.3.

Печатает PASS/FAIL по каждому пункту Definition of Done и завершается кодом 0,
если все пункты пройдены (иначе 1).

Запуск:
    python3 tools/test_gm1parse.py                 # все сейвы каталога (~2 мин на 66)
    python3 tools/test_gm1parse.py --saves DIR -n 3 # только первые 3 сейва
    python3 tools/test_gm1parse.py -n 8            # первые 8 сейвов (быстро)
    python3 tools/test_gm1parse.py --saves DIR     # другой каталог с *.GM1
"""
import argparse
import glob
import json
import logging
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import gm1parse as G                                        # noqa: E402

# каталог сейвов: аргумент --saves или окружение GM1_SAVES_OLD
DEFAULT_SAVES = (os.environ.get("GM1_SAVES_OLD")
                 or os.path.join(ROOT, "examples", "saves", "old"))
TIME_LIMIT = 3.0            # с на сейв (DoD п.1)
INVARIANT_MIN = 0.99        # доля совпавших клеток между сейвами (DoD п.3)
SMOOTH_MIN = 0.60           # доля совпадений соседних по X клеток (DoD п.4)
OBJECT_MIN = 250            # объектов минимум (DoD п.5)
TERRAIN_MAX = 11            # 11 = wasteland, добавлен в HotA 1.7

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print("%s  %-58s %s" % ("PASS" if ok else "FAIL", name, detail))
    return ok


def h3sed_save(path):
    """Сейв через вендорный h3sed (эталон для сверки городов и героев)."""
    G._h3sed_path()
    logging.getLogger("h3sed").setLevel(logging.CRITICAL)
    from h3sed.metadata import Savefile
    return Savefile(path)


def run_cli(args, timeout=120):
    proc = subprocess.run([sys.executable, os.path.join(HERE, "gm1parse.py")] + args,
                          capture_output=True, text=True, timeout=timeout)
    return proc


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--saves", default=DEFAULT_SAVES)
    ap.add_argument("-n", type=int, default=0, help="ограничить число сейвов")
    args = ap.parse_args(argv)

    files = sorted(glob.glob(os.path.join(args.saves, "*.GM1")))
    if args.n:
        files = files[:args.n]
    if not files:
        print("нет сейвов в %s" % args.saves)
        return 1
    print("сейвов: %d (%s … %s)\n" % (len(files), os.path.basename(files[0]),
                                      os.path.basename(files[-1])))

    t_start = time.time()

    # ------------------------------------------------------------------ 1
    parsed = {}
    times, errors = [], []
    for f in files:
        t0 = time.time()
        try:
            data, raw = G.parse_save(f)
            parsed[f] = data
        except Exception as exc:                       # noqa: BLE001
            errors.append("%s: %s: %s" % (os.path.basename(f), type(exc).__name__, exc))
            continue
        times.append(time.time() - t0)
    ok = not errors and max(times) < TIME_LIMIT
    check("1. разбор всех сейвов без падений и быстрее %.0f с на сейв" % TIME_LIMIT,
          ok, "медиана %.2f с, максимум %.2f с%s"
          % (sorted(times)[len(times) // 2], max(times),
             "" if not errors else "; ошибки: " + "; ".join(errors[:3])))
    if errors:
        for e in errors[:10]:
            print("     ", e)

    # ------------------------------------------------------------------ 2
    # CLI --terrain на первом сейве: ровно W*H чисел в 0..10
    ok_terrain = False
    detail2 = ""
    if parsed:
        first = files[0]
        proc = run_cli([first, "--terrain"])
        rows = [ln.split() for ln in proc.stdout.strip().splitlines()]
        nums = [int(v) for row in rows for v in row]
        data = parsed[first]
        w, h = data["map"]["width"], data["map"]["height"]
        ok_terrain = (proc.returncode == 0 and len(rows) == h
                      and all(len(r) == w for r in rows) and len(nums) == w * h
                      and min(nums) >= 0 and max(nums) <= TERRAIN_MAX)
        detail2 = "%d строк x %d чисел, диапазон %d…%d" % (
            len(rows), len(rows[0]) if rows else 0,
            min(nums) if nums else -1, max(nums) if nums else -1)
    check("2. --terrain печатает W×H значений в 0…%d" % TERRAIN_MAX, ok_terrain, detail2)

    # ------------------------------------------------------------------ 3
    variants = [d for d in parsed.values() if "terrain" in d]
    worst = 1.0
    detail3 = ""
    if variants:
        base = variants[0]["terrain"]["codes"]
        for d in variants[1:]:
            cur = d["terrain"]["codes"]
            same = sum(1 for y, row in enumerate(base)
                       for x, v in enumerate(row) if cur[y][x] == v)
            worst = min(worst, same / (len(base) * len(base[0])))
        detail3 = "минимум по парам с первым сейвом %.2f %%" % (100 * worst)
    check("3. террейн инвариантен между сейвами (≥ %.0f %% клеток)" % (100 * INVARIANT_MIN),
          variants and worst >= INVARIANT_MIN, detail3)

    # ------------------------------------------------------------------ 4
    smooth = []
    for d in variants:
        g = d["terrain"]["codes"]
        h, w = len(g), len(g[0])
        same = sum(1 for y in range(h) for x in range(w - 1) if g[y][x] == g[y][x + 1])
        smooth.append(same / (h * (w - 1)))
    avg = sum(smooth) / len(smooth) if smooth else 0.0
    check("4. террейн пространственно гладкий (≥ %.1f)" % SMOOTH_MIN,
          smooth and min(smooth) >= SMOOTH_MIN,
          "среднее %.3f, минимум %.3f" % (avg, min(smooth) if smooth else 0))

    # 4b: сетка не должна быть константой — иначе п.3–4 выполняются тривиально
    dom = 0.0
    for d in variants:
        g = d["terrain"]["codes"]
        cnt = {}
        for row in g:
            for v in row:
                cnt[v] = cnt.get(v, 0) + 1
        dom = max(dom, max(cnt.values()) / (len(g) * len(g[0])))
    check("4b. сетка террейна не константа (доля доминирующего значения < 95 %)",
          variants and dom < 0.95, "максимальная доля %.1f %%" % (100 * dom))

    # ------------------------------------------------------------------ 5
    ok_obj = False
    detail5 = ""
    if parsed:
        first = files[0]
        proc = run_cli([first, "--objects"])
        lines = [ln for ln in proc.stdout.strip().splitlines() if ln.strip()]
        coords = []
        for ln in lines:
            parts = ln.split()
            if not parts or not parts[0].lstrip("-").isdigit():
                continue                      # строка-заголовок
            coords.append((int(parts[0]), int(parts[1])))
        lines = coords
        inside = sum(1 for x, y in coords if 0 <= x <= 179 and 0 <= y <= 179)
        over = sum(1 for x, y in coords if x > 179 or y > 179)
        # все 25 городов h3sed должны быть объектами (x_объекта = x_города + 2)
        sf = h3sed_save(first)
        town_pts = {(t.profile.x, t.profile.y) for t in sf.towns}
        obj_pts = set(coords)
        found = sum(1 for x, y in town_pts if (x + 2, y) in obj_pts or (x, y) in obj_pts)
        ok_obj = (proc.returncode == 0 and len(lines) >= OBJECT_MIN
                  and inside >= 0.99 * len(lines) and over <= len(lines) * 0.01
                  and found == len(town_pts))
        detail5 = ("%d объектов, %d в 0…179, %d за границей (декор у края), "
                   "городов-объектов %d/%d" % (len(lines), inside, over,
                                                found, len(town_pts)))
    check("5. --objects: ≥ %d объектов, координаты в пределах карты, все города"
          % OBJECT_MIN, ok_obj, detail5)

    # ------------------------------------------------------------------ 6
    bad6 = []
    extras_total = 0
    extras_bad = 0
    for f in files:
        if f not in parsed:
            continue
        data = parsed[f]
        sf = h3sed_save(f)
        mine = {(t["x"], t["y"], t["z"]): t for t in data["towns"]}
        theirs = {(t.profile.x, t.profile.y, t.profile.z): t for t in sf.towns}
        for key, t in theirs.items():
            m = mine.get(key)
            if not m:
                bad6.append("%s: город %s из h3sed не найден" % (os.path.basename(f), key))
                continue
            if (m["type"], m["faction"]) != (t.profile.type, t.profile.faction):
                bad6.append("%s: город %s тип/фракция %s != %s"
                            % (os.path.basename(f), key,
                               (m["type"], m["faction"]),
                               (t.profile.type, t.profile.faction)))
            hc = sorted(u.count for u in t.army if u and u.count)
            mc = sorted(a["count"] for a in m["army"] if a)
            if hc != mc:
                bad6.append("%s: город %s армия %s != %s"
                            % (os.path.basename(f), key, hc, mc))
        # города, которых h3sed не увидел: должны быть записями в непрерывной
        # цепочке секции городов (см. SAVE_FORMAT.md, «ловушка h3sed»)
        offs = [t["offset"] for t in data["towns"]]
        for i in range(1, len(offs)):
            if not 500 <= offs[i] - offs[i - 1] <= 700:
                extras_bad += 1
                bad6.append("%s: разрыв в секции городов %#x→%#x"
                            % (os.path.basename(f), offs[i - 1], offs[i]))
        for key, m in mine.items():
            if key not in theirs:
                extras_total += 1
                if not 0 <= m["type"] <= 11:
                    extras_bad += 1
                    bad6.append("%s: у лишнего города %s странный тип %s"
                                % (os.path.basename(f), key, m["type"]))
        # герои: сверяем с h3sed по координатам и уровню
        heroes, err = G.parse_heroes(f, sf=sf)
        if err:
            bad6.append("%s: h3sed герои: %s" % (os.path.basename(f), err))
        hp = {(h["x"], h["y"], h["z"]) for h in heroes}
        ht = {(h.profile.x, h.profile.y, h.profile.z) for h in sf.heroes}
        if hp != ht:
            bad6.append("%s: герои %s != %s" % (os.path.basename(f), hp, ht))
    check("6. города и герои совпадают с h3sed",
          not bad6,
          "городов сверено %d, сверх h3sed найдено %d (все — записи секции городов)"
          % (sum(len(d["towns"]) for d in parsed.values()) - extras_total,
             extras_total)
          if not bad6 else "; ".join(bad6[:3]))

    # ------------------------------------------------------------------ 7
    # (сам этот файл и есть пункт 7: PASS/FAIL по пунктам и нулевой код)
    # ------------------------------------------------------------------ 8
    # в публичном дереве спецификация лежит в docs/, в рабочем — рядом с кодом
    doc = next((p for p in (os.path.join(HERE, "SAVE_FORMAT.md"),
                            os.path.join(ROOT, "docs", "SAVE_FORMAT.md"))
                if os.path.exists(p)), os.path.join(HERE, "SAVE_FORMAT.md"))
    ok8 = os.path.exists(doc) and os.path.getsize(doc) > 2000
    text = open(doc, encoding="utf-8").read() if ok8 else ""
    # с 2026-11-27 террейн НАЙДЕН (поле terrain_type записи Tile), см. §5
    for needle in ("0xEDD0C", "33 байта", "8901", "terrain_type", "h3sed",
                   "tiles", "wasteland"):
        if needle not in text:
            ok8 = False
    check("8. SAVE_FORMAT.md описывает формат (смещения, записи, проверки)", ok8,
          "%d байт" % (os.path.getsize(doc) if os.path.exists(doc) else 0))

    # ------------------------------------------------------------------ JSON
    # CLI --json на каждом сейве (пункт 1 DoD: команда работает на всех 66)
    cli_bad, cli_sizes, cli_max = [], [], 0.0
    for f in files:
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tf:
            tmp = tf.name
        try:
            t0 = time.time()
            proc = run_cli([f, "--json", tmp])
            cli_max = max(cli_max, time.time() - t0)
            obj = json.load(open(tmp, encoding="utf-8"))
            ok = (proc.returncode == 0 and obj["objects"]["count"] >= OBJECT_MIN
                  and len(obj["towns"]) > 0
                  and len(obj["terrain"]["codes"]) == obj["map"]["height"]
                  and len(obj["terrain"]["codes"][0]) == obj["map"]["width"])
            if not ok:
                cli_bad.append(os.path.basename(f))
            cli_sizes.append(os.path.getsize(tmp))
        except Exception as exc:                       # noqa: BLE001
            cli_bad.append("%s: %s" % (os.path.basename(f), exc))
        finally:
            os.unlink(tmp)
    check("1b. CLI --json на каждом сейве (код 0, объекты/города/сетка на месте)",
          not cli_bad,
          "%d сейвов, по %.1f МБ, максимум %.1f с%s"
          % (len(files), (sum(cli_sizes) / len(cli_sizes) / 1048576) if cli_sizes else 0,
             cli_max, "" if not cli_bad else "; сбои: " + ", ".join(cli_bad[:3])))

    # ------------------------------------------------------------------ итог
    passed = sum(1 for _, ok, _ in results if ok)
    print("\n%d/%d пунктов PASS, %.1f с" % (passed, len(results), time.time() - t_start))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
