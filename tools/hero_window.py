#!/usr/bin/env python3
"""Окно героя «как в игре»: картинка 671×586 для подсказки в GUI-плеере.

Рисуется тем же Pillow, что и кадр таймлапса (`gm1anim`), поэтому окно можно
проверить в тестах без экрана. Раскладка — по фону `data/hero_ui/heroqscr.png`
(это `Heroscr3.png` с вики Heroes 3, вырезанный из игры экран героя): все
прямоугольники слотов уже нарисованы на фоне, код только вставляет в них
иконки и подписи.

Что попадает в окно:

  * портрет героя (58×64, по `hero_id`; у кампаний и HotA-замков портретов
    нет — рамка остаётся пустой, как на фоне);
  * имя, уровень и класс (`Knight`, `Overlord`, …);
  * четыре первичных навыка с иконками и значениями;
  * ряды ниже — как в окне героя из игры: в первой строке слева место
    специализации (её пока не рисуем — для неё в сейве нет данных), во
    второй — опыт слева и мана (с максимумом) справа от него;
  * восемь вторичных навыков: иконка уровня и две подписи справа —
    уровень (`Basic`/`Advanced`/`Expert`) и название навыка;
  * надетые артефакты по своим местам на кукле (шлем, плащ, амулет,
    оружие, щит, доспех, два кольца, сапоги, четыре misc-слота и `misc5`),
    машины (баллиста, телега, палатка, катапульта) и книга заклинаний —
    у книги бейдж с числом выученных заклинаний;
  * рюкзак — в ряду под куклой (пять видимых слотов, дальше «+N»);
  * армия — семь стеков в нижней полосе, портрет + количество.

Если передан `prev` (та же запись героя днём раньше), рисуется дифф как
в игре: навык и слово уровня зелёным, статы и отряды — «зачёркнутое старое
→ новое» (зелёное/красное), погибший отряд — полупрозрачным портретом
с «старое → 0», новый артефакт на кукле — зелёной рамкой в слоте.

Ничего не рисуется поверх, если данных нет: пустой слот остаётся фоном.
"""
import os

from PIL import Image, ImageChops, ImageDraw

import gm1anim

BG_PATH = os.path.join(gm1anim.HERO_UI_DIR, "heroqscr.png")
PSKILL_PATH = os.path.join(gm1anim.HERO_UI_DIR, "pskill.png")
SECSKILL_PATH = os.path.join(gm1anim.HERO_UI_DIR, "secskill.png")
SECSKILL_FIRST = 1                # в таблице Secsk32 первая клетка — пустая

SIZE = (671, 586)                 # размер фона Heroscr3.png
CELL = 44                         # сторона слота куклы на фоне

# --- геометрия фона ---------------------------------------------------------
# Прямоугольники слотов сняты с самого фона (связные области тёмной заливки
# внутри светлой рамки), поэтому иконки ложатся ровно в нарисованные места.
PORTRAIT_POS = (24, 22)           # портрет 58×64 в верхней левой рамке
NAME_POS = (94, 24)
LEVEL_POS = (94, 56)

STAT_SLOTS = ((31, 111), (101, 111), (171, 111), (241, 111))   # 44×43
STAT_LABELS = ("Атака", "Защита", "Магия", "Знания")

# Строки под первичными навыками: в первой (18,181) в игре стоит
# специализация героя, во второй (18,227) — опыт слева и мана справа.
# Раньше опыт рисовался на месте специализации, а мана — на месте опыта.
SPEC_SLOT = (18, 181)             # зарезервировано под специализацию
EXP_SLOT = (18, 227)
MANA_SLOT = (161, 227)            # правая колонка: иконка маны
EXP_TEXT = (66, 236)
MANA_TEXT = (209, 236)            # подпись справа от иконки маны

# Максимум маны: 10 × знания, дальше множитель навыка Intelligence.
# Проценты — из HotA (SoD давал 25/50/100 %, HotA уменьшил до 20/35/50 %);
# сверено с сейвами: у Кейтлин со Expert Intelligence и знаниями 20 в
# примере 323.GM1 ровно 300 маны, то есть 20×10×1.5.
INTELLIGENCE_SKILL = 24
INTELLIGENCE_BONUS = {"Basic": 0.20, "Advanced": 0.35, "Expert": 0.50}

