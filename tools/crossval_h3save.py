#!/usr/bin/env python3
"""Кросс-валидация нашего разбора .GM1 против `h3save-parser` (1.8.x).

`h3save-parser` (github.com/mkalinowski2/h3save-parser) — единственный
известный парсер, который читает HotA 1.8.x; он не лицензирован, поэтому
используется **только как эталон для сверки значений**, не как код: здесь мы
запускаем его CLI как отдельный процесс и сравниваем поля с тем, что даёт
`tools/gm1map.py`.

Сверяется:
  * террейн по уровням (уровень 0 / уровень 1 — построчно);
  * города: число, координаты, владелец, тип;
  * герои на карте: координаты, владелец, уровень, опыт, армия;
  * ресурсы по игрокам;
  * дата (месяц/неделя/день).

Запуск:

    python3 tools/crossval_h3save.py                     # 3 сейва из нового набора
    python3 tools/crossval_h3save.py --saves 111 200 342 # конкретные
    python3 tools/crossval_h3save.py --all               # все 79 (медленно, ~2 мин)

Каталог клона берётся из --h3save или из $H3SAVE_PARSER (по умолчанию
`./h3save-parser`). Если клона нет — скрипт честно
скажет об этом и выйдет с кодом 2 (это не ошибка нашего парсера).
"""
import argparse
import glob
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gm1map                                                   # noqa: E402

REPO = os.path.dirname(HERE)
NEW_SAVES = (os.environ.get("GM1_SAVES_NEW")
             or os.path.join(REPO, "examples", "saves", "new"))
DEFAULT_H3SAVE = os.environ.get("H3SAVE_PARSER") or "h3save-parser"

# имя террейна у h3save-parser -> нашему номеру terrain_type
TERRAIN_BY_NAME = {
    "Dirt": 0, "Sand": 1, "Grass": 2, "Snow": 3, "Swamp": 4, "Rough": 5,
    "Subterranean": 6, "Lava": 7, "Water": 8, "Rock": 9, "Highlands": 10,
    "Wasteland": 11,
}

FAILS = []


def check(name, ok, detail=""):
    print("%-4s %-58s %s" % ("PASS" if ok else "FAIL", name, detail))
    if not ok:
        FAILS.append(name)


