#!/usr/bin/env python3
"""Проверка `tools/gm1anim.py` — таймлапс-генератора.

Запуск: python3 tools/test_gm1anim.py     (~1 мин; код 0 — всё PASS)

Собирает короткий ролик (4–6 кадров) на **обоих** наборах сейвов
(1.7.3: 180×180, один уровень; 1.8.1: 108×108, два уровня) и проверяет:

  1. кадры создаются, все одного размера и непустые;
  2. кадры различаются между днями (и по содержимому, и по хешу файла);
  3. на кадре есть маркеры игроков (цвета владельцев) и дата/плашка;
  4. mp4 создаётся, длительность ≈ кадрам / fps;
  5. тумана войны больше нет: `--player` принимается, но кадр от него не зависит;
  6. детерминированность: два прогона дают побайтово те же PNG;
  7. производительность: рендер кадра ≤ 0.3 с (при `--scale 4`);

  7b. `.GM2` (сейвы мультиплеера) отбираются тем же правилом имени;

  3k. клетка отряда монстра — (x-1, y): ни один не стоит на непроходимой
      клетке и не делит клетку с артефактом (gm1map.object_tile);

  13. стрелка хода рисуется только на уровне героя: на двухуровневой карте
      путь героя не дублируется на втором уровне;

  14. спрайты рисуются по возрастанию низа (`Anim.places`): кто ниже на
      карте — тот позже и перекрывает верхних, герои уже не всегда поверх.
"""
import glob
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gm1anim                                                    # noqa: E402
import gm1map                                                     # noqa: E402

from PIL import Image, ImageChops, ImageDraw                      # noqa: E402

# каталоги можно переопределить окружением (GM1_SAVES_OLD / GM1_SAVES_NEW),
# иначе берутся рабочие пути автора
WORK = (os.environ.get("GM1_ANIM_WORK")
        or os.path.join(os.path.dirname(HERE), ".anim-test"))
REPO = os.path.dirname(HERE)
# Масштаб, на котором рисуются ещё спрайты, а не значки: порог — 
# `gm1anim.VW_ICON_MAX_S` (10). Всё, что проверяет спрайты жилищ, городов и
# сокровищниц, должно быть выше него, иначе кадр нарисован значками и
# подмена спрайта ничего не меняет.
BIG = gm1anim.VW_ICON_MAX_S + 6
CORPUS = (
    ("old 1.7.3 (180x180, 1 уровень)",
     os.environ.get("GM1_SAVES_OLD")
     or os.path.join(REPO, "examples", "saves", "old")),
    ("new 1.8.1 (108x108, 2 уровня)",
     os.environ.get("GM1_SAVES_NEW")
     or os.path.join(REPO, "examples", "saves", "new")),
)
FAILS = []