# восемь вторичных навыков: две колонки по четыре
SKILL_SLOTS = ((18, 277), (161, 277), (17, 325), (161, 325),
               (18, 373), (161, 373), (18, 421), (160, 421))

# Места слотов на кукле — как в игре. Координаты взяты из окна героя VCMI
# (`CArtifactsOfHeroBase::slotPos`, 1:1 с оригинальной игрой) и сдвинуты на
# (-65, -8) — на столько виджет артефактов смещён в окне героя. Сверено с
# кадром из игры: шлем, амулет, доспех, оружие, щит, кольца, сапоги, misc и
# машины встают ровно в нарисованные на фоне рамки (см. tests).
SLOT_POS = {
    0: (444, 22),      # шлем (HEAD)
    1: (503, 234),     # плащ (SHOULDERS)
    2: (444, 72),      # амулет (NECK)
    3: (318, 61),      # оружие, правая рука (RIGHT_HAND)
    4: (497, 176),     # щит, левая рука (LEFT_HAND)
    5: (444, 123),     # доспех (TORSO)
    6: (366, 61),      # правое кольцо (RIGHT_RING)
    7: (545, 176),     # левое кольцо (LEFT_RING)
    8: (450, 287),     # сапоги (FEET)
    9: (318, 135),     # слот 1 (MISC1)
    10: (334, 185),    # слот 2 (MISC2)
    11: (350, 236),    # слот 3 (MISC3)
    12: (366, 287),    # слот 4 (MISC4)
    13: (499, 22),     # баллиста (MACH1)
    14: (545, 22),     # телега боеприпасов (MACH2)
    15: (545, 68),     # палатка первой помощи (MACH3)
    16: (545, 114),    # катапульта (MACH4)
    17: (545, 302),    # книга заклинаний (SPELLBOOK)
    18: (316, 287),    # слот 5 (MISC5)
}
# рюкзак — ряд под куклой: в игре видно пять слотов, остальное за стрелками
BACKPACK_SLOTS = tuple((338 + 46 * i, 357) for i in range(5))
BACKPACK_BADGE = (521, 404)       # «+N», если предметов в рюкзаке больше пяти

# армия: семь слотов 68×72 с шагом 72, начиная с x=12 (геометрия фона)
ARMY_COUNT = 7
ARMY_LEFT = 12
ARMY_STEP = 72
ARMY_TOP = 480
ARMY_PORTRAIT = (58, 64)          # портрет существа один в один, как в игре
ARMY_COUNT_Y = 547

ART_SIZE = 38                     # иконка артефакта в слоте 44×43
SKILL_ICON = 32                   # иконка вторичного навыка
SKILL_TEXT_DX = 46                # подписи навыка — справа от иконки
PSKILL_ICON = 30                  # иконка первичного навыка

TEXT = gm1anim.TEXT
DIM = gm1anim.DIM_TEXT
BADGE_BG = (26, 20, 16)
# дифф с прошлым днём: прирост — зелёный, уменьшение и потери — красный —
# как зелёный/красный текст окна героя в самой игре (его потеряли, когда
# окно стало картинкой).
ADD = (110, 230, 120)
GONE = (240, 100, 100)
# уровень навыка — словом по-русски: в окне все подписи русские, и слово
# «продвинутый»/«экспертный» зелёным читается как в игре
SKILL_LEVEL_WORDS = {"Basic": "базовый", "Advanced": "продвинутый",
                     "Expert": "экспертный"}
SKILL_LEVEL_RANK = {"Basic": 1, "Advanced": 2, "Expert": 3}


def _bg():
    """Фон окна (один раз на процесс).

    Синие заливки шаблона — это заглушки из игры: синим закрашены фигура
    куклы и пустые слоты. В живой игре на месте куклы стоит модель героя,
    а слоты залиты кожей, поэтому синее перекрашивается в тёмно-коричневый
    той же светлоты: жёлтый контур куклы и рамки остаются на месте.
    """
    if "bg" not in _bg.__dict__:
        try:
            _bg.bg = _recolor_blue(Image.open(BG_PATH).convert("RGB"))
        except OSError:
            _bg.bg = None
    return _bg.bg


