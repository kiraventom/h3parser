#!/usr/bin/env python3
"""Проверка спрайтовых попапов: `popup_canvas` и `sprite_popups`.

Запуск: python3 tools/test_gm1popups.py     (~1 c; код 0 — всё PASS)

Тест без экрана и без сейвов: данные — заглушки той же формы, что строки
`gm1anim.extract_day`, поэтому проверяется именно рисование. Что смотрим:

  1. подложка: 9-slice даёт картинку ровно нужного размера, рамка на месте,
     внутри кожа, результат кешируется по размеру;
  2. каждый вид (отряд, артефакт, шахта, жилище, сокровищница, утопия,
     качалка) собирается, ширина соответствует типу и содержимому, поверх подложки что-то нарисовано;
  3. длинный заголовок переносится, но не уезжает за рамку и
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
import hero_modes                                                 # noqa: E402
import hero_window                                                # noqa: E402
import popup_canvas                                               # noqa: E402
import popup_fonts
import sprite_popups                                              # noqa: E402
import town_buildings                                            # noqa: E402

from PIL import Image, ImageChops, ImageDraw                      # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print("%-5s %-62s %s" % ("PASS" if ok else "FAIL", name, detail))
    if not ok:
        FAILS.append(name)


def has_color(img, color, tol=34):
    """Есть ли на картинке пиксель близко к `color`."""
    px = img.convert("RGB").load()
    for y in range(img.height):
        for x in range(img.width):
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


def check_fonts():
    """Компактный искусственный FNT, без ресурсов игры."""
    import struct
    import tempfile
    import zlib
    from pathlib import Path
    from unittest.mock import patch
    from PIL import Image, ImageDraw

    def fixture(step):
        data = bytearray(4128)
        data[5] = 13
        for code in " Ёё0123456789+-%/()…".encode("cp1251"):
            struct.pack_into("<iii", data, 32 + 12 * code, 1, 2, step - 3)
            struct.pack_into("<I", data, 3104 + 4 * code, len(data) - 4128)
            data.extend(bytes(26) if code == 32 else bytes([255, 1]) * 13)
        return data

    with tempfile.TemporaryDirectory() as directory, patch.dict(
            os.environ, H3_FONT_DIR=directory, H3_FONT_LANG="ru"):
        root = Path(directory)
        os.environ["H3_GAME_DIR"] = directory
        rus = root / "_HD3_Data/Common/Rus.Fonts"
        rus.mkdir(parents=True)
        (rus / "SMALFONT.FNT").write_bytes(fixture(6))
        (root / "Data").mkdir()
        raw = fixture(7)
        compressed = zlib.compress(raw)
        header = struct.pack("<4s4xI80x", b"LOD\0", 2)
        entries = (struct.pack("<16sIIII", b"smalfont.fnt", 156, len(raw),
                               0, len(compressed))
                   + struct.pack("<16sIIII", b"BIGFONT.FNT", 156 + len(compressed),
                                 len(raw), 0, 0))
        (root / "Data/H3Bitmap.lod").write_bytes(header + entries + compressed + raw)
        (root / "smalfont.fnt").write_bytes(fixture(4))
        (root / "BIGFONT.FNT").write_bytes(fixture(5))
        popup_fonts._font.cache_clear()
        try:
            face = popup_fonts.font(13)
            sample = "Ёё 0123456789 +15% -3 / (7)"
            check("FNT: кириллица, знаки и отступы",
                  face.getlength(sample) == 4 * len(sample))
            check("FNT: количество отряда берётся из BIGFONT",
                  popup_fonts.font(13, number=True).getlength("12") == 10)
            check("FNT: крупные подписи тоже используют SMALFONT",
                  popup_fonts.font(30).getlength("12") == round(8 * 30 / 13)
                  and face.getlength("→") == gm1anim._font(13).getlength("→"))
            shades = [{alpha for _, alpha in
                       popup_fonts.font(size, number=True).mask("12").getcolors()}
                      for size in (8, 13, 20)]
            check("FNT: сглаживание при уменьшении и увеличении",
                  bool(shades[0] - {0, 255}) and shades[1] == {0, 255}
                  and bool(shades[2] - {0, 255}))
            image = Image.new("L", (40, 30))
            draw = ImageDraw.Draw(image)
            popup_canvas.text(draw, (20, 20), "Ёё", fill=255, anchor="rb", stroke=0)
            check("FNT: правый нижний якорь и границы рисунка",
                  image.getbbox() == (13, 7, 18, 20)
                  and face.getbbox("Ёё") == (1, 0, 6, 13))
            check("FNT: перенос и многоточие по фактической ширине",
                  sprite_popups._wrap(draw, "Ёё Ёё", 13, 16) == ["Ёё", "Ёё"]
                  and hero_modes._wrap(draw, "ЁёЁёЁё", 13, 16) == ["ЁёЁё", "Ёё"]
                  and hero_modes._ellipsis(draw, "ЁёЁёЁё", 13, 16) == "ЁёЁ…")
            del os.environ["H3_FONT_DIR"]
            popup_fonts._font.cache_clear()
            check("FNT: каталог игры, приоритет Rus.Fonts",
                  popup_fonts.font(13).getlength("Ёё") == 12)
            os.environ["H3_FONT_LANG"] = "en"
            popup_fonts._font.cache_clear()
            english = popup_fonts.font(13)
            check("FNT: сжатая и обычная записи H3bitmap.lod, резерв для кириллицы",
                  english.getlength("12") == 14
                  and popup_fonts.font(13, number=True).getlength("12") == 14
                  and english.getlength("Ёё") == gm1anim._font(13).getlength("Ёё"))
        finally:
            popup_fonts._font.cache_clear()


def main():
    check_fonts()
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
        expected_width = sprite_popups.WIDTH
        if kind == "artifact":  # у шлема четыре первичных характеристики
            expected_width += sprite_popups.EFFECT_CELL
        check("%s: попап собирается картинкой" % title,
              img is not None and img.mode == "RGB"
              and (img.width <= expected_width if kind in ("object", "artifact")
                   else img.width == expected_width)
              and img.height > sprite_popups.HEADER_ICON,
              "%s" % ((img.size if img is not None else None),))
        check("%s: поверх подложки что-то нарисовано" % title,
              img is not None and filled(img))

    speculum = sprite_popups.artifact_image({"artifact": 52, "name": "Speculum"})
    utopia = sprite_popups.object_image(UTOPIA)
    check("короткие карточки: рамка поджимается по ширине",
          speculum.width < sprite_popups.WIDTH and utopia.width < sprite_popups.WIDTH)
    stats, choice = sprite_popups.booster_effect({"def": "avsclvd0"})
    check("колизей: сила магии или знания +2",
          stats == (0, 0, 2, 2) and choice)

    bonus = sprite_popups.artifact_effect_lines({"artifact": 12})
    tome = sprite_popups.artifact_effect_lines({"artifact": 87})
    scroll = sprite_popups.artifact_effect_lines({"artifact": 1, "sub": 59})
    check("артефакт: положительные и отрицательные характеристики",
          bonus == ["+12 атака, -3 защита"], str(bonus))
    check("артефакт: том и свиток показывают выдаваемые заклинания",
          bool(tome) and "Chain Lightning" in tome[0]
          and scroll == ["Даёт заклинание: Berserk"], str(scroll))
    for aid, kind in ((87, "spells"), (106, "immunity")):
        effect = sprite_popups._artifact_effect({"artifact": aid})
        levels = [hero_modes.spell_name_sort_key(name)[0] for name in effect[kind]]
        check("артефакт %d: заклинания по возрастанию уровня" % aid,
              len(set(levels)) > 1 and levels == sorted(levels), str(levels))
    for aid, sub, mark, values in (
        (12, None, "primary", ["+12", "-3"]),
        (1, 59, "spells", [None]),
        (106, None, "immunity", [None, None]),
        (60, None, "skill", ["+5%"]),
        (115, None, "resource", ["+1000"]),
    ):
        artifact = {"artifact": aid, "sub": sub, "name": gm1anim.artifact_name(aid, sub)}
        effects = sprite_popups._artifact_effect_icons(sprite_popups._artifact_effect(artifact))
        check("артефакт %d: иконки и модификаторы" % aid,
              [value for _, _, value, _ in effects] == values
              and all(icon is not None and kind == mark for icon, _, _, kind in effects))
        if mark in ("spells", "immunity"):
            image = sprite_popups.artifact_image(artifact)
            color = sprite_popups.ADD if mark == "spells" else sprite_popups.GONE
            colors = image.convert("RGB").getcolors(image.width * image.height)
            check("артефакт %d: цвет отметки заклинания" % aid,
                  any(rgb == color for _, rgb in colors))
    for aid, values in ((45, ["+1", "+1"]), (154, ["-2"]), (157, ["-2"])):
        effects = sprite_popups._artifact_effect_icons(
            sprite_popups._artifact_effect({"artifact": aid}))
        check("артефакт %d: спрайты морали и удачи со знаком" % aid,
              [value for _, _, value, _ in effects] == values
              and all(icon is not None and icon.size == (82, 93)
                      for icon, _, _, _ in effects))
    for key in ("morale", "luck"):
        variants = []
        for value in (-3, -2, -1, 1, 2, 3):
            field = "enemy_" + key if value < 0 else key
            [(icon, _, caption, kind)] = sprite_popups._artifact_effect_icons({field: value})
            check("%s %+d: спрайт и числовой эффект" % (key, value),
                  icon is not None and icon.size == (82, 93)
                  and caption == "%+d" % value
                  and kind == ("enemy" if value < 0 else "status"))
            if icon is not None:
                variants.append(icon.tobytes())
        check("%s: разные спрайты для шести величин" % key, len(set(variants)) == 6)
    for aid in (36, 140):
        effects = sprite_popups._artifact_effect_icons(
            sprite_popups._artifact_effect({"artifact": aid}))
        card = sprite_popups.Card(sprite_popups.WIDTH + sprite_popups.EFFECT_CELL)
        draw = ImageDraw.Draw(Image.new("RGB", (1, 1)))
        rows = list(card._effect_rows(draw, {"effects": effects}))
        check("артефакт %d: четыре спрайта из крупных атласов в одном ряду" % aid,
              len(rows) == 1 and len(rows[0][1]) == 4
              and all(icon.size == (82, 93) for icon, _, _, _ in effects))
    goose = sprite_popups._artifact_effect({"artifact": 160})
    check("артефакт: части Золотого гуся по возрастанию стоимости",
          goose["components"] == [117, 116, 115], str(goose["components"]))
    dragon = {"artifact": 134, "name": gm1anim.artifact_name(134)}
    components = sprite_popups._artifact_effect(dragon)["components"]
    image = sprite_popups.artifact_image(dragon)
    check("артефакт: девять частей Мощи Отца Драконов входят в рамку",
          len(components) == 9
          and image.width >= 9 * sprite_popups.REWARD_ICON + 8 * sprite_popups.COMPONENT_GAP
          + 2 * (geom["border"] + sprite_popups.PAD)
          and any(line.count(" + ") == 8 for line in sprite_popups.artifact_effect_lines(dragon)))
    titan_bolt = sprite_popups._artifact_effect_icons(
        sprite_popups._artifact_effect({"artifact": 135}))[-1]
    check("артефакт: особое заклинание Грома титана имеет иконку",
          titan_bolt[0] is not None and titan_bolt[3] == "spells")
    check("артефакт: прирост от рук Легиона отображается текстом",
          sprite_popups.artifact_effect_lines({"artifact": 121}) ==
          ["Прирост существ 5-го уровня в городе: +2 в неделю"])

    # --- 2b. флаг владельца — только у того, что можно захватить -----------
    # Смотрим, что попап передал в шапку: флаг — отдельная картинка справа,
    # и видно его только по цвету, а цвет легко спутать с антиалиасингом
    # подписей, поэтому проверка структурная.
    original_header = sprite_popups.Card.header
    flags = {}
    current = [None]

    def header_spy(self, icon, title, subtitle=None, flag=None, effects=(), **kwargs):
        flags[current[0]] = flag
        return original_header(self, icon, title, subtitle, flag, effects, **kwargs)

    sprite_popups.Card.header = header_spy
    try:
        for title, kind, data in cases:
            current[0] = title
            sprite_popups.popup_image(kind, data)
        # контроль: у ничейной шахты значок не исчезает, а становится серым
        current[0] = "ничейное жилище"
        sprite_popups.popup_image("dwelling", dict(DWELLING, owner=255))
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
    check("жилище: флаг захватившего игрока",
          flags["жилище"] is not None and has_color(flags["жилище"], gm1anim.flag_color(2)))
    check("ничейное жилище: флага нет", flags["ничейное жилище"] is None)
    for title in ("сокровищница", "утопия", "качалка"):
        check("%s: флага владельца в шапке нет (не захватывается)" % title,
              title in flags and flags[title] is None,
              "%r" % (flags.get(title),))

    check("шахта: флаг 40 px, без гарнизона только шапка",
          max(mine_flag.size) == 40
          and sprite_popups.mine_image(dict(MINE, guards=[])).height
          == sprite_popups.Card().header(None, "Золотая шахта").image().height)
    check("шрифт: точки убраны, десятичные доли сохранены",
          popup_canvas.display_text("Продв. · +2.5% • уровень 3")
          == "Продв / +2,5% / уровень 3")
    check("названия без категорий",
          sprite_popups.object_title(BANK) == BANK["name"]
          and sprite_popups.object_title(BOOSTER) == BOOSTER["name"]
          and sprite_popups.artifact_title(ARTIFACT) == ARTIFACT["name"])
    for count in (1, 123, 65535, 1234567):
        a = sprite_popups.monster_image(dict(MONSTER, count=count))
        b = sprite_popups.monster_image(dict(MONSTER, count=None))
        box = ImageChops.difference(a.convert("RGB"), b.convert("RGB")).getbbox()
        edge = sprite_popups.Card().x + sprite_popups.HEADER_ICON
        check("отряд: %d помещается справа внизу портрета" % count,
              box and box[0] >= sprite_popups.Card().x and box[1] > edge - 45
              and edge - 12 <= box[2] <= edge and edge - 12 <= box[3] <= edge, str(box))

    from unittest.mock import patch
    for power in (0, 5040, 4294967295):
        with patch.object(popup_canvas, "text", wraps=popup_canvas.text) as render:
            image = sprite_popups.object_image(dict(BANK, bank=dict(BANK["bank"], guards_ai=power)))
        labels = {call.args[2]: call.args[1] for call in render.call_args_list}
        strength = "Сила: %d" % power
        left, right = labels["Охрана"], labels[strength]
        font = popup_fonts.font(24)
        check("охрана: сила %d на одной строке справа" % power,
              left[1] == right[1] and right[0] == image.width - left[0]
              and left[0] + font.getlength("Охрана") < right[0] - font.getlength(strength))

    # --- 3. длинный заголовок не уезжает за рамку -------------------------
    card = sprite_popups.Card()
    scratch = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    long_art = dict(ARTIFACT, name="Breastplate of Brimstone and Doom of the Fire Lord")
    lines, size, _sub = card._header_layout(
        scratch, {"title": sprite_popups.artifact_title(long_art),
                  "subtitle": None, "flag": None})
    right = card.x + sprite_popups.HEADER_ICON + 8
    avail = card.right - right
    widths = [popup_fonts.font(size, "semibold").getlength(part)
              for part in lines]
    check("заголовок: переносится без уменьшения шрифта",
          all(w <= avail for w in widths) and size == 30 and len(lines) > 1,
          "размер %d, строк %d, %.0f из %.0f"
          % (size, len(lines), max(widths), avail))
    flag = popup_canvas.owner_flag(0, 20)
    lines2, size2, _ = card._header_layout(
        scratch, {"title": sprite_popups.artifact_title(ARTIFACT),
                  "subtitle": None, "flag": flag})
    widths2 = [popup_fonts.font(size2, "semibold").getlength(part)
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
    portrait = Image.new("RGBA", (1, 1), (96, 123, 164, 255))
    sold_out = sprite_popups._hire_portrait(portrait, 0)
    check("найм: только нулевой запас делает портрет полупрозрачным",
          sold_out.getpixel((0, 0)) == (96, 123, 164, 127)
          and portrait.getpixel((0, 0)) == (96, 123, 164, 255)
          and sprite_popups._hire_portrait(portrait, 1) is portrait
          and sprite_popups._hire_portrait(portrait, None) is portrait)
    empty_dwell = dict(DWELLING, available=0)
    with_hire = sprite_popups.popup_image("dwelling", DWELLING)
    no_hire = sprite_popups.popup_image("dwelling", empty_dwell)
    check("жилище: запас меняет только портрет",
          with_hire.size == no_hire.size and differs(with_hire, no_hire),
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

    # --- 5в. город: ряд жилищ, прирост и найм -----------------------------
    day = gm1anim.extract_day(os.path.join(
        os.path.dirname(HERE), "examples", "saves", "new", "111.GM1"))
    towns = day["towns"]
    check("[сейв] у городов есть жилища, найм и прирост",
          bool(towns) and all(len(t["dwelling_rows"]) in (7, 8) for t in towns)
          and any(row["built"] for t in towns for row in t["dwelling_rows"])
          and any(row["available"] for t in towns
                  for row in t["dwelling_rows"]),
          "%s" % [(t["name"], len(t["dwelling_rows"])) for t in towns[:3]])
    check("[сейв] у Factory восемь жилищ, у остальных семь",
          all(len(t["dwelling_rows"]) == (8 if t["faction"] == "Factory" else 7)
              for t in towns),
          str(sorted({(t["faction"], len(t["dwelling_rows"])) for t in towns})))
    # В первый день в жилище лежит ровно недельный прирост, но найм в сейве
    # уже мог его уменьшить (в корпусе 79 сейвов так у части городов), поэтому
    # проверяем границу и то, что нетронутых жилищ — большинство.
    pools = [(row["available"], row["growth"])
             for t in towns
             if 8 not in (t["buildings"] or ()) and 9 not in (t["buildings"] or ())
             for row in t["dwelling_rows"] if row["built"]]
    check("[сейв] в первый день в жилище не больше недельного прироста",
          pools and all(0 <= a <= g for a, g in pools),
          str(sorted(set(pools))[:6]))
    check("[сейв] прирост из таблицы вики совпадает с сейвом",
          sum(1 for a, g in pools if a == g) * 2 >= len(pools),
          "%d из %d жилищ нетронуты" % (sum(1 for a, g in pools if a == g),
                                        len(pools)))

    town = towns[0]
    img = sprite_popups.popup_image("town", town)
    check("город: попап собирается картинкой",
          img is not None and img.mode == "RGB"
          and img.width == sprite_popups.TOWN_WIDTH,
          "%s" % ((img.size if img is not None else None),))
    check("город: поверх подложки что-то нарисовано",
          img is not None and filled(img))
    check("город: заголовок — имя и фракция",
          sprite_popups.town_title(town)
          == "%s (%s)" % (town["name"], town["faction"]))

    # Ряд жилищ: что именно попап передал в отрисовку (структурно, не по цвету)
    original_dwellings = sprite_popups.Card.dwellings
    passed = {}

    def dwellings_spy(self, items, label=None):
        passed["items"] = items
        passed["label"] = label
        return original_dwellings(self, items, label)

    sprite_popups.Card.dwellings = dwellings_spy
    try:
        sprite_popups.popup_image("town", town)
    finally:
        sprite_popups.Card.dwellings = original_dwellings
    items = passed.get("items") or []
    check("город: в ряд попало столько жилищ, сколько уровней у фракции",
          len(items) == len(town["dwelling_rows"]), "%s" % (len(items),))
    check("город: у построенного жилища есть иконка, у всех — портрет",
          all(item.get("creature") is not None for item in items)
          and all(item.get("icon") is not None for item in items
                  if item["built"])
          # у непостроенного иконка не нужна: клетка рисуется пустой,
          # атлас ради неё не дёргается (25 мс на иконку, см. тикет 2026-12-08)
          and all(item.get("icon") is None for item in items
                  if not item["built"]))
    check("город: у непостроенного жилища нет числа найма",
          all(item["built"] or item.get("available") == 0 for item in items)
          and any(not item["built"] for item in items),
          "%s" % [(i["level"], i["built"]) for i in items])

    # Цвета в нижней полосе: зелёный — прирост выше базового или улучшение.
    def town_with(upgraded=False, booster=False):
        rows = [dict(row) for row in town["dwelling_rows"]]
        for row in rows:
            row["upgraded"] = upgraded and row["built"]
            row["variant"] = 1 if row["upgraded"] else 0
            row["booster"] = booster and row["built"]
        return dict(town, dwelling_rows=rows)

    def strip(image):
        # ряд жилищ вместе с подписью и полем под ним: там и стрелка, и числа
        top = image.height - sprite_popups.DWELL_H - 2 * sprite_popups.PAD - 16
        return image.crop((0, max(0, top), image.width, image.height))

    plain = sprite_popups.popup_image("town", town_with())
    boost = sprite_popups.popup_image("town", town_with(booster=True))
    check("город: без бонусов прирост не зелёный",
          not has_color(strip(plain), popup_canvas.ADD))
    check("город: прирост выше базового — зелёный",
          has_color(strip(boost), popup_canvas.ADD))
    check("город: прирост доходит до картинки, а не только до данных",
          differs(plain, boost))

    # Улучшенное жилище рисуется иконкой улучшенной постройки (стрелки в
    # окне города убраны по решению 2026-12-07)
    upgraded_icon = sprite_popups._dwelling_items(town_with(upgraded=True))[0]
    base_icon = sprite_popups._dwelling_items(town_with())[0]
    check("город: улучшенное жилище — иконка улучшенной постройки",
          upgraded_icon["icon"] is not None and base_icon["icon"] is not None
          and differs(upgraded_icon["icon"].convert("RGB"),
                      base_icon["icon"].convert("RGB")))

    # Строки построек: фиксированные клетки, непостроенное — пустой квадрат
    built_rows = town_buildings.rows(town)
    check("город: строки построек — экономика, прирост, магия, особые",
          len(built_rows) == 4
          and all(len(row) == 4 for row in built_rows[:2])
          and len(built_rows[2]) == 2 and len(built_rows[3]) == 3,
          str([len(row) for row in built_rows]))
    check("город: постройка рисуется только в построенной клетке",
          all((slot["icon"] is not None) == slot["built"] or slot["icon"] is None
              for row in built_rows for slot in row))
    halls = [slot for slot in built_rows[0] if slot["bit"] in (10, 11, 12, 13)]
    check("город: ступени цепочки (деревня…капитолий) — одной иконкой",
          len(halls) == 1 and halls[0]["built"] and halls[0]["icon"] is not None,
          str(halls))

    # Таблицы иконок выписаны руками, поэтому проверяем их по атласу: каждый
    # файл, на который ссылаются таблицы, должен быть в data/building_icons
    atlas = gm1anim.building_icons()
    stems = set()
    for icons in town_buildings.ICONS.values():
        for value in icons.values():
            stems.update(value if isinstance(value, tuple) else [value])
    for levels in town_buildings.DWELLINGS.values():
        for variants in levels.values():
            stems.update(variants)
    for pair in town_buildings.HORDE_ICONS.values():
        for value in pair.values():
            stems.update(value)
    missing = sorted(stem for stem in stems if stem not in atlas)
    # Cove: третий уровень улучшается дважды — Corsair (бит 39) и Sea Dog
    # (бит 46, свой файл Gunpowder Warehouse)
    cove = {"name": "Пиратская Бухта", "type": 9, "owner": 0, "faction": "Cove",
            "buildings": [10, 30, 31, 32, 37, 38, 46], "available": [7] * 7,
            "garrison": []}
    cove_rows = {row["level"]: row for row in
                 gm1anim.town_dwelling_rows(cove)}
    check("Cove: у третьего уровня два апгрейда",
          cove_rows[3]["variant"] == 2 and cove_rows[3]["creature"] == 151
          and cove_rows[3]["name"] == "Sea Dog",
          "%s" % (cove_rows[3],))
    items3 = sprite_popups._dwelling_items(dict(cove, dwelling_rows=[cove_rows[3]]))
    check("Cove: Sea Dog рисуется иконкой Gunpowder Warehouse",
          items3 and items3[0]["icon"] is not None
          and town_buildings.DWELLINGS["Cove"][3][2] == "bocvpgr3")

    check("город: все иконки построек есть в атласе",
          not missing and len(stems) > 100,
          "ссылок %d, нет %s" % (len(stems), missing[:4]))

    # Иконка постройки кешируется: раньше `building_icon_cell` на каждый
    # вызов заново читал и целиком декодировал атлас (21 иконка × ~25 мс =
    # 0.35 с на попап города — тикет 2026-12-08 про задержку).
    check("город: иконка постройки кешируется (атлас не читается на вызов)",
          gm1anim.building_icon_cell(5) is gm1anim.building_icon_cell(5)
          and gm1anim.building_icon_cell(5) is not None)

    # Улучшенные жилища — улучшенные существа (баг 2026-12-08: цикл выбора
    # запоминал первое существо уровня, поэтому в попапе всегда был базовый
    # Gnoll вместо Gnoll Marauder).
    late = gm1anim.extract_day(os.path.join(
        os.path.dirname(HERE), "examples", "saves", "old", "323.GM1"))
    table = gm1anim.creature_table()
    dwelling_pairs = [(row, table.get(row["creature"]) or {})
                      for t in late["towns"] for row in t["dwelling_rows"]
                      if row["built"] and row["creature"] is not None]
    check("[сейв] у улучшенного жилища существо улучшенное",
          bool(dwelling_pairs)
          and all(bool(info.get("upgraded")) == row["upgraded"]
                  for row, info in dwelling_pairs)
          and any(row["upgraded"] for row, _ in dwelling_pairs),
          "%s" % sorted({row["name"] for row, _ in dwelling_pairs
                         if row["upgraded"]})[:5])
    check("[сейв] у базового жилища существо базовое и своего уровня",
          all(info.get("level") == row["level"]
              for row, info in dwelling_pairs))

    # Fortress и Stronghold до 2026-12-08 отсутствовали в ICONS целиком —
    # все их постройки рисовались пустыми квадратами (скриншот «Стиллбог»).
    # Орды живут в HORDE_ICONS, а четвёртого особого здания у Fortress в
    # битах не бывает (как у Inferno, Necropolis и Conflux).
    allowed_missing = {"Fortress": {"special4"}, "Stronghold": set()}
    rows_keys = [key for _, slots in town_buildings.ROWS for key, _ in slots
                 if key not in town_buildings.CHAINS
                 and not key.startswith("horde")]
    for faction in ("Fortress", "Stronghold"):
        have = town_buildings.ICONS.get(faction) or {}
        absent = [key for key in rows_keys
                  if not have.get(key)
                  and key not in allowed_missing[faction]]
        check("%s: все клетки строк имеют иконку" % faction, not absent,
              "%s" % absent)

    # Fortress: в SoD спрайты Кровавого обелиска и Глифов страха перепутаны
    # местами (известный баг оригинала), поэтому пары взяты по вики, а не по
    # `campaignBonus` из VCMI. Сверено со скриншотами из игры 2026-12-08:
    # «Обелиск Крови» — пирамиды (`bofcasta`), «Знаки Страха» — решётка
    # (`bofcastd`), «Клетка Воителей» — дерево (`bofcage`); биты при этом по
    # VCMI: SPECIAL_1 = 17 (клетка), SPECIAL_2 = 21 (обелиск), SPECIAL_3 = 22
    # (знаки) — проверено по цепочке requires: обелиск требует форт, знаки
    # требуют обелиск, клетка требует обелиск и ратушу.
    fortress = town_buildings.ICONS["Fortress"]
    check("Fortress: особые спрайты — как в игре, а не как в VCMI",
          fortress["special1"] == "bofcage"
          and fortress["special2"] == "bofcasta"
          and fortress["special3"] == "bofcastd",
          "%s" % {k: fortress[k] for k in ("special1", "special2",
                                          "special3")})
    special_icons = [town_buildings.icon(fortress[key])
                     for key in ("special1", "special2", "special3")]
    check("Fortress: три особых — три разные картинки",
          all(icon is not None for icon in special_icons)
          and differs(special_icons[0].convert("RGB"),
                      special_icons[1].convert("RGB"))
          and differs(special_icons[1].convert("RGB"),
                      special_icons[2].convert("RGB")))

    # --- 5г. тикеты 2026-12-08: подписи построек, прозрачная награда, мощь
    # Постройки города: подпись есть у построенной клетки, своей у каждой
    # ступени цепочки, и у особого здания — своё имя фракции, а не «особое». 
    castle = {"type": 0, "faction": "Castle", "garrison": [],
              "buildings": [0, 1, 7, 8, 10, 13, 14, 15, 16, 17, 18, 26],
              "buildings_count": 12, "dwelling_rows": [], "owner": 0}
    rows = town_buildings.rows(castle)
    built = [slot for row in rows for slot in row if slot["built"]]
    empty = [slot for row in rows for slot in row if not slot["built"]]
    names = {slot["key"]: slot["name"] for slot in built}
    check("город: у каждой построенной клетки есть подпись",
          bool(built) and all(slot.get("name") for slot in built),
          "%s" % [slot["key"] for slot in built if not slot.get("name")])
    check("город: у непостроенной клетки подписи нет",
          all(not slot.get("name") for slot in empty),
          "%d клеток" % len(empty))
    check("город: подпись — по ступени цепочки, а не по ключу",
          names.get("hall") == "капитолий" and names.get("fort") == "цитадель"
          and names.get("guild") == "гильдия магов 2",
          "%s" % {k: names.get(k) for k in ("hall", "fort", "guild")})
    check("город: склад ресурсов — «хранилище ресурсов», а не «амбар»",
          names.get("silo") == "хранилище ресурсов"
          and gm1anim.building_name(15) == "хранилище ресурсов",
          "%s / %s" % (names.get("silo"), gm1anim.building_name(15)))
    check("город: у особого здания имя фракции, а не «особое здание»",
          names.get("special1") == "Маяк" and names.get("grail") == "Колосс"
          and not any((n or "").startswith("особ")
                      for n in names.values()),
          "%s" % names.get("special1"))

    drawn = []
    original_text = popup_canvas.text

    def text_spy(draw, xy, value, **kw):
        drawn.append(value)
        return original_text(draw, xy, value, **kw)

    popup_canvas.text = text_spy
    try:
        sprite_popups.town_image(castle)
    finally:
        popup_canvas.text = original_text
    check("город: подписи построек действительно нарисованы",
          "капитолий" in drawn and "рынок" in drawn and "Маяк" in drawn
          and not any(str(x).startswith("особ") for x in drawn),
          "%s" % [x for x in drawn if x in ("капитолий", "рынок", "Маяк")])

    # Награда разграбленной сокровищницы — 50 % прозрачности: иконка
    # смешивается с подложкой ровно пополам.
    icon = gm1anim.resource_icon("gold", sprite_popups.REWARD_ICON)
    plain = sprite_popups.Card().icons([{"icon": icon,
                                         "count": 0}]).image()
    faded = sprite_popups.Card().icons([{"icon": icon, "count": 0,
                                         "alpha": sprite_popups.RAIDED_ALPHA}]
                                       ).image()
    bare = popup_canvas.background(plain.width, plain.height).copy()
    pp, fp, bp = plain.load(), faded.load(), bare.load()
    best = (0, 0, 0)
    for y in range(10, 10 + sprite_popups.REWARD_ICON):
        for x in range(24, 24 + sprite_popups.REWARD_ICON):
            delta = sum(abs(pp[x, y][i] - bp[x, y][i]) for i in range(3))
            if delta > best[0]:
                best = (delta, x, y)
    _, bx, by = best
    mid = [abs(fp[bx, by][i] - (pp[bx, by][i] + bp[bx, by][i]) / 2.0)
           for i in range(3)]
    check("сокровищница: награда разграбленной — прозрачность 50 %",
          best[0] > 30 and max(mid) <= 4,
          "пиксель %s: было %s, стало %s, подложка %s"
          % ((bx, by), pp[bx, by][:3], fp[bx, by][:3], bp[bx, by][:3]))

    # Мощь отряда — в подписи шапки (у монстра на карте).
    subs = {}
    original_header = sprite_popups.Card.header

    def header_spy(self, icon, title, subtitle=None, flag=None, effects=(), **kwargs):
        subs["subtitle"] = subtitle
        return original_header(self, icon, title, subtitle, flag, effects, **kwargs)

    sprite_popups.Card.header = header_spy
    try:
        sprite_popups.popup_image("monster", dict(MONSTER, power=251082))
    finally:
        sprite_popups.Card.header = original_header
    check("отряд: мощь в подписи шапки",
          "мощь 251082" in (subs.get("subtitle") or ""),
          "%s" % subs.get("subtitle"))

    save = os.path.join(HERE, "..", "examples", "saves", "new", "342.GM1")
    day = gm1anim.extract_day(save)
    ivor = next(hero for hero in day["heroes"] if hero["slot"] == 21)
    locked = [0, 2, 4, 5, 8, 12, 18]
    check("кукла героя: слоты двух сборных артефактов из сейва",
          ivor["locked_slots"] == locked, str(ivor["locked_slots"]))
    with_locks = hero_window.hero_window(ivor)
    unlocked = hero_window.hero_window(dict(ivor, locked_slots=[]))
    count_locks = 0
    for slot_no, pos in hero_window.SLOT_POS.items():
        cell = (pos[0], pos[1], pos[0] + hero_window.CELL,
                pos[1] + hero_window.CELL)
        if with_locks.crop(cell).tobytes() != unlocked.crop(cell).tobytes():
            count_locks += 1
    check("кукла героя: замок только в зарезервированных слотах",
          count_locks == len(locked), str(count_locks))

    # --- 5д. режимы попапа героя: рюкзак и книга заклинаний ----------------
    hero = {"hero_id": 0, "name": "Тест", "hero_class": 0,
            "prim": [2, 2, 2, 2],
            "skills": [{"id": 15, "name": "Air Magic", "level": "Expert"},
                       {"id": 16, "name": "Water Magic", "level": "Expert"}],
            "spells": ["Magic Arrow", "Ice Bolt", "Fireball", "Bless"],
            "backpack": [{"artifact": 36, "sub": -1, "name": "Helm"}],
            "artifacts": [], "army_stacks": []}
    day = gm1anim.extract_day(os.path.join(HERE, "..", "examples", "saves",
                                           "new", "225.GM1"))
    by_slot = {item["slot"]: item for item in day["heroes"]}
    haart = by_slot[4]  # надеты свитки Frenzy и уже выученного Shield
    ivor = by_slot[21]  # надет Tome of Air
    haart_spells = [row["name"] for row in hero_modes.spell_rows(haart)]
    ivor_spells = {row["name"] for row in hero_modes.spell_rows(ivor)}
    check("книга: заклинание с надетого свитка без дубля выученного",
          "Frenzy" not in haart["spells"] and "Frenzy" in haart_spells
          and haart_spells.count("Shield") == 1, str(haart_spells))
    check("книга: заклинания из надетого тома магии",
          "Chain Lightning" not in ivor["spells"]
          and {"Chain Lightning", "Dimension Door"} <= ivor_spells,
          str(sorted(ivor_spells)))
    book = hero_modes.spellbook_image(hero)
    check("книга заклинаний: обрезка до страниц и увеличение в 1.5",
          book is not None and book.size == hero_modes.book_size()
          and book.size == (round((hero_modes.BOOK_BOX[2]
                                   - hero_modes.BOOK_BOX[0])
                                  * hero_modes.BOOK_SCALE),
                            round((hero_modes.BOOK_BOX[3]
                                   - hero_modes.BOOK_BOX[1])
                                  * hero_modes.BOOK_SCALE)),
          "%s" % ((book.size if book is not None else None),))
    # вокруг страниц на исходнике мраморная рамка окна и каменный стол —
    # они обрезаны: верх/низ картинки теперь светлая кожа страницы
    rgb = book.convert("RGB")
    px = rgb.load()

    def edge_mean(coords):
        vals = [sum(px[x, y]) / 3.0 for x, y in coords]
        return sum(vals) / len(vals)

    top = edge_mean([(x, 1) for x in range(0, rgb.width, 7)])
    bottom = edge_mean([(x, rgb.height - 2) for x in range(0, rgb.width, 7)])
    check("книга заклинаний: мраморной рамки и каменного стола нет",
          top > 90 and bottom > 90,
          "яркость краёв: верх %.0f, низ %.0f" % (top, bottom))
    # текст в книге — чёрный без обводки: чисто чёрные пиксели есть,
    # а цвета уровня (зелёный ADD и т.п.) из книги ушли
    colors = rgb.getcolors(1 << 24) or []
    check("книга заклинаний: текст чёрный, без обводки",
          any(color == (0, 0, 0) for _n, color in colors)
          and not hasattr(hero_modes, "LEVEL_COLORS")
          and all("color" not in row for row in hero_modes.spell_rows(hero)),
          "цветов %d" % len(colors))
    rows = hero_modes.spell_rows(hero)
    levels = [row["spell_level"] for row in rows]
    check("книга заклинаний: порядок по уровню, как в игре",
          len(rows) == 4 and levels == sorted(levels),
          "%s" % [(row["name"], row["spell_level"]) for row in rows])
    by_name = {row["name"]: row for row in rows}
    check("книга заклинаний: уровень — владение школой героя",
          by_name["Ice Bolt"]["word"] == "Эксп."
          and by_name["Fireball"]["word"] == "",
          "%s" % {k: by_name[k]["word"] for k in ("Ice Bolt", "Fireball")})
    # у заклинаний всех школ — не «все», а максимальный уровень среди школ
    # героя (решение 2026-12-08): здесь Air и Water оба Expert
    check("книга заклинаний: у всех школ — максимальный уровень героя",
          by_name["Magic Arrow"]["word"] == "Эксп.",
          "%s" % by_name["Magic Arrow"]["word"])
    mixed = dict(hero, skills=[{"id": 15, "name": "Air Magic",
                               "level": "Basic"},
                              {"id": 16, "name": "Water Magic",
                               "level": "Advanced"}])
    mixed_rows = {row["name"]: row for row in hero_modes.spell_rows(mixed)}
    check("книга заклинаний: берётся лучшая из школ, а не первая",
          mixed_rows["Magic Arrow"]["word"] == "Продв."
          and mixed_rows["Ice Bolt"]["word"] == "Продв.",
          "%s" % {k: mixed_rows[k]["word"] for k in ("Magic Arrow",
                                                     "Ice Bolt")})
    no_magic = dict(hero, skills=[])
    no_magic_rows = {row["name"]: row for row in hero_modes.spell_rows(no_magic)}
    check("книга заклинаний: без школ магии уровней нет",
          no_magic_rows["Magic Arrow"]["word"] == ""
          and no_magic_rows["Ice Bolt"]["word"] == "",
          "%s" % no_magic_rows["Magic Arrow"]["word"])
    cw, ch, cols, rows_ = hero_modes._layout(30)
    capacity = 2 * cols * rows_
    check("книга заклинаний: на две страницы влезает 30 заклинаний",
          capacity >= 30, "вмещается %d (сетка %d×%d)" % (capacity, cols,
                                                         rows_))
    check("книга заклинаний: иконка заклинания ищется по id",
          hero_modes.spell_icon(15, 32) is not None
          and hero_modes.spell_icon(69, 32) is not None)
    # Иконка режется по «шву» между медальонами, а не по round(id * pitch):
    # иначе слева оставался обрезанный завиток (замечание 2026-12-08).
    seams = hero_modes._spell_seams()
    alpha = hero_modes._image("spells.png").getchannel("A")
    tall = [sum(1 for y in range(alpha.height) if alpha.getpixel((x, y)))
            for x in range(alpha.width)]
    # Края всех клеток — там, где завитки соседей сходятся: столбец тонкий
    # относительно самого широкого столбца своей же клетки
    edges = []
    for i in range(hero_modes.ICON_CELLS):
        x0, x1 = seams[i], seams[i + 1]
        inner = max(tall[x0:x1]) or 1
        edges.append(max(tall[x0], tall[x1 - 1]) / float(inner))
    widths = [hero_modes._spell_cell(i).width
              for i in range(hero_modes.ICON_CELLS)
              if hero_modes._spell_cell(i) is not None]
    check("книга заклинаний: иконка обрезана по шву, а не по завитку",
          max(edges) <= 0.45 and min(widths) >= 60 and max(widths) <= 78
          and len(set(seams)) == len(seams),
          "край/макс %.2f, ширины %d..%d" % (max(edges), min(widths),
                                            max(widths)))
    # Запись книги — медальон сверху, под ним название и уровень владения
    # (просьба 2026-12-09: 4–5 столбцов вместо двух, текст под спрайтом).
    cw, ch, cols, _rows = hero_modes._layout(33)
    check("книга заклинаний: пять столбцов, а не два",
          cols == 5 and hero_modes.COLUMNS[0] == 5,
          "столбцов %d (ячейка %d×%d)" % (cols, cw, ch))
    probe = Image.new("RGB", (cw, ch), (200, 180, 150))
    probe_draw = ImageDraw.Draw(probe)
    hero_modes._draw_entry(probe, probe_draw, by_name["Magic Arrow"], (0, 0),
                           (cw, ch))
    ppx = probe.load()
    metrics = hero_modes._entry_metrics_for(cw, ch)
    icon_h = metrics["icon_h"]
    inked = [(x, y) for y in range(ch) for x in range(cw)
             if sum(ppx[x, y]) < 420]
    icon_ink = [(x, y) for x, y in inked if y <= icon_h]
    text_ink = [(x, y) for x, y in inked if y > icon_h]
    check("книга заклинаний: текст под спрайтом, а не сбоку",
          bool(icon_ink) and bool(text_ink)
          and min(y for _x, y in text_ink) > max(y for _x, y in icon_ink),
          "иконка до y=%s, текст с y=%s"
          % (max(y for _x, y in icon_ink) if icon_ink else None,
             min(y for _x, y in text_ink) if text_ink else None))
    # Медальон прижат к верху ячейки: иначе у названия в две строки иконка
    # съезжала бы ниже, чем у названия в одну (замечание 2026-12-09)
    check("книга заклинаний: медальон прижат к верху ячейки",
          bool(icon_ink) and min(y for _x, y in icon_ink) == 0,
          "верх иконки y=%s" % (min(y for _x, y in icon_ink) if icon_ink
                                 else None))
    # И спрайт, и текст стоят по центру колонки (центры чернил сходятся)
    icon_mid = (min(x for x, _y in icon_ink)
                + max(x for x, _y in icon_ink)) / 2.0
    text_mid = (min(x for x, _y in text_ink)
                + max(x for x, _y in text_ink)) / 2.0
    check("книга заклинаний: спрайт и текст по центру колонки",
          abs(icon_mid - text_mid) <= 3.0,
          "центр иконки %.1f, текста %.1f" % (icon_mid, text_mid))
    # Запись не вылезает за свою ячейку — иначе соседние колонки слипаются
    check("книга заклинаний: запись не вылезает за свою ячейку",
          bool(inked) and min(x for x, _y in inked) >= 1
          and max(x for x, _y in inked) <= cw - 2
          and max(y for _x, y in inked) <= ch - 1,
          "чернила x %d..%d, y %d..%d в ячейке %d×%d"
          % (min(x for x, _y in inked), max(x for x, _y in inked),
             min(y for _x, y in inked), max(y for _x, y in inked), cw, ch))
    # Сетка строк влезает в страницу: последняя строка не наезжает на орнамент
    _areas = hero_modes._text_areas()
    page_h = _areas[0][3] - _areas[0][1]
    need_h = _rows * ch + (_rows - 1) * hero_modes._px(hero_modes.GAP_Y)
    check("книга заклинаний: сетка строк влезает в страницу",
          need_h <= page_h, "строк %d×%d = %d при странице %d"
          % (_rows, ch, need_h, page_h))
    # Зазор по вертикали — как по горизонтали (замечание 2026-12-09: было
    # в 3–4 раза больше, строки выглядели разреженными)
    gap_y = hero_modes._px(hero_modes.GAP_Y)
    gap_x = hero_modes._px(hero_modes.GAP_X) + cw - metrics["icon_w"]
    check("книга заклинаний: зазор между строк не больше горизонтального",
          gap_y <= gap_x + 2, "по вертикали %d, по горизонтали %d"
          % (gap_y, gap_x))
    # На страницу должно влезать семь строк (просьба 2026-12-09: «сделать
    # вертикальный зазор ещё меньше, в идеале уместить 7 строк»): ячейка
    # упирается в предел `_cell_cap`, в ней иконка чуть мельче колонки,
    # а шрифт названия остаётся крупным (max_h в `_entry_metrics`)
    check("книга заклинаний: на страницу влезает семь строк",
          _rows == hero_modes.ROWS_MIN == 7
          and ch == hero_modes._cell_cap()
          and metrics["height"] <= ch
          and metrics["icon_w"] < cw - 2 * hero_modes._px(1),
          "строк %d, ячейка %d (предел %d), шрифт %d, медальон %d×%d"
          % (_rows, ch, hero_modes._cell_cap(), metrics["font"],
             metrics["icon_w"], metrics["icon_h"]))
    # Зазор и число строк — в метаданных рядом со спрайтом, как и остальные
    # константы сетки: иначе json и код разъезжаются
    meta = hero_modes._json(hero_modes.META_PATH)
    check("книга заклинаний: зазор и число строк совпадают с json",
          meta.get("gap") == [hero_modes.GAP_X, hero_modes.GAP_Y]
          and meta.get("rows") == hero_modes.ROWS_MIN,
          "%s" % ({k: meta.get(k) for k in ("gap", "rows")},))
    # Длинный список ужимается, а не вылезает за низ страницы
    cw62, ch62, cols62, rows62 = hero_modes._layout(62)
    check("книга заклинаний: 62 заклинания влезают в две страницы",
          cols62 == 5 and 2 * cols62 * rows62 >= 62
          and hero_modes._entry_metrics_for(cw62, ch62)["height"] <= ch62,
          "сетка %d×%d при ячейке %d×%d" % (cols62, rows62, cw62, ch62))
    # Страницы заполняются поровну (иначе при 33 заклинаниях вторая пустая)
    per_page = cols * _rows
    slices = hero_modes._page_slices(33, per_page, cols)
    counts = [stop - start for start, stop in slices]
    rows_used = [(n + cols - 1) // cols for n in counts]
    check("книга заклинаний: две страницы заполняются поровну",
          len(slices) == 2 and all(n <= per_page for n in counts)
          and max(rows_used) - min(rows_used) <= 1,
          "%s при ёмкости %d (строк %s)" % (slices, per_page, rows_used))
    # Короткий список остаётся на одной странице, а не половинится впустую
    small = hero_modes._page_slices(cols * 2, per_page, cols)
    big = hero_modes._page_slices(per_page, per_page, cols)
    check("книга заклинаний: одну страницу делим, только когда она забита",
          small == [(0, cols * 2)] and len(big) == 2,
          "%d заклинаний -> %s, %d -> %s" % (cols * 2, small, per_page, big))
    # Рамок школ в книге нет совсем (решение 2026-12-08): ни функции, ни
    # файлов `school_*.png`; в JSON осталась только компактная запись.
    leftovers = sorted(n for n in os.listdir(hero_modes.DIR)
                       if n.startswith("school_"))
    entry = [hero_modes._json(hero_modes.META_PATH).get(key)
             for key in ("columns", "name_char_px", "name_min", "name_max")]
    check("книга заклинаний: рамок школ нет совсем",
          not hasattr(hero_modes, "school_frame") and not leftovers
          and entry == [list(hero_modes.COLUMNS), hero_modes.NAME_CHAR_PX,
                        hero_modes.NAME_MIN, hero_modes.NAME_MAX],
          "файлов рамок %s, метаданные %s" % (leftovers or "нет", entry))

    pack = hero_modes.backpack_image(hero)
    check("рюкзак: картинка на подложке Bkpack с сеткой 8×8",
          pack is not None and pack.width > 369 and pack.height > 369,
          "%s" % ((pack.size if pack is not None else None),))
    no_items = hero_modes.backpack_image(dict(hero, backpack=[]))
    check("рюкзак: предметы нарисованы в слотах",
          pack is not None and no_items is not None
          and differs(pack.convert("RGB"), no_items.convert("RGB")))
    check("рюкзак: режимы попапа героя — три и рюкзак/книга не окно",
          hero_modes.MODE_COUNT == 3
          and hero_modes.MODE_TITLES[1] == "рюкзак"
          and hero_modes.popup_image(hero, hero_modes.MODE_HERO) is None)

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
    campaign_portraits = [gm1anim.hero_portrait(hid, 64)
                          for hid in range(144, 156)]
    check("портреты: все 12 героев кампаний имеют отдельный кадр",
          all(icon is not None and icon.getbbox() for icon in campaign_portraits)
          and len({icon.tobytes() for icon in campaign_portraits}) == 12,
          "id 144–155")
    gelu = hero_window.hero_window({"hero_id": 148, "name": "Gelu"})
    px, py = hero_window.PORTRAIT_POS
    check("портрет кампании: окно героя показывает портрет Джелу",
          gelu.crop((px, py, px + 58, py + 64)).convert("RGB").tobytes()
          == gm1anim.hero_portrait(148, 64).convert("RGB").tobytes(),
          "кадр 148")
    check("подписи подсказок берутся из sprite_popups",
          sprite_popups.mine_title(MINE) == "Золотая шахта"
          and sprite_popups.owner_line(0).startswith("владелец: ")
          and sprite_popups.dwelling_title(DWELLING) == "Портал славы")

    print()
    if FAILS:
        print("ИТОГ: %d проверок FAIL -> %s" % (len(FAILS), ", ".join(FAILS)))
        return 1
    print("ИТОГ: все проверки PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
