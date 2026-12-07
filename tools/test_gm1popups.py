#!/usr/bin/env python3
"""Проверка спрайтовых попапов: `popup_canvas` и `sprite_popups`.

Запуск: python3 tools/test_gm1popups.py     (~1 c; код 0 — всё PASS)

Тест без экрана и без сейвов: данные — заглушки той же формы, что строки
`gm1anim.extract_day`, поэтому проверяется именно рисование. Что смотрим:

  1. подложка: 9-slice даёт картинку ровно нужного размера, рамка на месте,
     внутри кожа, результат кешируется по размеру;
  2. каждый вид (отряд, артефакт, шахта, жилище, сокровищница, утопия,
     качалка) собирается, ширина постоянная, поверх подложки что-то нарисовано;
  3. длинный заголовок ужимается или переносится, но не уезжает за рамку и
     не залезает под флаг владельца;
  4. дифф отряда: «старое → новое» красным при потере, зелёным при приросте,
     погибший отряд — призрачный портрет и «было → 0»;
  5. содержимое меняет картинку: охрана, награда, артефакты, «доступно для
     найма» — всё это добавляет блоки (высота и пиксели меняются);
  6. подложки нет — `popup_image` возвращает None (вызывающий показывает
     текст), и окно героя при этом не ломается;
  7. `hero_window` пользуется общими примитивами и по-прежнему 671×586.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gm1anim                                                    # noqa: E402
import hero_window                                                # noqa: E402
import popup_canvas                                               # noqa: E402
import sprite_popups                                              # noqa: E402

from PIL import Image, ImageChops, ImageDraw                      # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print("%-5s %-62s %s" % ("PASS" if ok else "FAIL", name, detail))
    if not ok:
        FAILS.append(name)


def has_color(img, color, tol=34):
    """Есть ли на картинке пиксель близко к `color` (шаг 2 — быстро)."""
    px = img.convert("RGB").load()
    for y in range(0, img.height, 2):
        for x in range(0, img.width, 2):
            r, g, b = px[x, y][:3]
            if (abs(r - color[0]) <= tol and abs(g - color[1]) <= tol
                    and abs(b - color[2]) <= tol):
                return True
    return False


def differs(a, b):
    """Отличаются ли картинки хоть одним пикселем."""
    return ImageChops.difference(a.convert("RGB"),
                                 b.convert("RGB")).getbbox() is not None


def filled(image):
    """Нарисовано ли что-то поверх подложки того же размера."""
    bare = popup_canvas.background(image.width, image.height)
    return bare is not None and differs(image, bare)


# --- данные-заглушки: форма та же, что у строк `gm1anim.extract_day` -------
MONSTER = {"creature": 33, "name": "Iron Golem", "level": 3, "count": 16}
ARTIFACT = {"artifact": 36, "sub": -1,
            "name": "Helm of Heavenly Enlightenment"}
MINE = {"owner": 0, "resource": "gold", "abandoned": False,
        "guards": [{"creature": 5, "name": "Royal Griffin", "count": 7}],
        "guards_ai": 300}
DWELLING = {"owner": 2, "creature": 12, "creature_name": "Angel",
            "creature_level": 7, "available": 3, "sprite": "avgangl0"}
BANK = {"kind": "bank", "def": "avxbnk10", "name": "склады циклопов",
        "level": 2,
        "bank": {"level": 2, "cleared": False, "guards_ai": 5040,
                 "guards": [{"creature": 5, "name": "Royal Griffin",
                             "count": 6},
                            {"creature": 12, "name": "Angel", "count": 2}],
                 "resources": [{"resource": "gold", "count": 3000},
                               {"resource": "sulfur", "count": 6}],
                 "creature_reward": {"creature": 4, "name": "Griffin",
                                     "count": 8},
                 "artifacts": []}}
UTOPIA = {"kind": "utopia", "def": "avsutop0", "name": "утопия драконов",
          "level": 3,
          "bank": {"level": 3, "cleared": False, "guards": [], "guards_ai": 0,
                   "resources": [{"resource": "gold", "count": 30000}],
                   "creature_reward": None,
                   "artifacts": [{"id": 137, "name": "Bow of the Sharpshooter"},
                                 {"id": 30, "name": "Titan's Cuirass"}]}}
BOOSTER = {"kind": "booster", "def": "avsuniv0", "name": "университет",
           "skills": [{"id": 6, "name": "Leadership"},
                      {"id": 16, "name": "Wisdom"},
                      {"id": 24, "name": "Intelligence"},
                      {"id": 17, "name": "Earth Magic"}],
           "bank": {}}


def main():
    # --- 1. подложка ------------------------------------------------------
    bg = popup_canvas.background(300, 200)
    check("подложка: 9-slice даёт картинку нужного размера",
          bg is not None and bg.size == (300, 200) and bg.mode == "RGBA",
          "%s" % (bg.size if bg else None,))
    corner = bg.getpixel((1, 1))[:3]
    center = bg.getpixel((150, 100))[:3]
    check("подложка: на краю рамка (золото), внутри кожа",
          corner[0] > 120 and corner[0] > corner[2] + 40
          and center[0] < 120 and center[0] > center[2],
          "край %s, центр %s" % (corner, center))
    check("подложка: кеш по размеру",
          popup_canvas.background(300, 200) is bg)
    geom = popup_canvas.meta()
    x0, y0, x1, y1 = popup_canvas.inner_rect(300, 200)
    check("подложка: рамка 14 px, свободное поле внутри",
          (x0, y0, x1, y1) == (geom["border"], geom["border"],
                               300 - geom["border"], 200 - geom["border"]),
          "%s" % ((x0, y0, x1, y1),))

    # --- 2. все виды собираются -------------------------------------------
    cases = (
        ("отряд", "monster", MONSTER),
        ("артефакт", "artifact", ARTIFACT),
        ("шахта", "mine", MINE),
        ("жилище", "dwelling", DWELLING),
        ("сокровищница", "object", BANK),
        ("утопия", "object", UTOPIA),
        ("качалка", "object", BOOSTER),
    )
    for title, kind, data in cases:
        img = sprite_popups.popup_image(kind, data)
        check("%s: попап собирается картинкой" % title,
              img is not None and img.mode == "RGB"
              and img.width == sprite_popups.WIDTH
              and img.height > sprite_popups.HEADER_ICON,
              "%s" % ((img.size if img is not None else None),))
        check("%s: поверх подложки что-то нарисовано" % title,
              img is not None and filled(img))

    # --- 2b. флаг владельца — только у того, что можно захватить -----------
    # Смотрим, что попап передал в шапку: флаг — отдельная картинка справа,
    # и видно его только по цвету, а цвет легко спутать с антиалиасингом
    # подписей, поэтому проверка структурная.
    original_header = sprite_popups.Card.header
    flags = {}
    current = [None]

    def header_spy(self, icon, title, subtitle=None, flag=None):
        flags[current[0]] = flag
        return original_header(self, icon, title, subtitle, flag)

    sprite_popups.Card.header = header_spy
    try:
        for title, kind, data in cases:
            current[0] = title
            sprite_popups.popup_image(kind, data)
        # контроль: у ничейной шахты значок не исчезает, а становится серым
        current[0] = "ничейная шахта"
        sprite_popups.popup_image("mine", dict(MINE, owner=255))
    finally:
        sprite_popups.Card.header = original_header
    mine_flag = flags.get("шахта")
    check("шахта: значок владельца в цвете игрока",
          mine_flag is not None and has_color(mine_flag,
                                              gm1anim.flag_color(0)))
    check("шахта: у ничейной значок серый, а не пропал",
          flags.get("ничейная шахта") is not None
          and has_color(flags["ничейная шахта"],
                        gm1anim._neutral_flag_color()))
    for title in ("жилище", "сокровищница", "утопия", "качалка"):
        check("%s: флага владельца в шапке нет (не захватывается)" % title,
              title in flags and flags[title] is None,
              "%r" % (flags.get(title),))

    # --- 3. длинный заголовок не уезжает за рамку -------------------------
    card = sprite_popups.Card()
    scratch = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    long_art = dict(ARTIFACT, name="Breastplate of Brimstone and Doom")
    lines, size, _sub = card._header_layout(
        scratch, {"title": sprite_popups.artifact_title(long_art),
                  "subtitle": None, "flag": None})
    right = card.x + sprite_popups.HEADER_ICON + 8
    avail = card.right - right
    widths = [scratch.textlength(part, font=gm1anim._font(size, "semibold"))
              for part in lines]
    check("заголовок: ужимается/переносится и влезает в ширину",
          all(w <= avail for w in widths) and size < 15,
          "размер %d, строк %d, %.0f из %.0f"
          % (size, len(lines), max(widths), avail))
    flag = popup_canvas.owner_flag(0, 20)
    lines2, size2, _ = card._header_layout(
        scratch, {"title": sprite_popups.artifact_title(ARTIFACT),
                  "subtitle": None, "flag": flag})
    widths2 = [scratch.textlength(part,
                                 font=gm1anim._font(size2, "semibold"))
               for part in lines2]
    check("заголовок: флаг владельца отнимает место у текста",
          max(widths2) <= avail - (flag.width + 8),
          "%.0f из %.0f" % (max(widths2), avail - (flag.width + 8)))

    # --- 4. дифф отряда ---------------------------------------------------
    rows = sprite_popups.stack_diff(
        [{"creature": 5, "name": "Royal Griffin", "count": 5},
         {"creature": 12, "name": "Angel", "count": 2}],
        [{"creature": 5, "name": "Royal Griffin", "count": 7},
         {"creature": 4, "name": "Griffin", "count": 3}])
    by_name = {row["name"]: row for row in rows}
    check("дифф: стало меньше — was больше count",
          by_name["Royal Griffin"]["was"] == 7
          and by_name["Royal Griffin"]["count"] == 5
          and not by_name["Royal Griffin"]["died"])
    check("дифф: новый стек помечен added, старое число 0",
          by_name["Angel"]["added"] and by_name["Angel"]["was"] == 0)
    check("дифф: исчезнувший стек помечен died со вчерашним числом",
          by_name["Griffin"]["died"] and by_name["Griffin"]["count"] == 3)
    plain = sprite_popups.stack_diff([{"creature": 5, "name": "Royal Griffin",
                                       "count": 5}], None)
    check("дифф: в первый день сравнивать не с чем",
          plain[0]["was"] is None and not plain[0]["added"]
          and not plain[0]["died"])

    lost = sprite_popups.popup_image(
        "mine", dict(MINE, guards=[{"creature": 5, "name": "Royal Griffin",
                                    "count": 5}]),
        prev=dict(MINE, guards=[{"creature": 5, "name": "Royal Griffin",
                                 "count": 7}]))
    check("шахта: потеря в охране краснеет",
          lost is not None and has_color(lost, popup_canvas.GONE))
    fresh = sprite_popups.popup_image(
        "mine", dict(MINE, guards=[{"creature": 5, "name": "Royal Griffin",
                                    "count": 5}]),
        prev=dict(MINE, guards=[]))
    check("шахта: новый стек в охране зеленеет",
          fresh is not None and has_color(fresh, popup_canvas.ADD))

    # --- 5. содержимое меняет картинку -----------------------------------
    empty_dwell = dict(DWELLING, available=0)
    with_hire = sprite_popups.popup_image("dwelling", DWELLING)
    no_hire = sprite_popups.popup_image("dwelling", empty_dwell)
    check("жилище: «доступно для найма» добавляет строку",
          with_hire.height > no_hire.height,
          "%s → %s" % (no_hire.size, with_hire.size))

    no_guards = sprite_popups.popup_image(
        "object", dict(BANK, bank=dict(BANK["bank"], guards=[],
                                       guards_ai=0)))
    check("сокровищница: охрана добавляет блок портретов",
          sprite_popups.popup_image("object", BANK).height
          > no_guards.height)
    no_reward = sprite_popups.popup_image(
        "object", dict(BANK, bank=dict(BANK["bank"], resources=[],
                                       creature_reward=None)))
    check("сокровищница: награда рисуется иконками",
          differs(sprite_popups.popup_image("object", BANK), no_reward))
    utopia_img = sprite_popups.popup_image("object", UTOPIA)
    no_art = sprite_popups.popup_image(
        "object", dict(UTOPIA, bank=dict(UTOPIA["bank"], artifacts=[])))
    check("утопия: артефакты добавляют ряд иконок",
          utopia_img.height > no_art.height
          and differs(utopia_img, no_art))
    booster_img = sprite_popups.popup_image("object", BOOSTER)
    check("качалка: навыки университета иконками",
          booster_img.height > sprite_popups.popup_image(
              "object", dict(BOOSTER, skills=[])).height)
    cleared = sprite_popups.popup_image(
        "object", dict(BANK, bank=dict(BANK["bank"], cleared=True,
                                       level=None)),
        prev=BANK)
    check("сокровищница: «разграблена» и уровень из прошлого дня",
          cleared is not None and filled(cleared),
          "%s" % ((cleared.size if cleared else None),))

    # --- 6. подложки нет — попапа нет, окно героя цело --------------------
    saved = dict(popup_canvas._IMAGES), dict(popup_canvas._BACKGROUNDS)
    try:
        popup_canvas._IMAGES.clear()
        popup_canvas._IMAGES[popup_canvas.FRAME_PATH] = None
        popup_canvas._IMAGES[popup_canvas.FILL_PATH] = None
        popup_canvas._BACKGROUNDS.clear()
        gone = sprite_popups.popup_image("mine", MINE)
    finally:
        popup_canvas._IMAGES.clear()
        popup_canvas._IMAGES.update(saved[0])
        popup_canvas._BACKGROUNDS.clear()
        popup_canvas._BACKGROUNDS.update(saved[1])
    check("без подложки попап возвращает None (остаётся текст)",
          gone is None)
    check("без подложки окно героя тоже не падает",
          hero_window.hero_window({"hero_id": 0, "name": "Test",
                                   "prim": [1, 1, 1, 1]}) is not None
          or hero_window._bg() is None)

    # --- 7. общие примитивы -------------------------------------------------
    check("окно героя 671×586 и на общих примитивах",
          hero_window.SIZE == (671, 586)
          and hero_window._text is popup_canvas.text
          and hero_window._diff_text is popup_canvas.diff_text
          and hero_window._paste is popup_canvas.paste)
    check("подписи подсказок берутся из sprite_popups",
          sprite_popups.mine_title(MINE).startswith("шахта: ")
          and sprite_popups.owner_line(0).startswith("владелец: ")
          and sprite_popups.dwelling_title(DWELLING).startswith("жилище: "))

    print()
    if FAILS:
        print("ИТОГ: %d проверок FAIL -> %s" % (len(FAILS), ", ".join(FAILS)))
        return 1
    print("ИТОГ: все проверки PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