def _recolor_blue(img):
    """Синие заливки фона -> тёмно-коричневые той же светлоты.

    Сделано на масках PIL, а не попиксельно: на 671×586 пиксельный цикл
    занимает ~190 мс и первый показ окна тормозит, а маски — ~10 мс.
    """
    r, g, b = img.split()
    mask = ImageChops.darker(
        b.point(lambda v: 255 if v > 55 else 0),
        ImageChops.darker(
            ImageChops.subtract(b, r).point(lambda v: 255 if v > 25 else 0),
            ImageChops.subtract(b, g).point(lambda v: 255 if v > 10 else 0)))
    src = ImageChops.lighter(ImageChops.lighter(r, g), b)
    brown = Image.merge("RGB", (src.point(lambda v: min(255, int(v * 0.66))),
                                src.point(lambda v: min(255, int(v * 0.44))),
                                src.point(lambda v: min(255, int(v * 0.30)))))
    return Image.composite(brown, img, mask)


def _sheet(path):
    """Таблица иконок (pskill/secskill) — один раз на процесс."""
    cache = _sheet.__dict__
    if path not in cache:
        try:
            cache[path] = Image.open(path).convert("RGBA")
        except OSError:
            cache[path] = None
    return cache[path]


def _secskill_cell(sid, level):
    """Клетка таблицы `Secsk32` для навыка `sid` уровня `level`.

    Таблица начинается с одной пустой клетки (рамка «навыка нет»), и только
    потом идут тройки skill × уровень: Pathfinding 1–3, Archery 4–6 и т. д.
    Без этой единицы иконка съезжала на предыдущий навык/уровень: у Магии
    земли была иконка Магии воды, у продвинутой Мудрости — базовая.
    У `Runes` (29) своих клеток в выгрузке `Secsk32` не было (таблица
    кончалась на Interference, 87). Теперь три иконы Runes дописаны в конец
    таблицы (`gen_sprites.py`, `data/hero_ui/secskill.png`: клетки 88–90),
    поэтому формула верна и для неё; если файла-таблицы старого размера нет,
    `_icon_cell` просто вернёт None и слот останется фоном.
    """
    step = {"Basic": 0, "Advanced": 1, "Expert": 2}.get(level, 0)
    return SECSKILL_FIRST + 3 * sid + step


def _icon_cell(sheet, index, size, count=None):
    """Клетка `index` (32×32) из таблицы иконок, вписанная в квадрат `size`."""
    if sheet is None or index is None or index < 0:
        return None
    cell = 32
    total = sheet.width // cell
    if count is not None:
        total = min(total, count)
    if index >= total:
        return None
    icon = sheet.crop((index * cell, 0, (index + 1) * cell, cell))
    if icon.getbbox() is None:
        return None
    return icon.resize((size, size), Image.LANCZOS)


def _text(draw, xy, text, size=13, fill=TEXT, weight="regular", anchor=None,
          stroke=2):
    """Подпись с тёмной обводкой: читается и на коже, и на золоте."""
    draw.text(xy, text, font=gm1anim._font(size, weight), fill=fill,
              anchor=anchor, stroke_width=stroke, stroke_fill=(12, 8, 6))


def _diff_text(draw, right, bottom, old, new, size=12, arrow="→",
               max_width=None):
    """Пара «старое → новое»: старое зачёркнуто и тусклое, новое цветное.

    Цвет — зелёный при приросте и красный при уменьшении (в том числе при
    потере отряда: там новое число — 0).
    """
    color = ADD if new > old else GONE
    limit = (CELL - 6) if max_width is None else max_width
    while size > 8:
        font = gm1anim._font(size, "semibold")
        w_old = draw.textlength(str(old), font=font)
        w_arr = draw.textlength(arrow, font=font)
        w_new = draw.textlength(str(new), font=font)
        if w_old + w_arr + w_new <= limit:
            break
        size -= 1
    font = gm1anim._font(size, "semibold")
    x = right - (w_old + w_arr + w_new)
    y = bottom - font.size - 1
    draw.text((x, y), str(old), font=font, fill=DIM,
              stroke_width=1, stroke_fill=(12, 8, 6))
    mid = y + font.size * 0.55
    draw.line([(x, mid), (x + w_old, mid)], fill=DIM, width=1)
    draw.text((x + w_old, y), arrow, font=font, fill=color,
              stroke_width=1, stroke_fill=(12, 8, 6))
    draw.text((x + w_old + w_arr, y), str(new), font=font, fill=color,
              stroke_width=1, stroke_fill=(12, 8, 6))