def check(name, ok, detail=""):
    print("%-5s %-60s %s" % ("PASS" if ok else "FAIL", name, detail))
    if not ok:
        FAILS.append(name)


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def run_corpus(label, saves_dir):
    saves = gm1anim.list_saves(saves_dir, None, None)[:6]
    tag = label.split()[0]
    print("=== %s: %s, первые %d сейвов" % (tag, label, len(saves)))

    # --- данные и рендер через API
    t0 = time.time()
    days = [gm1anim.extract_day(p) for p in saves]
    t_parse = time.time() - t0
    anim = gm1anim.Anim(days, scale=4, level="both")
    t0 = time.time()
    frames = [anim.frame(i) for i in range(len(days))]
    per_frame = (time.time() - t0) / len(days)

    check("[%s] 1. кадры создаются и одного размера" % tag,
          len(frames) == len(days)
          and len({f.size for f in frames}) == 1,
          "%d кадров по %dx%d, %.3f с/кадр (разбор %.2f с)"
          % (len(frames), frames[0].width, frames[0].height, per_frame, t_parse))
    check("[%s] 7. рендер кадра быстрее 0.3 с" % tag, per_frame <= 0.3,
          "%.3f с/кадр при --scale 4" % per_frame)

    # Направления проверяем по стыкам обоих реальных корпусов, а подложку
    # зума — по краям вырезки в масштабе снимка.
    bundled = os.path.realpath(saves_dir).startswith(
        os.path.join(REPO, "examples", "saves") + os.sep)
    for lvl, roads in enumerate(days[0]["roads"]):
        if not roads:
            continue
        by_cell = {(x, y): exits for x, y, _, exits in roads}
        x, y, color, _ = roads[0]
        base = anim.base[lvl]
        expected = base.crop((x * 4, y * 4, (x + 1) * 4, (y + 1) * 4))
        actual = anim._terrain_crop(lvl, 4, x, y, 1, 1)
        check("[%s] дороги уровня %d на кадре и в зуме" % (tag, lvl),
              actual.getpixel((2, 2)) == color
              and ImageChops.difference(actual, expected).getbbox() is None
              and (not bundled
                   or all((-dx, -dy) in by_cell.get((tx + dx, ty + dy), ())
                          for (tx, ty), exits in by_cell.items()
                          for dx, dy in exits)))
    if bundled:
        check("[%s] в примере есть дорожные тайлы" % tag, any(days[0]["roads"]))

    # --- различия между днями
    hashes = [hashlib.md5(f.tobytes()).hexdigest() for f in frames]
    check("[%s] 2. кадры различаются между днями" % tag,
          len(set(hashes)) >= min(3, len(frames)),
          "%d разных из %d" % (len(set(hashes)), len(frames)))

    # --- маркеры игроков и плашка на кадре
    last = frames[-1]
    colors = {gm1anim.player_color(p) for p in gm1anim.PLAYER_COLORS}
    found = 0
    px = last.load()
    for y in range(0, last.height, 3):
        for x in range(0, last.width, 3):
            if px[x, y] in colors:
                found += 1
    check("[%s] 3. на кадре есть маркеры игроков (цвета владельцев)" % tag,
          found > 50, "пикселей цвета игроков: %d" % found)

    # --- слои артефактов/монстров и сила армии
    first_day, last_day = days[0], days[-1]
    check("[%s] 3b. артефакты и монстры на карте убывают за партию" % tag,
          len(first_day["artifacts"]) > len(last_day["artifacts"])
          and len(first_day["monsters"]) > len(last_day["monsters"]),
          "артефакты %d→%d, монстры %d→%d"
          % (len(first_day["artifacts"]), len(last_day["artifacts"]),
             len(first_day["monsters"]), len(last_day["monsters"])))
    unnamed = [a for day in days for a in day["artifacts"] if not a["name"]]
    bad_mon = [m for day in days for m in day["monsters"]
               if not m["name"] or not m["count"]]
    check("[%s] 3c. у маркеров есть имя (и размер отряда у монстров)" % tag,
          not unnamed and not bad_mon,
          "безымянных артефактов %d, монстров без имени/числа %d"
          % (len(unnamed), len(bad_mon)))

    # сила армии цвета = герои (с множителями) + гарнизоны городов и шахт
    expected = [0] * gm1map.PLAYER_COUNT
    for h in last_day["heroes"]:
        expected[h["owner"]] += h["strength"]
    for t in last_day["towns"]:
        if 0 <= t["owner"] < gm1map.PLAYER_COUNT:
            expected[t["owner"]] += t["garrison_ai"]
    for m in last_day["mines"]:
        if 0 <= m["owner"] < gm1map.PLAYER_COUNT:
            expected[m["owner"]] += m["guards_ai"]
    garrisons = sum(t["garrison_ai"] for t in last_day["towns"])
    check("[%s] 3d. army_power_per = герои + гарнизоны городов и шахт" % tag,
          all(abs(a - b) < 1e-6 for a, b in
              zip(expected, last_day["army_power_per"])) and garrisons > 0,
          "городов с гарнизоном на %.0f AI, шахт с охраной %.0f"
          % (garrisons, sum(m["guards_ai"] for m in last_day["mines"])))

    # слои: выключенный слой меняет кадр; разбор --show
    plain = gm1anim.Anim(days, scale=4, show=()).frame(len(days) - 1)
    only_art = gm1anim.Anim(days, scale=4, show=("artifacts",)).frame(len(days) - 1)
    only_mon = gm1anim.Anim(days, scale=4, show=("monsters",)).frame(len(days) - 1)
    only_obs = gm1anim.Anim(days, scale=4, show=("obstacles",)).frame(len(days) - 1)
    no_obs = gm1anim.Anim(days, scale=4,
                          show=("artifacts", "monsters")).frame(len(days) - 1)
    hashes = {hashlib.md5(img.tobytes()).hexdigest()
              for img in (plain, only_art, only_mon, only_obs, no_obs,
                          frames[-1])}
    check("[%s] 3e. слои препятствий/артефактов/монстров включаются и выключаются"
          % tag,
          len(hashes) == 6
          and gm1anim.parse_layers("artifacts,monsters") == {"artifacts", "monsters"}
          and gm1anim.parse_layers("none") == set()
          and gm1anim.parse_layers(" monsters ") == {"monsters"}
          and gm1anim.parse_layers("obstacles") == {"obstacles"},
          "пять разных кадров, --show разбирается")

    # 3k. клетка отряда: в списке объектов сейва у монстра x на единицу больше
    # (gm1map.object_tile). Проверка снаружи API: если отряды встали на свои
    # клетки, ни один не окажется ни на непроходимой клетке, ни на клетке с
    # артефактом — в игре такого не бывает. Заодно сверяется, что таблица
    # уровней случайных монстров в gm1anim и семейство типов в gm1map — одно
    # и то же множество.
    bad_mon = []
    for day in days:
        size = day["map_size"]
        per = size * size
        arts = {(a["x"], a["y"], a["z"]) for a in day["artifacts"]}
        for m in day["monsters"]:
            cell = m["z"] * per + m["y"] * size + m["x"]
            if not (0 <= m["x"] < size and 0 <= m["y"] < size):
                bad_mon.append("вне карты: %s" % (m["name"],))
            elif day["blocked"][cell]:
                bad_mon.append("на непроходимой: %s (%d,%d)"
                               % (m["name"], m["x"], m["y"]))
            elif (m["x"], m["y"], m["z"]) in arts:
                bad_mon.append("на клетке артефакта: %s (%d,%d)"
                               % (m["name"], m["x"], m["y"]))
    same_family = (set(gm1anim.MONSTER_LEVELS)
                   == set(gm1map.MONSTER_OBJECT_TYPES))
    check("[%s] 3k. отряды стоят на (x-1, y): не на препятствии и не на артефакте"
          % tag, not bad_mon and same_family,
          "%d отрядов за %d дней, %d нарушений%s"
          % (sum(len(day["monsters"]) for day in days), len(days),
             len(bad_mon), "" if same_family else "; семейства типов разные"))
    for b in bad_mon[:5]:
        print("      ", b)

    # 3n1. Содержимое объектов, у которых оно есть в сейве: у банка — уровень
    # (по составу охраны) и награда, у утопии — артефакты, у университета —
    # навыки, у древа знаний — цена уровня. Всё это лежит в хвосте сейва, а
    # к объекту привязано номером из клетки-входа (test_gm1map.py, п.15g).
    bad_obj = []
    seen = {"bank": 0, "utopia": 0, "uni": 0, "tree": 0, "arts": 0}
    levels = set()
    for day in days:
        for o in day.get("objects") or ():
            kind = o.get("kind")
            bank = o.get("bank") or {}
            if kind in ("bank", "utopia"):
                seen[kind] += 1
                if not bank:
                    bad_obj.append("нет записи: %s" % o.get("name"))
                    continue
                if bank["guards"]:
                    if bank["level"] not in (1, 2, 3, 4):
                        bad_obj.append("уровень %s: %r"
                                       % (o["name"], bank["level"]))
                    levels.add(bank["level"])
                    total = sum(g["count"] for g in bank["guards"])
                    if total != bank["guards_total"] or not bank["guards_ai"]:
                        bad_obj.append("охрана %s: %d" % (o["name"], total))
                elif not bank["cleared"]:
                    bad_obj.append("пустая охрана без пометки: %s"
                                   % o["name"])
                if kind == "utopia":
                    seen["arts"] += len(bank["artifacts"])
                    if not bank["artifacts"] and not bank["cleared"]:
                        bad_obj.append("утопия без артефактов: %s" % o["name"])
                if any(not a.get("name") for a in bank["artifacts"]):
                    bad_obj.append("артефакт без имени: %s" % o["name"])
            elif o.get("skills"):
                seen["uni"] += 1
                skills = o["skills"]
                if len(skills) != 4 or any(not s.get("name") for s in skills):
                    bad_obj.append("навыки университета: %s" % (skills,))
            elif o.get("tree_cost"):
                seen["tree"] += 1
                if o["tree_cost"] not in gm1anim.TREE_COSTS.values():
                    bad_obj.append("древо знаний: %r" % (o["tree_cost"],))
    check("[%s] 3n1. содержимое объектов: уровень банка, охрана, артефакты, навыки, древо"
          % tag, not bad_obj and seen["bank"] and seen["uni"],
          "банков %d (уровни %s), утопий %d с %d артефактами, "
          "университетов %d, древ %d"
          % (seen["bank"], "".join(str(x) for x in sorted(levels)),
             seen["utopia"], seen["arts"], seen["uni"], seen["tree"]))
    for b in bad_obj[:5]:
        print("      ", b)

    # 3n2. Ресурсы по цветам в панели: 8 списков по 7 (дерево … золото), и
    # золото в них — ровно то, что на графике `gold_per`.
    bad_res = []
    for day in days:
        per = day.get("res_per") or []
        if len(per) != gm1map.PLAYER_COUNT or any(len(r) != 7 for r in per):
            bad_res.append("форма res_per: %s" % ([len(r) for r in per],))
            continue
        for p in range(gm1map.PLAYER_COUNT):
            if per[p][6] != day["gold_per"][p]:
                bad_res.append("золото цвета %d: %d != %d"
                               % (p, per[p][6], day["gold_per"][p]))
            if any(v < 0 for v in per[p]):
                bad_res.append("отрицательный ресурс у цвета %d" % p)
    icons = [gm1anim.resource_icon(name, 13) for name in gm1anim.RESOURCES]
    check("[%s] 3n2. ресурсы по цветам в панели (7 штук, иконки на месте)" % tag,
          not bad_res and all(i is not None for i in icons)
          and len(gm1anim.RESOURCES) == 7,
          "" if bad_res else "цвета %s, иконки %s"
          % ([p for p in range(gm1map.PLAYER_COUNT)
              if any(days[-1]["res_per"][p])],
             ", ".join(n for n in gm1anim.RESOURCES)))
    for b in bad_res[:5]:
        print("      ", b)

    # Препятствия — из самого сейва (Tile+7, бит 0) и ровно в цвет #44000000:
    # пиксель непроходимой клетки = террейн, затемнённый на альфу 0x44.
    # Смотрим на подложку (`_terrain_image`), а не на кадр: в кадре поверх
    # могут оказаться значки объектов.
    blocked = days[0]["blocked"]
    same_blocked = all(day["blocked"] == blocked for day in days)
    w = days[0]["map_size"]
    scale = 4
    idx = None
    for i in range(w * w):                 # ищем непроходимую клетку 0-го уровня
        if blocked[i]:
            idx = i
            break
    ok_near = False
    got_on = got_off = None
    if idx is not None:
        img_on = gm1anim.Anim(days, scale=scale, show=("obstacles",)) \
            ._terrain_image(0)
        img_off = gm1anim.Anim(days, scale=scale, show=())._terrain_image(0)
        px = ((idx % w) * scale + scale // 2, (idx // w) * scale + scale // 2)
        got_on, got_off = img_on.getpixel(px), img_off.getpixel(px)
        base = gm1anim.TERRAIN_COLORS.get(days[0]["terrain"][idx], (0, 0, 0))
        want = tuple(int(round(c * (1 - 0x44 / 255.0))) for c in base)
        ok_near = (all(abs(a - b) <= 2 for a, b in zip(got_off, base))
                   and all(abs(a - b) <= 2 for a, b in zip(got_on, want)))
    check("[%s] 3e2. непроходимые клетки затемняются полупрозрачным чёрным"
          % tag,
          same_blocked and ok_near
          and gm1anim.BLOCKED_OVERLAY == (0, 0, 0, 0x44),
          "клеток %d из %d, слой %s без слоя %s"
          % (sum(blocked), len(blocked), got_on, got_off))
    # препятствия включены по умолчанию и в CLI, и в окне
    check("[%s] 3e3. препятствия по умолчанию включены" % tag,
          set(gm1anim.LAYERS_DEFAULT) == {"obstacles", "artifacts", "monsters",
                                          "objects"}
          and "obstacles" in gm1anim.Anim(days, scale=4).show,
          "LAYERS_DEFAULT = %s" % ", ".join(gm1anim.LAYERS_DEFAULT))
    # значки слоёв — спрайтами: у артефактов иконка из инвентаря, у монстров
    # первый кадр спрайта с карты. Проверяем две вещи: файлы читаются и кадр
    # меняется, если иконок нет (то есть слой рисуется именно ими, а не
    # прежними звёздочкой и треугольником)
    art_icon = gm1anim.artifact_icon(0, 16)
    mon_icon = gm1anim.creature_map_icon(0, 18)
    # на карте спрайты рисуются 1:1 к пикселям карты (k = scale / 32)
    art_map = gm1anim.artifact_map_sprite(0, 0.5)
    mon_map = gm1anim.creature_map_sprite(0, 0.5)
    mon_map_big = gm1anim.creature_map_sprite(0, 1.0)
    check("[%s] 3f. иконка артефакта и спрайт существа загружаются" % tag,
          art_icon is not None and mon_icon is not None
          and art_map is not None and mon_map is not None
          and gm1anim.artifact_icon(-1, 16) is None
          and gm1anim.creature_map_icon(9999, 18) is None,
          "артефакт %s, существо %s; на карте %s и %s"
          % (art_icon.size if art_icon else None,
             mon_icon.size if mon_icon else None,
             art_map.size if art_map else None,
             mon_map.size if mon_map else None))
    # спрайт на карте — в масштабе карты, а не в «квадрате»: в игре он
    # нарисован пиксель в пиксель (46×60 при клетке 32), то есть на зуме
    # остаётся столько же пикселей, сколько в оригинале
    check("[%s] 3f2. спрайт на карте масштабируется к пикселям карты" % tag,
          mon_map is not None and mon_map_big is not None
          and mon_map_big.width >= 2 * mon_map.width - 1
          and mon_map_big.height >= 2 * mon_map.height - 1
          and mon_map.height < 63,
          "×0.5 %s, ×1.0 %s" % (mon_map.size, mon_map_big.size))
    saved = (gm1anim.artifact_map_sprite, gm1anim.creature_map_sprite)
    try:
        gm1anim.artifact_map_sprite = lambda _aid, _k, **_kw: None
        gm1anim.creature_map_sprite = lambda _cid, _k, **_kw: None
        gm1anim._SPRITES.clear()
        no_icons = gm1anim.Anim(days, scale=BIG).frame(len(days) - 1)
    finally:
        gm1anim.artifact_map_sprite, gm1anim.creature_map_sprite = saved
        gm1anim._SPRITES.clear()
    with_sprites = gm1anim.Anim(days, scale=BIG).frame(len(days) - 1)
    check("[%s] 3g. без спрайтов рисуются прежние звёздочка и треугольник"
          % tag,
          hashlib.md5(no_icons.tobytes()).hexdigest()
          != hashlib.md5(with_sprites.tobytes()).hexdigest(),
          "кадр со спрайтами и без них различается (масштаб %d)" % BIG)
    # 3h. спрайты существ на карте — нативного размера (не вписаны в 32×32),
    # и Titan (41) с Arch Devil (49) не «чёрные квадраты»: первый кадр полосы
    # режется по телу, а не по прозрачным колонкам (тень соседнего кадра
    # смыкается с телом, и наивная нарезка брала от кадра одну колонку).
    sheet = gm1anim._atlas(gm1anim.UNITS_MAP_PATH)
    cell_w, cell_h = gm1anim.units_map_cell()
    bad_cells = []
    for cid in (41, 49):
        cell = sheet.crop((cid * cell_w, 0, (cid + 1) * cell_w, cell_h))
        colors = cell.getcolors(cell_w * cell_h) or []
        opaque = sum(n for n, c in colors if c[3] > 0)
        dark = sum(n for n, c in colors if c[3] > 0 and max(c[:3]) < 45)
        area = float(cell_w * cell_h)
        if opaque / area > 0.9 or dark > 0.6 * max(1, opaque):
            bad_cells.append(cid)
    check("[%s] 3h. спрайты на карте нативного размера, Titan не чёрный" % tag,
          cell_w >= 40 and cell_h >= 40 and not bad_cells,
          "клетка %d×%d, чёрные: %s" % (cell_w, cell_h, bad_cells))

    # 3h2. герои и города — спрайтами из таблиц `hero_map.png` и
    # `town_sprites.png`. Клетка героя — класс (`hero_class`), клетка города —
    # имя дефа из сейва (тот, что нарисовала игра: форт/цитадель/замок).
    hero_spr = gm1anim.hero_map_sprite(0, 0.5)
    hero_spr_big = gm1anim.hero_map_sprite(0, 1.0)
    hero_classes = sorted({h["hero_class"] for day in days
                           for h in day["heroes"] if h["hero_class"]})
    hero_drawn = [c for c in hero_classes
                  if gm1anim.hero_map_sprite(c, 0.5) is not None]
    town_defs = sorted({t["sprite"] for day in days for t in day["towns"]
                        if t.get("sprite")})
    town_drawn = [d for d in town_defs
                  if gm1anim.town_map_sprite(d, 0.5) is not None]
    check("[%s] 3h2. герои и города рисуются спрайтами" % tag,
          hero_spr is not None and hero_spr_big is not None
          and hero_spr_big.width >= 2 * hero_spr.width - 1
          and gm1anim.hero_map_sprite(99, 0.5) is None
          and len(hero_drawn) >= 1 and len(town_drawn) >= 1,
          "герой %s (классы %s → %s), города %d из %d"
          % (hero_spr.size if hero_spr else None, hero_classes, hero_drawn,
             len(town_drawn), len(town_defs)))
    # без этих спрайтов рисуются прежние кружки и квадраты
    saved = (gm1anim.hero_map_sprite, gm1anim.town_map_sprite,
             gm1anim.vw_icon)
    try:
        gm1anim.hero_map_sprite = lambda _cls, _k: None
        gm1anim.town_map_sprite = lambda _name, _k, _o=None: None
        # мелкий масштаб теперь рисуется иконками «просмотра мира» — без них
        # включается прежний кружок/квадрат
        gm1anim.vw_icon = lambda _n, _o, _s, crisp=True: None
        gm1anim._SPRITES.clear()
        no_units = gm1anim.Anim(days, scale=4).frame(len(days) - 1)
    finally:
        (gm1anim.hero_map_sprite, gm1anim.town_map_sprite,
         gm1anim.vw_icon) = saved
        gm1anim._SPRITES.clear()
    check("[%s] 3h3. без спрайтов герой — кружок, город — квадрат" % tag,
          hashlib.md5(no_units.tobytes()).hexdigest()
          != hashlib.md5(frames[-1].tobytes()).hexdigest(),
          "кадр со спрайтами и без них различается")

    # 3h4. шахты — спрайтом под террейн клетки, а владелец — настоящим флагом
    # вместо прежней цветной полоски под городом/шахтой.
    mine_terrains = {gm1map.TERRAIN_NAMES.get(days[0]["terrain"][m["y"] * w
                                                               + m["x"]])
                     for day in days for m in day["mines"]
                     if m["z"] == 0 and m["x"] < w and m["y"] < w}
    mine_resources = sorted({m["resource"] for day in days
                             for m in day["mines"] if m.get("resource")})
    drawn = [r for r in mine_resources
             if gm1anim.mine_map_sprite(r, sorted(mine_terrains)[0], 0.5)
             is not None]
    bad_terrain = [t for t in mine_terrains
                   if t and gm1anim.mine_map_sprite("ore", t, 0.5) is None]
    # флаг владельца на шахте — залитое полотно на самом спрайте: у ничейной
    # шахты полотно серое, у принадлежащей игроку — его цветом
    mine_cell = gm1anim.mine_map_cell("ore", sorted(mine_terrains)[0] or "grass")
    plain_mine = gm1anim.mine_map_sprite("ore", sorted(mine_terrains)[0], 1.0)
    own_mine = gm1anim.mine_map_sprite("ore", sorted(mine_terrains)[0], 1.0, 3)
    masks = gm1anim.flag_masks("mine_sprites")
    check("[%s] 3h4. шахты — спрайтами по террейну, у владельца — флаг" % tag,
          len(drawn) == len(mine_resources) and not bad_terrain
          and gm1anim.mine_map_sprite("nonexistent", "grass", 0.5) is None
          and masks and mine_cell in masks
          and own_mine is not None and plain_mine is not None
          and own_mine.tobytes() != plain_mine.tobytes(),
          "ресурсы %s → %s, полотен на шахтах %d, клетка %s"
          % (mine_resources, drawn, len(masks), mine_cell))
    # без спрайтов шахт рисуется прежний кружок с иконкой ресурса
    saved = (gm1anim.mine_map_sprite, gm1anim.vw_icon)
    try:
        gm1anim.mine_map_sprite = lambda _r, _t, _k, _o=None: None
        gm1anim.vw_icon = lambda _n, _o, _s, crisp=True: None
        gm1anim._SPRITES.clear()
        no_mines = gm1anim.Anim(days, scale=BIG).frame(len(days) - 1)
    finally:
        (gm1anim.mine_map_sprite, gm1anim.vw_icon) = saved
        gm1anim._SPRITES.clear()
    # 3h6. жилища рисуются спрайтами по дефу из сейва (`avgpike0.def` …)
    dwell_defs = sorted({d["sprite"] for day in days for d in day["dwellings"]
                         if d.get("sprite")})
    dwell_drawn = [d for d in dwell_defs
                   if gm1anim.dwelling_map_sprite(d, 0.5) is not None]
    check("[%s] 3h6. жилища — спрайтами по дефу, а не ромбом" % tag,
          dwell_defs and len(dwell_drawn) == len(dwell_defs)
          and gm1anim.dwelling_map_sprite("nonexistent.def", 0.5) is None,
          "жилищ %d, из них со спрайтом %d"
          % (len(dwell_defs), len(dwell_drawn)))
    saved = gm1anim.dwelling_map_sprite
    try:
        gm1anim.dwelling_map_sprite = lambda _n, _k, _o=None: None
        gm1anim._SPRITES.clear()
        no_dwell = gm1anim.Anim(days, scale=BIG).frame(len(days) - 1)
    finally:
        gm1anim.dwelling_map_sprite = saved
        gm1anim._SPRITES.clear()
    full_big = gm1anim.Anim(days, scale=BIG).frame(len(days) - 1)
    check("[%s] 3h7. без спрайтов жилищ — прежний ромб" % tag,
          hashlib.md5(no_dwell.tobytes()).hexdigest()
          != hashlib.md5(full_big.tobytes()).hexdigest(),
          "кадр со спрайтами жилищ и без них различается")

    # 3h8. сокровищницы, утопия и качалки попадают в день и рисуются спрайтом
    kinds = sorted({o["kind"] for day in days for o in day.get("objects") or ()})
    sprite_objects = [o for day in days for o in day.get("objects") or ()
                      if o["kind"] != "portal"]
    obj_defs = sorted({o["def"] for o in sprite_objects})
    obj_drawn = [d for d in obj_defs
                 if gm1anim.object_map_sprite(d, 0.5) is not None]
    check("[%s] 3h8. важные объекты — в дне и со спрайтом" % tag,
          {"bank", "utopia", "booster"} <= set(kinds)
          and len(obj_drawn) == len(obj_defs)
          and gm1anim.object_map_sprite("nonexistent", 0.5) is None
          and all(gm1anim.object_info(d) for d in obj_defs),
          "категории %s, дефов %d, со спрайтом %d"
          % (kinds, len(obj_defs), len(obj_drawn)))
    saved = gm1anim.object_map_sprite
    try:
        gm1anim.object_map_sprite = lambda _n, _k: None
        gm1anim._SPRITES.clear()
        no_obj = gm1anim.Anim(days, scale=BIG).frame(len(days) - 1)
    finally:
        gm1anim.object_map_sprite = saved
        gm1anim._SPRITES.clear()
    check("[%s] 3h9. без спрайтов объектов их не видно" % tag,
          hashlib.md5(no_obj.tobytes()).hexdigest()
          != hashlib.md5(full_big.tobytes()).hexdigest(),
          "кадр с объектами и без них различается")

    # 3h10. мелкий масштаб — иконки «просмотра мира» (VwSymbol): шахты по
    # ресурсу, каждая в цвете владельца (8 цветов + нейтральный набор)
    meta = gm1anim.vw_icons()
    resources = ("wood", "mercury", "ore", "sulfur", "crystal", "gem", "gold")
    mine_icons = [gm1anim.vw_icon("mine_%s" % r, 0, 16) for r in resources]
    owner_icons = [gm1anim.vw_icon("mine_wood", p, 16) for p in range(8)]
    neutral = gm1anim.vw_icon("mine_wood", 0xFF, 16)
    check("[%s] 3h10. иконки просмотра мира: 7 шахт, 9 наборов (8 цветов + "
          "нейтральный)" % tag,
          meta.get("per_player") == 7 and meta.get("players") == 9
          and len(meta.get("icons") or ()) == 7
          and all(i is not None for i in mine_icons)
          and all(i is not None for i in owner_icons)
          and len({i.tobytes() for i in owner_icons if i}) == 8
          and neutral is not None
          and neutral.tobytes() not in {i.tobytes() for i in owner_icons if i}
          and gm1anim.vw_icon("nonexistent", 0, 16) is None,
          "per_player %s, наборов %s, иконки шахт %s"
          % (meta.get("per_player"), meta.get("players"), len(mine_icons)))
    saved = gm1anim.vw_icon
    try:
        gm1anim.vw_icon = lambda _n, _o, _s, crisp=True: None
        gm1anim._SPRITES.clear()
        no_icons = gm1anim.Anim(days, scale=4).frame(len(days) - 1)
    finally:
        gm1anim.vw_icon = saved
        gm1anim._SPRITES.clear()
    check("[%s] 3h11. без иконок на мелком масштабе — спрайты" % tag,
          hashlib.md5(no_icons.tobytes()).hexdigest()
          != hashlib.md5(frames[-1].tobytes()).hexdigest(),
          "кадр с иконками и без них различается")

    # 3h12. полотно флага на городе и жилище заливается цветом владельца:
    # меняются только пиксели маски, и спрайт с владельцем отличается от
    # ничейного
    bad = []
    checked = 0
    missed = []
    for kind, name, table, sprite_of in (
            ("город", town_defs, "town_sprites", gm1anim.town_map_sprite),
            ("жилище", dwell_defs, "dwelling_sprites",
             gm1anim.dwelling_map_sprite)):
        masks = gm1anim.flag_masks(table)
        for item in name:
            stem = item.lower().replace(".def", "")
            index = (gm1anim.town_sprites().get(stem) if table == "town_sprites"
                     else gm1anim.dwelling_sprites().get(stem))
            plain = sprite_of(item, 1.0)
            own = sprite_of(item, 1.0, 3)
            if plain is None or own is None:
                continue
            boxes = masks.get(index)
            if not boxes:
                # полотно не нашлось (чёрное на чёрном, закрыто соседями) —
                # такие клетки перечислены в data/README.md, флаг у них
                # остаётся как нарисован в спрайте
                missed.append(item)
                continue
            checked += 1
            diff = [i for i, (a, b) in enumerate(zip(plain.getdata(),
                                                     own.getdata())) if a != b]
            allowed = set()
            for x0, y0, _w, _h, rows in boxes:
                for dy, row in enumerate(rows):
                    for dx, ch in enumerate(row):
                        if ch == "#":
                            allowed.add((y0 + dy) * own.width + x0 + dx)
            outside = [i for i in diff if i not in allowed]
            if not diff or outside:
                bad.append((kind, item, "мимо маски: %d" % len(outside)))
    check("[%s] 3h12. у города и жилища флаг залит цветом владельца" % tag,
          not bad and checked > 0 and len(missed) <= 3,
          "проверено %d спрайтов, без полотна %s, мимо: %s"
          % (checked, missed, bad[:3]))

    # 3h12b. у города закрашиваются оба флага (у «столицы» — три): второй
    # флаг нарисован клином вправо, древко у него слева, и раньше он терялся
    town_masks = gm1anim.flag_masks("town_sprites")
    single = sorted(name for name, index in gm1anim.town_sprites().items()
                    if len(town_masks.get(index) or ()) < 2)
    check("[%s] 3h12b. у города закрашены оба флага" % tag,
          not single and len(town_masks) == len(gm1anim.town_sprites()),
          "городов с одним полотном: %s, полотен всего %d"
          % (single[:5], sum(len(v) for v in town_masks.values())))

    big_frame = gm1anim.Anim(days, scale=BIG).frame(len(days) - 1)
    check("[%s] 3h5. без спрайтов шахт — прежний кружок" % tag,
          hashlib.md5(no_mines.tobytes()).hexdigest()
          != hashlib.md5(big_frame.tobytes()).hexdigest(),
          "без шахт кадр другой")

    # 3h5b. цвет полотна флага — из спрайтов AdventureFlags (`data/flags.png`):
    # восемь разных плоских цветов по номерам игроков; ничейный объект
    # (owner 0xFF / None) — серый, как значок нейтрального города в vwmarks
    colors = [gm1anim.flag_color(p) for p in range(8)]
    neutral_rgb = gm1anim.flag_color(0xFF)
    check("[%s] 3h5b. цвет флага берётся из спрайтов флагов" % tag,
          len({c for c in colors if c}) == 8
          and neutral_rgb is not None and neutral_rgb not in colors
          and max(neutral_rgb) - min(neutral_rgb) <= 12
          and gm1anim.flag_color(None) == neutral_rgb
          and gm1anim.player_flag(0xFF) is None
          and gm1anim.player_flag(3) == 3,
          "цвета: %s, ничейный %s" % (colors, neutral_rgb))

    # 3h13. Рамка подсветки и горячая зона — по видимому содержимому спрайта,
    # а не по клетке таблицы: у городов, жилищ и сокровищниц клетка одна на
    # все спрайты (192×192, 160×137, 196×141), и обводка по ней выходила
    # вдвое-втрое больше самой картинки.
    boxes = []
    for name in town_defs[:4]:
        spr = gm1anim.town_map_sprite(name, 1.0)
        if spr is not None:
            boxes.append((spr.size, gm1anim.sprite_box(spr)))
    for name in dwell_defs[:4]:
        spr = gm1anim.dwelling_map_sprite(name, 0.5)
        if spr is not None:
            boxes.append((spr.size, gm1anim.sprite_box(spr)))
    for name in [o["def"] for o in sprite_objects[:4]]:
        spr = gm1anim.object_map_sprite(name, 1.0)
        if spr is not None:
            boxes.append((spr.size, gm1anim.sprite_box(spr)))
    tight = [b for size, b in boxes
             if 0 <= b[0] and 0 <= b[1] and b[0] + b[2] <= size[0]
             and b[1] + b[3] <= size[1] and (b[2], b[3]) != size]
    check("[%s] 3h13. клетка значков обводится по содержимому" % tag,
          bool(boxes) and len(tight) == len(boxes),
          "спрайтов %d, все с полями внутри клетки" % len(boxes))

    # 3h14. флаг героя — спрайт флагов 13×20 при клетке 32, зеркалённый:
    # полотно слева, древко — две правые колонки (как в игре над головой)
    hero_flag = gm1anim.hero_flag_sprite(0, 1.0)
    anchor = gm1anim.hero_flag_anchor(0)
    pole = []
    if hero_flag is not None:
        px = hero_flag.load()
        # зеркалённая клетка: древко прижато к правому краю, слева — полотно
        pole = [all(px[hero_flag.width - 1, y][3] >= 200
                    for y in range(hero_flag.height)),
                any(px[0, y][3] < 200 for y in range(hero_flag.height))]
    check("[%s] 3h14. флаг героя — 13×20, древком на пустое древко" % tag,
          hero_flag is not None and hero_flag.size == (13, 20)
          and all(pole) and anchor is not None
          and gm1anim.hero_flag_sprite(0, 2.0).size == (26, 40),
          "флаг %s, древко справа %s, якорь %s"
          % (hero_flag.size if hero_flag else None, pole, anchor))

    # 3h15. жилища Башни и алтарь желаний (HotA 1.8): раньше у них не было
    # спрайта и на карте оставался ромб с уровнем
    tower_defs = ("avgmage0", "avggarg0", "avggrem0", "avggeni0", "avgnaga0",
                  "avgtitn0")
    missing = [d for d in tower_defs
               if gm1anim.dwelling_map_sprite(d + ".def", 0.5) is None]
    colonnade = gm1anim.object_info("avsmgarn.def")
    check("[%s] 3h15. у жилищ Башни и колизея HotA есть спрайты" % tag,
          not missing and colonnade is not None
          and gm1anim.object_map_sprite("avsmgarn.def", 0.5) is not None,
          "нет спрайта: %s; колизей: %s"
          % (missing, colonnade and colonnade["ru"]))

    # 3h16. призраки: собранный вчера артефакт и убитый монстр ещё день
    # рисуются полупрозрачными (30 %) — видно, что именно забрали
    ghost_counts = [len(anim.ghosts(i).get("artifacts") or ())
                    + len(anim.ghosts(i).get("monsters") or ())
                    for i in range(1, len(days))]
    ghost_anim = gm1anim.Anim(days, scale=BIG)
    with_ghosts = ghost_anim.frame(1)
    ghost_anim._ghost_cache[1] = {"artifacts": [], "monsters": []}
    without_ghosts = ghost_anim.frame(1)
    check("[%s] 3h16. что исчезло в этот день — видно полупрозрачным" % tag,
          any(ghost_counts) and anim.ghosts(0) == {}
          and with_ghosts.tobytes() != without_ghosts.tobytes(),
          "исчезло по дням: %s" % ghost_counts)

    # 3h17. число существ — мелким белым текстом под спрайтом; на мелком
    # масштабе его нет (там вместо спрайтов точка)
    saved_count = gm1anim.Anim._paste_count
    try:
        big_with = gm1anim.Anim(days, scale=BIG).frame(0)
        gm1anim.Anim._paste_count = lambda *a, **k: None
        gm1anim._SPRITES.clear()
        big_without = gm1anim.Anim(days, scale=BIG).frame(0)
        # обратно именно staticmethod: у класса это обычная функция, и без
        # обёртки она станет методом, которому передаётся ещё и self
        gm1anim.Anim._paste_count = staticmethod(saved_count)
        gm1anim._SPRITES.clear()
        small_with = gm1anim.Anim(days, scale=4).frame(0)
        gm1anim.Anim._paste_count = lambda *a, **k: None
        gm1anim._SPRITES.clear()
        small_without = gm1anim.Anim(days, scale=4).frame(0)
    finally:
        gm1anim.Anim._paste_count = staticmethod(saved_count)
        gm1anim._SPRITES.clear()
    counts = [m["count"] for day in days for m in day["monsters"] if m.get("count")]
    check("[%s] 3h17. число существ под спрайтом, на мелком масштабе — нет" % tag,
          bool(counts)
          and big_with.tobytes() != big_without.tobytes()
          and small_with.tobytes() == small_without.tobytes(),
          "отрядов с числом %d, крупный кадр меняется, мелкий — нет"
          % len(counts))

    # 3h18. мельче 10 px на клетку считается ПО ЭКРАНУ: если кадр сжимается
    # при показе (`view_factor`), спрайты заменяются значками, и числа
    # существ прячутся. Иначе в окне на весь экран карта 108×108 рисуется
    # 10 px на клетку и показывается 8.6 — спрайты жилищ закрывают всё.
    eff_big = gm1anim.Anim(days, scale=BIG).frame(0)
    eff_anim = gm1anim.Anim(days, scale=BIG, view_factor=0.5)
    eff_small = eff_anim.frame(0)
    crit = (not gm1anim.Anim(days, scale=BIG).small(BIG)
            and gm1anim.Anim(days, scale=BIG, view_factor=0.5).small(BIG)
            and big_frame.width == eff_big.width)
    saved_count2 = gm1anim.Anim._paste_count
    try:
        gm1anim.Anim._paste_count = lambda *a, **k: None
        gm1anim._SPRITES.clear()
        eff_no_count = gm1anim.Anim(days, scale=BIG,
                                    view_factor=0.5).frame(0)
        gm1anim._SPRITES.clear()
    finally:
        gm1anim.Anim._paste_count = staticmethod(saved_count2)
        gm1anim._SPRITES.clear()
    check("[%s] 3h18. мелкий масштаб — по пикселям на клетку на экране" % tag,
          crit and eff_small.tobytes() != eff_big.tobytes()
          and eff_no_count.tobytes() == eff_small.tobytes(),
          "view_factor 0.5: значки вместо спрайтов, числа уже скрыты")

    # 3h19. у всех жилищ, которые встречаются в сейвах, есть спрайт: добавлены
    # логова василиска (`avgbasl0`), голема (`avggolm0`, тип объекта 20) и
    # элементалей воздуха (`avgelem0`, тоже тип 20)
    new_defs = ("avgbasl0", "avggolm0", "avgelem0")
    no_sprite = [d for d in new_defs
                 if gm1anim.dwelling_map_sprite(d + ".def", 0.5) is None]
    table = gm1anim.dwelling_sprites()
    # у фабрики големов (`avggolm0`) на спрайте только пустые древки —
    # полотна нет, красить нечего (см. data/README.md)
    masks = gm1anim.flag_masks("dwelling_sprites")
    no_mask = [d for d in ("avgbasl0", "avgelem0")
               if table.get(d) not in masks]
    check("[%s] 3h19. жилища василиска, голема и элементалей — спрайтами" % tag,
          20 in gm1anim.DWELLING_OBJECTS and not no_sprite
          and not no_mask and len(table) >= 77,
          "нет спрайта: %s, без полотна флага: %s, жилищ в таблице %d"
          % (no_sprite, no_mask, len(table)))

    # 3h20. строка ресурсов занимает всю ширину панели (как графики под ней),
    # а не жмётся в левый край, и цифры при этом крупнее прежних 12 px
    res_anim = gm1anim.Anim(days, scale=BIG, panel_w=560)
    res_scene = res_anim.scene_at(float(len(days) - 1))
    res_img = Image.new("RGB", (res_anim.panel_w, 400), gm1anim.PANEL_BG)
    res_draw = ImageDraw.Draw(res_img)
    res_width = res_anim.panel_w - 16
    res_y1 = res_anim._draw_resources(res_img, res_draw, 8, 10, res_width,
                                     res_scene)
    res_px = res_img.load()
    text_rgb = tuple(gm1anim.TEXT)
    right = 0
    for x in range(res_img.width - 1, 0, -1):
        if any(res_px[x, y] == text_rgb for y in range(10, res_y1)):
            right = x
            break
    res_rows = [p for p in range(len(res_scene.get("res_per") or []))
                if any(res_scene["res_per"][p])]
    step = (res_y1 - 10 - 13) / float(max(1, len(res_rows)))
    check("[%s] 3h20. строка ресурсов — во всю ширину панели" % tag,
          bool(res_rows) and right >= res_img.width * 0.95
          and step >= 20,
          "правый край %d из %d, шаг строки %.0f px, цветов %d"
          % (right, res_img.width, step, len(res_rows)))

    # 3i. свиток заклинания рисуется с заклинанием, которое в нём лежит
    # (в выгрузке вики такой иконки нет — берём спрайт заклинания из Spellbon)
    scroll_shield = gm1anim.artifact_icon(1, 38, 27)
    scroll_clone = gm1anim.artifact_icon(1, 38, 65)
    scroll_plain = gm1anim.artifact_icon(1, 38)
    check("[%s] 3i. у свитка на иконке своё заклинание" % tag,
          None not in (scroll_shield, scroll_clone, scroll_plain)
          and scroll_shield.tobytes() != scroll_clone.tobytes()
          and scroll_shield.tobytes() != scroll_plain.tobytes(),
          "Shield %s, Clone %s, без заклинания %s"
          % (scroll_shield.size, scroll_clone.size, scroll_plain.size))
    # 3j. кусок карты в масштабе кадра — тот же кадр пиксель в пиксель: на
    # этом стоит зум в окне-плеере (оно просит у Anim видимую часть карты в
    # масштабе зума, а не растягивает готовый кадр)
    zoom_anim = gm1anim.Anim(days[:1], scale=4, level="both")
    zoom_scene = zoom_anim.scene_at(0.0)
    zoom_frame = zoom_anim.frame(0)
    same = []
    for i, lvl in enumerate(zoom_anim.shown):
        view = zoom_anim.map_view(zoom_scene, lvl, zoom_anim.scale, 0, 0,
                                  zoom_anim.w, zoom_anim.w, 0)
        part = zoom_frame.crop((i * zoom_anim.w * zoom_anim.scale,
                                zoom_anim.header_h,
                                (i + 1) * zoom_anim.w * zoom_anim.scale,
                                zoom_anim.header_h
                                + zoom_anim.w * zoom_anim.scale))
        same.append(view.tobytes() == part.tobytes())
    check("[%s] 3j. кусок карты в масштабе кадра = кадр пиксель в пиксель" % tag,
          all(same), "уровней %d: %s" % (len(same), same))
    # 3h21. значки «просмотра мира» (флаг города, щит героя, звезда
    # артефакта): на мелком масштабе они вместо квадрата/кружка/золотой звезды
    marks = gm1anim.vw_marks()
    flags = [gm1anim.vw_mark("flag", p, 16) for p in range(8)]
    shields = [gm1anim.vw_mark("shield", p, 16) for p in range(8)]
    star = gm1anim.vw_mark("star", None, 16)
    neutral = gm1anim.vw_mark("flag", 0xFF, 16)
    # полоса склеена парами «флаг, щит» на цвет, звезда — последняя клетка:
    # проверяем, что у каждого цвета флаг и щит разные (при старой раскладке
    # «9 флагов, потом 9 щитов» у синего города был красный щит)
    pairs_ok = all(a is not None and b is not None
                   and a.tobytes() != b.tobytes()
                   for a, b in zip(flags, shields))
    neutral_shield = gm1anim.vw_mark("shield", 0xFF, 16)

    def greyish(img):
        """Серый ли значок: полотно серое (кроме золотого древка у флага)."""
        if img is None:
            return False
        px = img.load()
        cols = [px[x, y] for y in range(img.height) for x in range(img.width)
                if px[x, y][3] >= 200]
        grey = [c for c in cols if max(c[:3]) - min(c[:3]) <= 12]
        return bool(cols) and len(grey) >= 0.5 * len(cols)

    check("[%s] 3h21. значки городов/героев/артефактов: 9 цветов и звезда"
          % tag,
          marks.get("kinds") == ["flag", "shield", "star"]
          and marks.get("per_color") == 2
          and marks.get("players") == 9
          and all(i is not None for i in flags + shields)
          and len({i.tobytes() for i in flags if i}) == 8
          and len({i.tobytes() for i in shields if i}) == 8
          and pairs_ok
          and star is not None and neutral is not None
          and neutral.tobytes() not in {i.tobytes() for i in flags if i}
          and greyish(neutral) and greyish(neutral_shield)
          and gm1anim.vw_mark("nonexistent", 0, 16) is None,
          "клеток на цвет %s, цветов %s, флаг и щит пары %s"
          % (marks.get("per_color"), marks.get("players"), pairs_ok))
    saved_mark = gm1anim.vw_mark
    try:
        gm1anim.vw_mark = lambda *a, **k: None
        gm1anim._SPRITES.clear()
        no_marks = gm1anim.Anim(days, scale=4).frame(len(days) - 1)
    finally:
        gm1anim.vw_mark = saved_mark
        gm1anim._SPRITES.clear()
    check("[%s] 3h21b. без значков на мелком масштабе — прежние фигуры" % tag,
          hashlib.md5(no_marks.tobytes()).hexdigest()
          != hashlib.md5(frames[-1].tobytes()).hexdigest(),
          "кадр со значками и без них различается")

    # 3h22. на мелком масштабе точка отряда — ровно одна клетка в диаметре
    # (было 1.2 клетки: при 6–9 px на клетку отряды сливались в пятна)
    small_radii = {s: gm1anim.marker_radius("monster", s)
                   for s in (4, 5, 8, 9)}
    check("[%s] 3h22. точка отряда на мелком масштабе — с клетку" % tag,
          all(abs(2 * r - s) <= 1 for s, r in small_radii.items())
          and gm1anim.marker_radius("monster", BIG) >= int(BIG * 0.9),
          "радиусы: 4→%d, 8→%d, 9→%d, %d→%d"
          % (gm1anim.marker_radius("monster", 4),
             gm1anim.marker_radius("monster", 8),
             gm1anim.marker_radius("monster", 9), BIG,
             gm1anim.marker_radius("monster", BIG)))

    # 3h22b. значок монстра на границе мелкого масштаба: радиус считается
    # по тому же признаку, что и сам значок (с учётом `view_factor`), иначе
    # при 10 px/клетку кружок выходил диаметром в две клетки.
    edge = gm1anim.Anim(days, scale=gm1anim.VW_ICON_MAX_S, view_factor=0.86)
    edge_scene = edge.scene_at(float(len(days) - 1))
    s_edge = edge.display_scale(1.0)
    edge_places = edge.places(edge_scene, 0, len(days) - 1, s_edge, 0,
                              edge.header_h)
    edge_mons = [p for p in edge_places if p["kind"] == "monster"]
    want_r = gm1anim.marker_radius("monster", s_edge, edge.small(s_edge))
    check("[%s] 3h22b. точка отряда на границе мелкого масштаба — с клетку"
          % tag,
          (not edge_mons
           or all(p["spr"].width == 2 * want_r + 3 for p in edge_mons)),
          "точек %d, радиус %d, клетка %.1f px"
          % (len(edge_mons), want_r, s_edge))

    # 3h23. сокровищницы (важные объекты) — отключаемый слой
    parse_ok = (gm1anim.parse_layers("objects") == {"objects"}
                and gm1anim.parse_layers(
                    ",".join(gm1anim.LAYERS_DEFAULT)) == set(
                        gm1anim.LAYERS_DEFAULT))
    obj_day = next((d for d in days if d.get("objects")), None)
    picture = ""
    same = True
    empty = True
    if obj_day is not None:
        with_obj = gm1anim.Anim(days, scale=BIG).frame(len(days) - 1)
        without = gm1anim.Anim(days, scale=BIG, show=("obstacles", "artifacts",
                                                      "monsters")).frame(
            len(days) - 1)
        same = with_obj.tobytes() != without.tobytes()
        scene = gm1anim.Anim(days, scale=BIG).scene_at(float(len(days) - 1))
        hidden = gm1anim.Anim(days, scale=BIG,
                              show=("obstacles", "artifacts", "monsters"))
        empty = not [p for p in hidden.places(scene, 0, len(days) - 1, BIG, 0, 0)
                     if p["kind"] == "object"]
        picture = "объектов в дне %d" % len(obj_day["objects"])
    check("[%s] 3h23. сокровищницы выключаются отдельным слоем" % tag,
          parse_ok and "objects" in gm1anim.LAYERS_DEFAULT and same and empty,
          "слой есть в умолчаниях, кадр меняется; %s" % picture)

    # 3h24. силуэт спрайта для горячих зон: он меньше bbox, а прозрачные
    # поля клетки в него не попадают
    mask_ok = []
    sprites = [gm1anim.town_map_sprite(name, 1.0) for name in town_defs]
    sprites = [spr for spr in sprites if spr is not None][:3]
    if not sprites:                        # города без спрайтов — жилища
        sprites = [gm1anim.dwelling_map_sprite(name, 1.0)
                   for name in dwell_defs]
        sprites = [spr for spr in sprites if spr is not None][:3]
    for spr in sprites:
        mask = gm1anim.sprite_mask(spr)
        dx, dy, w, h, rows = mask
        filled = sum(x1 - x0 for row in rows for x0, x1 in row)
        corners = [gm1anim.mask_hit(mask, dx, dy),
                   gm1anim.mask_hit(mask, dx + w - 1, dy),
                   gm1anim.mask_hit(mask, dx, dy + h - 1),
                   gm1anim.mask_hit(mask, dx + w - 1, dy + h - 1)]
        inside = any(gm1anim.mask_hit(mask, (x0 + x1) // 2, dy + i)
                     for i, row in enumerate(rows) for x0, x1 in row)
        mask_ok.append(0 < filled < w * h and not any(corners) and inside)
    check("[%s] 3h24. силуэт спрайта уже bbox, углы за клетку не цепляют"
          % tag, bool(mask_ok) and all(mask_ok),
          "спрайтов проверено %d" % len(mask_ok))

    # 3h25. `places` — общая раскладка кадра и горячих зон: у каждого вида
    # объекта есть картинка и позиция, а выключенный слой в неё не попадает
    place_anim = gm1anim.Anim(days, scale=BIG)
    place_scene = place_anim.scene_at(float(len(days) - 1))
    placed = place_anim.places(place_scene, 0, len(days) - 1, BIG, 0,
                              place_anim.header_h)
    kinds_placed = {p["kind"] for p in placed}
    bad_place = [p for p in placed
                 if p["spr"] is None or len(p["pos"]) != 2]
    hidden_mon = [p for p in gm1anim.Anim(
        days, scale=BIG, show=("obstacles",)).places(place_scene, 0,
                                                     len(days) - 1, BIG, 0,
                                                     place_anim.header_h)
        if p["kind"] in ("artifact", "monster", "object")]
    check("[%s] 3h25. places(): что нарисовано, то и в горячей зоне" % tag,
          {"mine", "town", "hero", "dwelling"} <= kinds_placed
          and not bad_place and not hidden_mon,
          "видов %d, без картинки %d, скрытых попало %d"
          % (len(kinds_placed), len(bad_place), len(hidden_mon)))

    one = gm1anim.Anim(days, scale=4, level="both", player="0")
    check("[%s] 5. туман убран: карта целиком, --player ни на что не влияет"
          % tag,
          ("fog" not in days[0]
           and one.frame(1).tobytes() == frames[1].tobytes()),
          "кадров с затемнением: %d"
          % sum(1 for d in days if "fog" in d))

    # --- кадры через CLI + детерминированность; видео выключено совсем
    out_dir = os.path.join(WORK, tag + "-cli")
    shutil.rmtree(out_dir, ignore_errors=True)
    os.makedirs(out_dir, exist_ok=True)
    frames_dir = os.path.join(out_dir, "frames")
    def cli(out_path, frames_path):
        # --quiet в конце: добавлять что-то после него нельзя, поэтому
        # дополнительные флаги вставляются перед ним (см. вызов ниже)
        args = [sys.executable, os.path.join(HERE, "gm1anim.py"), saves_dir,
                "--from", os.path.basename(saves[0])[:-4],
                "--to", os.path.basename(saves[-1])[:-4],
                "--frames", frames_path, "--fps", "6", "--scale", "4"]
        if out_path:
            args += ["--out", out_path]
        return args + ["--quiet"]

    # 4. видео выключено: --out отказывает, кадры собираются
    mp4 = os.path.join(out_dir, "clip.mp4")
    r0 = subprocess.run(cli(mp4, os.path.join(out_dir, "noframes")),
                        capture_output=True, text=True)
    check("[%s] 4. сборка видео выключена (VIDEO_ENABLED = False)" % tag,
          gm1anim.VIDEO_ENABLED is False and r0.returncode == 2
          and not os.path.exists(mp4) and "выключена" in r0.stderr,
          "код %d, mp4 нет, в stderr — причина" % r0.returncode)
    r1 = subprocess.run(cli(None, frames_dir), capture_output=True, text=True)
    ok = r1.returncode == 0 and glob.glob(os.path.join(frames_dir, "*.png"))
    check("[%s] 4b. кадры PNG по-прежнему собираются" % tag, bool(ok),
          "кадров %d" % len(glob.glob(os.path.join(frames_dir, "*.png"))))

    # детерминированность: второй прогон в другие файлы
    frames_dir2 = os.path.join(out_dir, "frames2")
    r2 = subprocess.run(cli(None, frames_dir2), capture_output=True, text=True)
    same = True
    detail = ""
    if r2.returncode != 0:
        same, detail = False, "второй прогон упал: %s" % r2.stderr[-200:]
    else:
        a = sorted(glob.glob(os.path.join(frames_dir, "*.png")))
        b = sorted(glob.glob(os.path.join(frames_dir2, "*.png")))
        if len(a) != len(b) or not a:
            same, detail = False, "кадров %d и %d" % (len(a), len(b))
        else:
            diff = [os.path.basename(x) for x, y in zip(a, b) if md5(x) != md5(y)]
            same = not diff
            detail = "побайтово те же %d PNG" % len(a) if same else \
                "различаются: %s" % diff[:3]
    check("[%s] 6. детерминированность (два прогона = одни кадры)" % tag,
          same, detail)

    # --- анимация внутри дня (gm1timeline) ---------------------------------
    same_day = all(anim.frame_at(float(i)).tobytes() == frames[i].tobytes()
                   for i in range(len(days)))
    check("[%s] 8. целая позиция ленты = статичный кадр дня" % tag, same_day)
    if len(days) > 1:
        half = anim.frame_at(0.5)
        check("[%s] 9. середина дня не похожа ни на один из соседних дней"
              % tag,
              half.tobytes() != frames[0].tobytes()
              and half.tobytes() != frames[1].tobytes())
        check("[%s] 10. день длится по скорости героев" % tag,
              all(anim.day_seconds(i) > 0 for i in range(1, len(days))),
              "дни: %s с" % [round(anim.day_seconds(i), 1)
                             for i in range(1, len(days))])
    # плавная лента: кадров на день больше одного (на ней стоит будущее
    # проигрывание, когда его включат; сейчас это только --frames)
    smooth_dir = os.path.join(out_dir, "smooth")
    r3 = subprocess.run(cli(None, smooth_dir)[:-1]
                        + ["--frames-per-day", "3", "--quiet"],
                        capture_output=True, text=True)
    want_frames = (len(days) - 1) * 3 + 1
    got_frames = sorted(glob.glob(os.path.join(smooth_dir, "*.png")))
    check("[%s] 11. --frames-per-day N даёт N кадров на день" % tag,
          r3.returncode == 0 and len(got_frames) == want_frames,
          "кадров %d (ждали %d)" % (len(got_frames), want_frames))
    inside = []
    if len(got_frames) >= 3:
        inside = [md5(got_frames[0]) != md5(got_frames[1]),
                  md5(got_frames[1]) != md5(got_frames[2])]
    check("[%s] 12. внутри дня кадры разные (герои едут)" % tag,
          all(inside), "кадры 1–3 совпадают/различаются: %s" % inside)
    if r3.returncode != 0:
        print(r3.stderr[-600:])
    print()


def test_draw_order(label, saves_dir):
    """14. Спрайты рисуются по возрастанию низа: кто ниже — тот поверх.

    `Anim.places` отдаёт объекты в том порядке, в каком `_draw_map` их кладёт
    на кадр. Раньше порядок был жёстко по слоям (артефакты и отряды → объекты
    → шахты → жилища → города → герои), и герой, стоящий выше города,
    оказывался нарисован поверх него. Теперь список отсортирован по низу
    спрайта, а герой сравнивается с городом наравне с остальными.
    """
    tag = label.split()[0]
    saves = gm1anim.list_saves(saves_dir, None, None)[:2]
    days = [gm1anim.extract_day(p) for p in saves]
    anim = gm1anim.Anim(days, scale=4, level="both")
    day_no = len(days) - 1
    scene = anim.scene_at(float(day_no))

    def bottom(item):
        return item["pos"][1] + item["spr"].height

    bad_sort, bad_pairs = [], []
    hero_above = hero_below = 0
    for lvl in anim.shown:
        items = anim.places(scene, lvl, day_no, anim.scale, 0, anim.header_h)
        items = [it for it in items
                 if it.get("spr") is not None and it.get("pos") is not None]
        lows = [bottom(it) for it in items]
        if lows != sorted(lows):
            bad_sort.append(lvl)
        order = {id(it): i for i, it in enumerate(items)}
        towns = [it for it in items if it["kind"] == "town"]
        for hero in (it for it in items if it["kind"] == "hero"):
            for town in towns:
                # равный низ — не спор: там решает прежний порядок слоёв
                if abs(bottom(hero) - bottom(town)) < 1:
                    continue
                if bottom(hero) > bottom(town):
                    hero_below += 1
                else:
                    hero_above += 1
                if (bottom(hero) > bottom(town)) != \
                        (order[id(hero)] > order[id(town)]):
                    bad_pairs.append("lvl %d: герой %s, город %s"
                                     % (lvl, bottom(hero), bottom(town)))

    check("[%s] 14. спрайты по возрастанию низа (кто ниже — тот поверх)" % tag,
          not bad_sort and not bad_pairs,
          "уровни не по порядку: %s; пар герой/город %d (ниже %d, выше %d)"
          % (bad_sort, len(bad_pairs), hero_below, hero_above))
    for b in bad_pairs[:3]:
        print("      ", b)


def test_portal_markers():
    path = os.path.join(REPO, "examples", "saves", "new", "111.GM1")
    day = gm1anim.extract_day(path)
    portals = [o for o in day["objects"] if o["kind"] == "portal"]
    expected = {(71, 54, 0), (3, 18, 1), (54, 74, 0), (98, 93, 1)}
    check("монолиты из сейва на обоих уровнях",
          {(o["x"], o["y"], o["z"]) for o in portals} == expected
          and all(o["type"] == 45 for o in portals))

    anim = gm1anim.Anim([day], scale=4, show=("objects",))
    for scale in (4, BIG):
        placements = [p for lvl in anim.shown
                      for p in anim.places(day, lvl, 0, scale, 0, 0)
                      if p["kind"] == "object" and p["data"].get("kind") == "portal"]
        visible = {(p["data"]["x"], p["data"]["y"], p["data"]["z"])
                   for p in placements if p["spr"] is not None}
        check("видны все монолиты, %d px/клетку" % scale, visible == expected)
        sprites = [gm1anim.object_map_sprite(p["data"]["def"], scale / gm1anim.MAP_TILE)
                   for p in placements]
        check("спрайты монолитов соответствуют масштабу %d px/клетку" % scale,
              all(sprite is not None and (p["spr"] is sprite) == (scale == BIG)
                  for p, sprite in zip(placements, sprites)))

    anim.show.clear()
    check("слой объектов управляет видимостью переходов",
          all(p["data"].get("kind") != "portal"
              for lvl in anim.shown for p in anim.places(day, lvl, 0, 4, 0, 0)))


def test_trail_levels():
    """13. Стрелки хода — только на своём уровне, а не на обоих сразу.

    События `move` уровня не хранят: z берётся из героя
    (`gm1anim.extract_day`) и едет в `trails` (`gm1timeline.static_scene`,
    `gm1timeline.scene`), а кадр (`gm1anim._draw_map`) рисует отрезок только
    на том уровне, где стоит герой. Проверка на двухуровневой карте: путь
    героя с z=0 не появляется в колонке уровня 1, а тот же путь с z=1 —
    в колонке уровня 0.
    """
    name = "13. стрелка хода только на своём уровне"
    days = None
    for _label, folder in CORPUS:
        saves = gm1anim.list_saves(folder, None, None)[:2] \
            if os.path.isdir(folder) else []
        if len(saves) < 2:
            continue
        pair = [gm1anim.extract_day(p) for p in saves]
        if pair[0]["levels"] == 2 and pair[1]["moves"]:
            days = pair
            break
    if days is None:
        check(name, False, "нет пары сейвов двухуровневой карты с ходами")
        return
    prev, day = days

    def render(second):
        return gm1anim.Anim([prev, second], scale=4, level="both")

    # кадр без стрелок — база для сравнения: разница покажет, где они легли
    plain = render(dict(day, moves=[]))
    base = plain.frame_at(1)
    cols_px = day["map_size"] * 4
    top = plain.header_h               # карта начинается под шапкой

    def columns(img):
        """Сколько пикселей разницы в колонке каждого уровня."""
        px = ImageChops.difference(img.convert("RGB"),
                                   base.convert("RGB")).load()
        out = [0] * len(plain.shown)
        for y in range(top, top + cols_px):
            for x in range(cols_px * len(out)):
                if px[x, y] != (0, 0, 0):
                    out[x // cols_px] += 1
        return out

    under = dict(day, moves=[dict(mv, z=1) for mv in day["moves"]])
    ground, deep = columns(render(day).frame_at(1)), \
        columns(render(under).frame_at(1))
    check(name, ground[0] > 0 and ground[1] == 0
          and deep[1] > 0 and deep[0] == 0,
          "z=0: %s, z=1: %s (пикселей по уровням)" % (ground, deep))


def test_buried_grail():
    path = os.path.join(REPO, "examples", "saves", "new", "111.GM1")
    res = gm1map.parse_save(path)
    day = gm1anim.extract_day(path)
    check("Грааль читается из сейва", gm1map.buried_grail(res) == (21, 91, 0)
          and day.get("grail") == {"x": 21, "y": 91, "z": 0,
                                  "artifact": 2, "name": "Грааль"})
    raw = bytearray(res["raw"])
    offset = res["game_tail"]["offset"]
    raw[offset + 8] = 0
    check("после раскопки Грааль отсутствует",
          gm1map.buried_grail(dict(res, raw=raw)) is None)
    raw[offset + 8] = 1
    raw[offset + 6] = 2
    check("уровень Грааля проверяется по карте",
          gm1map.buried_grail(dict(res, raw=raw)) is None)

    grail = dict(day["grail"], z=1)
    scene = dict(day, grail=grail)
    anim = gm1anim.Anim([day], scale=4, show=("artifacts",))
    places = [p for p in anim.places(scene, 1, 0, 4, 0, 0)
              if p["data"] is grail]
    check("иконка Грааля только на своём уровне и в слое артефактов",
          len(places) == 1
          and places[0]["spr"] is gm1anim.artifact_icon(2, 12, crisp=True)
          and all(p["data"] is not grail
                  for p in anim.places(scene, 0, 0, 4, 0, 0)))
    anim.show.clear()
    check("Грааль скрывается вместе со слоем артефактов",
          all(p["data"] is not grail
              for p in anim.places(scene, 1, 0, 4, 0, 0)))

    dug = dict(day, grail=None)
    history = gm1anim.Anim([dug, scene, dug, dug], scale=4,
                           show=("artifacts",))
    def marks(index):
        return [p["spr"] for p in history.places(history.days[index], 1,
                                                 index, 4, 0, 0)
                if p["data"] is grail]
    check("выкопанный Грааль остаётся полупрозрачным на следующих кадрах",
          not marks(0) and len(marks(1)) == 1
          and all(len(marks(i)) == 1
                  and marks(i)[0].getchannel("A").getextrema()[1]
                  < marks(1)[0].getchannel("A").getextrema()[1]
                  for i in (2, 3)))


def run_gm2_names():
    """7b. Отбор файлов: `.GM2` берётся по тому же правилу имени, что `.GM1`.

    Сейвы мультиплеера отличаются только расширением и шириной битмаски
    видимости — для таймлапса это тот же вход. Кадр при этом рисуется, а
    подпись «ход N · 111.GM2» не врёт про расширение.
    """
    src_dir = next((d for _, d in CORPUS if glob.glob(os.path.join(d, "*.GM1"))), None)
    if src_dir is None:
        check("7b. .GM2 по тому же правилу имени", False, "нет сейвов .GM1")
        return
    src = sorted(glob.glob(os.path.join(src_dir, "*.GM1")))[0]
    tmp = tempfile.mkdtemp(prefix="gm1anim-gm2-")
    names = ["111.GM2", "112.GM2", "AutoSave.GM2", "111 (2).GM2", "999.GM2"]
    for name in names:
        shutil.copyfile(src, os.path.join(tmp, name))
    picked = [os.path.basename(p) for p in gm1anim.list_saves(tmp, None, None)]
    bad = []
    if picked != ["111.GM2", "112.GM2"]:
        bad.append("отобрано %s" % picked)
    try:
        day = gm1anim.extract_day(os.path.join(tmp, "111.GM2"))
        if day.get("suffix") != ".GM2":
            bad.append("suffix = %r" % (day.get("suffix"),))
        anim = gm1anim.Anim([day], scale=2, level="both", player="all")
        if anim.frame(0) is None:
            bad.append("кадр не отрисован")
    except Exception as e:                        # noqa: BLE001
        bad.append("%s: %s" % (type(e).__name__, e))
    shutil.rmtree(tmp, ignore_errors=True)
    check("7b. .GM2 по тому же правилу имени", not bad,
          "" if bad else "111/112.GM2 взяты, хлам рядом пропущен, кадр есть")
    for b in bad[:3]:
        print("      ", b)


def test_bulwark_map_sprites():
    for name in ("AVCBlwr0", "AVCBulF0", "AVCbulC0", "AVCbulX0", "AVCbulZ0"):
        sprite = gm1anim.town_map_sprite(name + ".def", 1.0, owner=0)
        check("Кронверк: %s и флаг владельца" % name,
              sprite is not None
              and (*gm1anim.flag_color(0), 255) in set(sprite.getdata()))
    units = [gm1anim.creature_map_sprite(cid, 1.0) for cid in range(186, 200)]
    check("Кронверк: у всех 14 отрядов полноразмерные спрайты",
          all(sprite is not None and sprite.height > 32 for sprite in units))


def main():
    if not os.path.isdir(WORK):
        os.makedirs(WORK)
    for label, saves_dir in CORPUS:
        if not glob.glob(os.path.join(saves_dir, "*.GM1")):
            check("найдены сейвы %s" % saves_dir, False, "каталог пуст")
            continue
        run_corpus(label, saves_dir)
        test_draw_order(label, saves_dir)
    test_bulwark_map_sprites()
    test_buried_grail()
    test_trail_levels()
    run_gm2_names()
    test_portal_markers()
    print()
    if FAILS:
        print("ИТОГ: %d проверок FAIL -> %s" % (len(FAILS), ", ".join(FAILS)))
        return 1
    print("ИТОГ: все проверки PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