def run_h3save(clone, save, out_json):
    env = dict(os.environ, PYTHONPATH=os.path.join(clone, "src"))
    r = subprocess.run([sys.executable, "-m", "h3save", "parse", save,
                        "-o", out_json],
                       cwd=clone, env=env, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("h3save parse: код %d\n%s" % (r.returncode,
                                                         r.stderr[-800:]))
    with open(out_json, encoding="utf-8") as f:
        return json.load(f)


def cmp_terrain(res, ref):
    """Террейн: наши клетки против rows[level][y][x].terrain."""
    w = res["map_size"]
    levels = (ref.get("terrain") or {}).get("level_data") or []
    ours = res["terrain"]
    bad = []
    total = 0
    for lvl, ldata in enumerate(levels):
        rows = ldata.get("rows") or []
        for y, row in enumerate(rows):
            for x, cell in enumerate(row):
                name = cell.get("terrain")
                want = TERRAIN_BY_NAME.get(name)
                idx = lvl * w * w + y * w + x
                got = ours[idx] if idx < len(ours) else None
                total += 1
                if want is None or got != want:
                    if len(bad) < 8:
                        bad.append("L%d (%d,%d): %r vs наше %r"
                                   % (lvl, x, y, name, got))
    return total, len(levels), bad


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--h3save", default=os.environ.get("H3SAVE_PARSER",
                                                      DEFAULT_H3SAVE))
    ap.add_argument("--dir", default=NEW_SAVES, help="каталог сейвов 1.8.x")
    ap.add_argument("--saves", nargs="*", default=["111", "200", "342"],
                    help="номера сейвов (без .GM1)")
    ap.add_argument("--all", action="store_true", help="все сейвы каталога")
    args = ap.parse_args(argv)

    clone = args.h3save
    if not os.path.isdir(os.path.join(clone, "src", "h3save")):
        print("эталона нет: %s (нужен git clone h3save-parser)" % clone,
              file=sys.stderr)
        return 2

    names = args.saves
    if args.all:
        names = [os.path.basename(p)[:-4]
                 for p in sorted(glob.glob(os.path.join(args.dir, "*.GM1")))]
    tmpdir = tempfile.mkdtemp(prefix="crossval-")
    t_terr = t_town = t_hero = t_res = t_date = 0
    bad_terr = bad_town = bad_hero = bad_res = bad_date = 0
    ter_cells = ter_levels = 0
    notes = []
    for name in names:
        path = os.path.join(args.dir, name + ".GM1")
        if not os.path.exists(path):
            print("нет файла %s" % path, file=sys.stderr)
            continue
        res = gm1map.parse_save(path)
        ref = run_h3save(clone, path, os.path.join(tmpdir, name + ".json"))

        # --- террейн
        n, lv, bad = cmp_terrain(res, ref)
        ter_cells += n
        ter_levels = max(ter_levels, lv)
        t_terr += 1
        if bad:
            bad_terr += 1
            notes.extend(bad)

        # --- города
        rt = (ref.get("towns") or {}).get("list") or []
        ot = res["towns"]["list"]
        t_town += 1
        if len(rt) != len(ot):
            bad_town += 1
            notes.append("%s: городов %d у нас, %d у эталона"
                         % (name, len(ot), len(rt)))
        else:
            diffs = []
            for a, b in zip(ot, rt):
                if (a["x"], a["y"], a["z"]) != (b["x"], b["y"], b["z"]):
                    diffs.append("координаты %s vs %s"
                                 % ((a["x"], a["y"], a["z"]),
                                    (b["x"], b["y"], b["z"])))
                if (a["owner"] & 0xFF) != (b["owner_raw"] & 0xFF):
                    diffs.append("владелец %d vs %r"
                                 % (a["owner"], b["owner_raw"]))
                if a["type"] != b["faction_id"]:
                    diffs.append("тип %d vs %r" % (a["type"], b["faction_id"]))
            if diffs:
                bad_town += 1
                notes.append("%s: города — %s" % (name, "; ".join(diffs[:4])))

        # --- герои на карте
        # Эталон делит записи на "active" (owner != 0xFF) и "pool" (owner ==
        # 0xFF). Сверяем ровно тех, кого он зовёт active: к концу партии в файле
        # у героев побеждённых игроков owner=0xFF, хотя координаты живые, — это
        # отдельное наблюдение (в notes), а не расхождение разбора.
        rh = ((ref.get("heroes") or {}).get("active") or [])
        oh = [h for h in res["heroes"]["list"] if h["on_map"]]
        t_hero += 1
        ghosts = [h for h in oh if h["owner"] == 0xFF]
        if ghosts:
            notes.append("%s: %d героев с координатами, но owner=0xFF в файле "
                         "(эталон зовёт их pool): %s"
                         % (name, len(ghosts),
                            ", ".join(h["name"] for h in ghosts[:4])))
        if True:
            byid = {h["hero_id"]: h for h in oh}
            diffs = []
            for e in rh:
                h = byid.get(e["hero_id"])
                if h is None:
                    diffs.append("нет героя id %s" % e["hero_id"])
                    continue
                if (h["x"], h["y"], h["z"]) != (e["x"], e["y"], e["z"]):
                    diffs.append("%s: коорд. %s vs %s"
                                 % (h["name"], (h["x"], h["y"], h["z"]),
                                    (e["x"], e["y"], e["z"])))
                if h["owner"] != e["owner_id"]:
                    diffs.append("%s: владелец %d vs %d"
                                 % (h["name"], h["owner"], e["owner_id"]))
                if h["level"] != e["level"]:
                    diffs.append("%s: уровень %d vs %d"
                                 % (h["name"], h["level"], e["level"]))
                if h["experience"] != e["experience"]:
                    diffs.append("%s: опыт %d vs %d"
                                 % (h["name"], h["experience"], e["experience"]))
                ours_army = [(s["creature"], s["count"]) for s in h["army_filled"]]
                ref_army = [(s["creature_id"], s["count"]) for s in e["army"]]
                if ours_army != ref_army:
                    diffs.append("%s: армия %s vs %s"
                                 % (h["name"], ours_army, ref_army))
            if diffs:
                bad_hero += 1
                notes.append("%s: герои — %s" % (name, "; ".join(diffs[:4])))

        # --- ресурсы по игрокам
        t_res += 1
        diffs = []
        for p in ref.get("players_runtime") or []:
            i = p["color_index"]
            off = res["players"]["offset"] + i * res["players"]["size"]
            ours = [int.from_bytes(res["raw"][off + 98 + 4 * k:off + 102 + 4 * k],
                                   "little", signed=True) for k in range(7)]
            r = p.get("resources") or {}
            refr = [r.get("wood"), r.get("mercury"), r.get("ore"), r.get("sulfur"),
                    r.get("crystal"), r.get("gems"), r.get("gold")]
            if ours != refr:
                diffs.append("игрок %d: %s vs %s" % (i, ours, refr))
        if diffs:
            bad_res += 1
            notes.append("%s: ресурсы — %s" % (name, "; ".join(diffs[:3])))

        # --- дата
        t_date += 1
        m, w, d = res["turn"]["month"], res["turn"]["week"], res["turn"]["day"]
        year = (ref.get("post_heroes_runtime") or {}).get("date") or {}
        refd = (year.get("month"), year.get("week"), year.get("day"))
        if refd != (m, w, d):
            bad_date += 1
            notes.append("%s: дата %s vs %s" % (name, (m, w, d), refd))

    print()
    check("1. террейн совпал с эталоном (по уровням)",
          bad_terr == 0,
          "%d сейвов, %d клеток, уровней %d%s"
          % (t_terr, ter_cells, ter_levels,
             "" if not bad_terr else " — расхождения: %s" % notes[:3]))
    check("2. города: число/координаты/владелец/тип", bad_town == 0,
          "%d сейвов" % t_town)
    check("3. герои на карте: координаты/владелец/уровень/опыт/армия",
          bad_hero == 0, "%d сейвов" % t_hero)
    check("4. ресурсы по игрокам", bad_res == 0, "%d сейвов" % t_res)
    check("5. дата (месяц/неделя/день)", bad_date == 0, "%d сейвов" % t_date)
    for n in notes[:12]:
        print("     ", n)
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