def _paste(canvas, icon, slot, size=None):
    """Вставить иконку по центру слота (slot — левый верхний угол слота)."""
    if icon is None:
        return False
    x = slot[0] + (CELL - icon.width) // 2
    y = slot[1] + (CELL - icon.height) // 2
    canvas.paste(icon, (x, y), icon)
    return True


def _badge(canvas, draw, xy, text, size=11):
    """Маленькая плашка с числом (число заклинаний в книге, «+N» рюкзака)."""
    font = gm1anim._font(size)
    box = draw.textbbox((0, 0), text, font=font)
    w, h = box[2] - box[0] + 4, box[3] - box[1] + 2
    draw.rectangle([xy[0], xy[1], xy[0] + w, xy[1] + h], fill=BADGE_BG,
                   outline=(120, 100, 60))
    draw.text((xy[0] + 2 - box[0], xy[1] + 1 - box[1]), text, font=font,
              fill=TEXT)


def hero_class_name(hero):
    """Класс героя по байту `hero_class` (0..17 — базовые замки и Conflux).

    У героев HotA (`Cove`, `Factory`, `Bulwark`) и кампаний классы 18+, и
    названий для них в `data/heroes.json` нет — тогда возвращается None.
    """
    classes = gm1anim.hero_classes()
    cls = hero.get("hero_class")
    if isinstance(cls, int) and 0 <= cls < len(classes):
        return classes[cls]
    return None


def max_mana(hero):
    """Максимум маны героя: 10 × знания, плюс множитель Intelligence.

    Базовая формула — с вики: «maximum spell points equal to ten times his
    knowledge», дальше второй навык Intelligence даёт +20/35/50 % в HotA.
    None — если в записи героя нет первичных навыков.
    """
    prim = hero.get("prim")
    if not prim or len(prim) < 4:
        return None
    total = prim[3] * 10                 # знания × 10
    bonus = 0.0
    for skill in hero.get("skills") or ():
        if skill.get("id") == INTELLIGENCE_SKILL:
            bonus = max(bonus, INTELLIGENCE_BONUS.get(skill.get("level"), 0.0))
    return int(round(total * (1.0 + bonus)))


def hero_window(hero, spells_total=None, prev=None):
    """Собрать картинку окна героя (PIL RGB 671×586) по данным дня.

    `hero` — запись из `gm1anim.extract_day(...)['heroes']`: там уже есть
    уровень, статы, надетые артефакты, рюкзак, машины, навыки и армия.
    `prev` — та же запись днём раньше (по `hero_id`); если она есть, то
    изменения показываются как в игре: новый навык (или его уровень),
    статы и отряды — «старое → новое» (зелёное — прирост, красное —
    уменьшение), погибший отряд — полупрозрачным портретом с «было → 0»,
    новые артефакты — зелёной рамкой в слоте.
    None — если фон окна не найден (тогда GUI показывает текстовую подсказку).
    """
    bg = _bg()
    if bg is None:
        return None
    canvas = bg.copy()
    draw = ImageDraw.Draw(canvas)

    # --- портрет, имя, уровень, класс ------------------------------------
    portrait = gm1anim.hero_portrait(hero.get("hero_id"), 64)
    if portrait is not None:
        # портрет — 58×64 в рамке; вписываем по высоте, чтобы не растянуть
        canvas.paste(portrait, (PORTRAIT_POS[0], PORTRAIT_POS[1]), portrait)
    name = (hero.get("name") or "").strip()
    if name:
        _text(draw, NAME_POS, name, size=21, weight="semibold")
    level = hero.get("level")
    if level:
        cls = hero_class_name(hero)
        label = "Уровень %d" % level + (", %s" % cls if cls else "")
        _text(draw, LEVEL_POS, label, size=13, fill=DIM)

    # --- первичные навыки, опыт, мана ------------------------------------
    pskill = _sheet(PSKILL_PATH)
    prim = list(hero.get("prim") or [0, 0, 0, 0])
    prev_prim = list(prev.get("prim") or []) if prev else []
    for i, slot in enumerate(STAT_SLOTS):
        if i < len(STAT_LABELS):
            _text(draw, (slot[0] + CELL // 2, slot[1] - 13), STAT_LABELS[i],
                  size=10, fill=DIM, anchor="mm", stroke=1)
        icon = _icon_cell(pskill, i, PSKILL_ICON)
        if icon is not None:
            canvas.paste(icon, (slot[0] + (CELL - icon.width) // 2,
                                slot[1] + 2), icon)
        if i < len(prim):
            old = prev_prim[i] if i < len(prev_prim) else None
            if old is not None and old != prim[i]:
                # статы: два числа, зачёркнутое старое → новое зелёным
                _diff_text(draw, slot[0] + CELL - 3, slot[1] + CELL - 2,
                           old, prim[i])
            else:
                _text(draw, (slot[0] + CELL - 3, slot[1] + CELL - 2),
                      str(prim[i]), size=15, weight="semibold", anchor="rs")

    # опыт — слева, мана (с максимумом) — в правой колонке той же строки
    mana = hero.get("mana")
    mana_max = max_mana(hero)
    if mana is not None and mana_max is not None:
        mana_text = "мана %d/%d" % (mana, mana_max)
    elif mana is not None:
        mana_text = "мана %d" % mana
    else:
        mana_text = ""
    experience = hero.get("experience")
    for index, slot, text_pos, text in (
            (4, EXP_SLOT, EXP_TEXT,
             "опыт %d" % experience if experience is not None else ""),
            (5, MANA_SLOT, MANA_TEXT, mana_text)):
        icon = _icon_cell(pskill, index, PSKILL_ICON)
        if icon is not None:
            canvas.paste(icon, (slot[0] + (CELL - PSKILL_ICON) // 2,
                                slot[1] + 6), icon)
        if text:
            _text(draw, text_pos, text, size=14)

    # --- вторичные навыки -------------------------------------------------
    secskill = _sheet(SECSKILL_PATH)
    # уровни навыков вчера — чтобы показать «зелёным то, что получено»
    prev_skills = {}
    if prev:
        for skill in prev.get("skills") or ():
            prev_skills[skill.get("id")] = skill.get("level")
    for i, skill in enumerate((hero.get("skills") or [])[:len(SKILL_SLOTS)]):
        slot = SKILL_SLOTS[i]
        level = skill.get("level")
        icon = _icon_cell(secskill, _secskill_cell(skill.get("id", 0), level),
                          SKILL_ICON)
        _paste(canvas, icon, slot)
        # подписи справа от иконки, как в игре: уровень сверху, название снизу
        was = prev_skills.get(skill.get("id")) if prev else None
        new_skill = bool(prev) and skill.get("id") not in prev_skills
        raised = (prev is not None and was is not None
                  and SKILL_LEVEL_RANK.get(level, 0) > SKILL_LEVEL_RANK.get(was, 0))
        level_color = ADD if (new_skill or raised) else DIM
        name_color = ADD if new_skill else TEXT
        if level:
            label = SKILL_LEVEL_WORDS.get(level, level)
            _text(draw, (slot[0] + SKILL_TEXT_DX, slot[1] + 9), label,
                  size=11, fill=level_color, stroke=1)
        name = (skill.get("name") or "").strip()
        if name:
            _text(draw, (slot[0] + SKILL_TEXT_DX, slot[1] + 25), name,
                  size=12, fill=name_color, stroke=1)

    # --- надетые артефакты, машины и книга заклинаний ---------------------
    # `slot` из сейва — это ArtifactPosition: 0 шлем … 12 слот 4, 13–16 машины,
    # 17 книга заклинаний, 18 слот 5. Место на фоне у каждого слота своё
    # (SLOT_POS), поэтому артефакт встаёт туда, где его рисует игра.
    # `sub` нужен свиткам: на иконке свитка рисуется заклинание, которое в нём
    # лежит (`gm1anim.artifact_icon` берёт его из `data/spell_scroll.*`).
    # что было надето вчера — чтобы обвести зелёной рамкой новое
    prev_art = set()
    if prev:
        for art in (prev.get("artifacts") or []) + (prev.get("machines") or []):
            prev_art.add((art.get("slot"), art.get("artifact"),
                          art.get("sub", -1)))
    for art in (hero.get("artifacts") or []) + (hero.get("machines") or []):
        slot_no = art.get("slot")
        pos = SLOT_POS.get(slot_no)
        if pos is None:
            continue
        icon = gm1anim.artifact_icon(art.get("artifact"), ART_SIZE,
                                     art.get("sub", -1))
        if icon is not None and prev is not None and (
                slot_no, art.get("artifact"), art.get("sub", -1)) not in prev_art:
            # новый артефакт на кукле — зелёная рамка вокруг слота
            draw.rectangle([pos[0], pos[1],
                            pos[0] + CELL - 1, pos[1] + CELL - 1],
                           outline=ADD, width=2)
        _paste(canvas, icon, pos)
        if slot_no == 17 and icon is not None:
            total = spells_total
            if total is None:
                total = len(hero.get("spells") or [])
            if total:
                _badge(canvas, draw, (pos[0] + CELL - 14, pos[1] + CELL - 15),
                       str(total))

    # --- рюкзак -----------------------------------------------------------
    backpack = hero.get("backpack") or []
    for art, slot in zip(backpack, BACKPACK_SLOTS):
        _paste(canvas, gm1anim.artifact_icon(art.get("artifact"), ART_SIZE,
                                             art.get("sub", -1)), slot)
    if len(backpack) > len(BACKPACK_SLOTS):
        _badge(canvas, draw, BACKPACK_BADGE,
               "+%d" % (len(backpack) - len(BACKPACK_SLOTS)), size=12)

    # --- армия ------------------------------------------------------------
    stacks = (hero.get("army_stacks") or [])[:ARMY_COUNT]
    # Отряды вчерашнего дня — списком, а не словарём: в армии бывают два
    # стека одного и того же существа. Текущий стек ищет среди вчерашних
    # первое совпадение по существу, оставшиеся вчерашние — погибшие.
    pool = list(prev.get("army_stacks") or []) if prev else []
    for i, stack in enumerate(stacks):
        left = ARMY_LEFT + i * ARMY_STEP
        portrait = gm4_portrait(stack.get("creature"))
        if portrait is not None:
            canvas.paste(portrait, (left + (ARMY_STEP - portrait.width) // 2,
                                    ARMY_TOP), portrait)
        cid = stack.get("creature")
        was = None
        for j, old in enumerate(pool):
            if old.get("creature") == cid:
                was = old.get("count") or 0
                pool.pop(j)
                break
        count = stack.get("count") or 0
        if prev is not None and was is None:
            # отряда вчера не было — он новый: зачёркнутый 0 → число зелёным
            # (так же показывается отряд, пополнившийся с нуля)
            _diff_text(draw, left + ARMY_STEP - 8, ARMY_COUNT_Y, 0, count,
                       size=13, max_width=ARMY_STEP - 16)
        elif was is not None and was != count:
            # отряд изменился: зачёркнутое старое → новое (зелёное/красное)
            _diff_text(draw, left + ARMY_STEP - 8, ARMY_COUNT_Y, was, count,
                       size=13, max_width=ARMY_STEP - 16)
        elif count:
            _text(draw, (left + ARMY_STEP - 8, ARMY_COUNT_Y), str(count),
                  size=13, weight="semibold", anchor="rb")
    # погибшие отряды: спрайт полупрозрачный и «старое → 0» красным
    died = [(old.get("creature"), old.get("count") or 0) for old in pool]
    for offset, (cid, cnt) in enumerate(died[:ARMY_COUNT - len(stacks)]):
        left = ARMY_LEFT + (len(stacks) + offset) * ARMY_STEP
        portrait = gm4_portrait(cid)
        if portrait is not None:
            ghost = portrait.copy()
            ghost.putalpha(ghost.getchannel("A").point(lambda v: int(v * 0.35)))
            canvas.paste(ghost, (left + (ARMY_STEP - ghost.width) // 2,
                                 ARMY_TOP), ghost)
        _diff_text(draw, left + ARMY_STEP - 8, ARMY_COUNT_Y, cnt, 0,
                   size=13, max_width=ARMY_STEP - 16)
    return canvas


def gm4_portrait(cid):
    """Портрет существа для полосы армии (HotA-без портрета — спрайт с карты)."""
    portrait = gm1anim.creature_portrait(cid, ARMY_PORTRAIT[1])
    if portrait is None:
        portrait = gm1anim.creature_map_icon(cid, ARMY_PORTRAIT[1])
    return portrait


def save_png(hero, path, spells_total=None, prev=None):
    """Отладочная выгрузка окна героя в PNG (для тестов и ручной проверки)."""
    img = hero_window(hero, spells_total=spells_total, prev=prev)
    if img is not None:
        img.save(path)
    return img
