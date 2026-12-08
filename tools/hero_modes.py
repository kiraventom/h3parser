#!/usr/bin/env python3
"""Второй и третий режимы попапа героя: весь рюкзак и книга заклинаний.

Попап героя по клику правой кнопкой переключается между тремя видами
(`gm1gui.PlayerView.hero_mode`):

  0. `hero_window.hero_window` — обычный экран героя (режим по умолчанию);
  1. `backpack_image` — весь рюкзак: 8×8 слотов на игровой подложке `Bkpack`;
  2. `spellbook_image` — книга заклинаний: разворот `Spelbk2`, заклинания
     героя с названиями и уровнем владения школой, по две страницы.

Ассеты — `data/hero_modes/` (шаг `hero_modes` в `gen_sprites.py`):

  * `backpack.png` — `Bkpack.png` с вики (369×369: ровно 8×8 слотов по 46 px);
  * `spellbook.png` — `Spelbk2.png` (800×600, разворот книги с четырьмя
    закладками школ внизу);
  * `spells.png` — `Spells.png` (HotA, полоса 4645×59): 70 иконок заклинаний
    по id, шаг 4645/70 = 66.36, поэтому клетка режется по `round(i * шаг)`.

Рамок школ (`SplevA/F/E/W` с вики) в книге нет: по решению человека
2026-12-08 они убраны совсем — записи стоят прямо на коже страницы.

Правки 2026-12-08 по замечаниям человека (вторая итерация):

  * спрайт обрезан до страниц (`BOOK_BOX`): обложка с орнаментом, мраморная
    рамка окна, каменный стол и закладки школ вниз в попап не едут (вариант
    «только страницы» выбран человеком);
  * весь попап увеличен в `BOOK_SCALE` = 1.5 раза: обрезка растягивается
    LANCZOS'ом, а текст рисуется сразу в конечном размере (не мылом);
  * текст в книге — чёрный и без обводки (`INK`), уровень владения школой
    пишется тем же цветом, что и название (по школе больше не красим);
  * у заклинаний «всех школ» (Magic Arrow, Visions) стоит максимальный
    уровень владения среди школ героя (`best_school_level`) — раньше было
    слово «все», а какую школу считать их уровнем, было неясно;
  * название и уровень стоят плотным блоком по центру записи: зазора
    «название сверху, уровень по нижнему краю» больше нет.

Уровень владения школой берётся из вторичных навыков героя (Fire Magic = 14,
Air = 15, Water = 16, Earth = 17), а `уровень` и `школа` самого заклинания —
из `data/spells_meta.json` (снято с таблицы `List of spells` вики).

Если картинок нет, обе функции возвращают None — `gm1gui` тогда показывает
прежнюю текстовую подсказку.
"""
import json
import os

from PIL import Image, ImageDraw

import gm1anim
import popup_canvas

DIR = os.path.join(gm1anim.DATA_DIR, "hero_modes")
META_PATH = os.path.join(DIR, "hero_modes.json")
SPELLS_META_PATH = os.path.join(gm1anim.DATA_DIR, "spells_meta.json")

#: Номера режимов попапа героя (по клику ПКМ по герою — по кругу).
MODE_HERO = 0
MODE_BACKPACK = 1
MODE_SPELLBOOK = 2
MODE_COUNT = 3

#: Имена режимов — для подписи в тестах и отладке.
MODE_TITLES = ("окно героя", "рюкзак", "книга заклинаний")

#: Школа заклинания -> id вторичного навыка, который её усиливает.
SCHOOL_SKILLS = {"fire": 14, "air": 15, "water": 16, "earth": 17}
SCHOOL_NAMES = {"fire": "огонь", "air": "воздух", "water": "вода",
                "earth": "земля", "all": "все школы"}

#: Уровень владения школой -> короткое слово в записи заклинания.
LEVEL_WORDS = {"Basic": "Баз.", "Advanced": "Продв.", "Expert": "Эксп."}
LEVEL_RANK = {"Basic": 1, "Advanced": 2, "Expert": 3}

#: Границы книги внутри `spellbook.png` (x0, y0, x1, y1). Вокруг страниц на
#: исходнике обложка с орнаментом, мраморная рамка окна и каменный стол — в
#: попапе их нет (просьба 2026-12-08: «спрайт фона обрезать по границам книги»;
#: вариант «только страницы» выбран человеком). Запас 2 px — чтобы не срезать
#: золотую рамку страницы.
BOOK_BOX = (68, 44, 737, 452)
#: Во сколько раз попап крупнее исходного спрайта («скейлнуть раза в 1.5»).
BOOK_SCALE = 1.5
#: Разворот книги: прямоугольники страниц в координатах спрайта (без корешка
#: и золотой рамки).
BOOK_PAGES = ((70, 46, 392, 450), (402, 46, 735, 450))
#: Цвет текста в книге: чёрный, без обводки (просьба 2026-12-08).
INK = (0, 0, 0)
#: Поля внутри страницы под записи — в координатах спрайта.
PAGE_PAD = (12, 8)
#: Размер записи заклинания в координатах спрайта. Рамок школ в книге нет
#: (2026-12-08), поэтому запись компактная: иконка слева, название и уровень
#: владения — справа, плотным блоком.
ENTRY = (120, 32)
#: Промежутки сетки записей — в координатах спрайта, как и `ENTRY`.
GAP_X = 4
GAP_Y = 2
#: Масштабы записи от «как в игре» до мелкого: подбирается под число
#: заклинаний, чтобы все влезли на два разворота.
SCALES = (1.0, 0.95, 0.9, 0.85, 0.8, 0.75, 0.7, 0.65, 0.6, 0.55,
          0.5, 0.45, 0.4)
BACKPACK_CELLS = 8                # рюкзак в игре — 8×8 слотов
BACKPACK_ICON = 38                # иконка артефакта в слоте 46×46

_TABLES = {}


def _image(name):
    """Картинка из `data/hero_modes/` (кеш на процесс); None, если нет."""
    path = os.path.join(DIR, name)
    if path not in _TABLES:
        try:
            _TABLES[path] = Image.open(path).convert("RGBA")
        except OSError:
            _TABLES[path] = None
    return _TABLES[path]


def _px(value):
    """Логический размер (координаты спрайта) -> пиксели готовой картинки."""
    return int(round(value * BOOK_SCALE))


def _book():
    """Разворот книги: обрезан по `BOOK_BOX` и увеличен в `BOOK_SCALE`.

    Кеш на процесс: обрезка с ресайзом LANCZOS не бесплатная, а книга
    одна на все попапы. None — если спрайта нет (тогда `gm1gui` покажет
    текстовую подсказку).
    """
    book = _image("spellbook.png")
    if book is None:
        return None
    if "book" not in _TABLES:
        x0, y0, x1, y1 = BOOK_BOX
        if 0 <= x0 < x1 <= book.width and 0 <= y0 < y1 <= book.height:
            crop = book.crop(BOOK_BOX)
        else:                       # спрайт не тот — берём как есть
            crop = book
        _TABLES["book"] = crop.resize((_px(crop.width), _px(crop.height)),
                                      Image.LANCZOS)
    return _TABLES["book"]


def book_size():
    """Размер картинки книги (обрезанной и увеличенной); None без спрайта."""
    book = _book()
    return None if book is None else book.size


def _pages():
    """Прямоугольники страниц в пикселях готовой картинки."""
    dx, dy = BOOK_BOX[0], BOOK_BOX[1]
    return tuple((_px(x0 - dx), _px(y0 - dy), _px(x1 - dx), _px(y1 - dy))
                 for x0, y0, x1, y1 in BOOK_PAGES)


def _text_areas():
    """Прямоугольники под записи: страница минус поля `PAGE_PAD`.

    По краю страницы идёт золотой орнамент; записи не должны на него
    налезать, поэтому сетка считается уже с полями.
    """
    pad_x, pad_y = _px(PAGE_PAD[0]), _px(PAGE_PAD[1])
    return tuple((x0 + pad_x, y0 + pad_y, x1 - pad_x, y1 - pad_y)
                 for x0, y0, x1, y1 in _pages())


def _json(path):
    if path not in _TABLES:
        try:
            with open(path, encoding="utf-8") as fh:
                _TABLES[path] = json.load(fh)
        except (OSError, ValueError):
            _TABLES[path] = {}
    return _TABLES[path]


def spells_meta():
    """id заклинания -> {level, school} (из `data/spells_meta.json`)."""
    return _json(SPELLS_META_PATH)


def spell_level(sid):
    """Уровень заклинания (1..5) и школа; None, если таблицы нет."""
    item = spells_meta().get(str(sid))
    if not item:
        return None, None
    return item.get("level"), item.get("school")


def spell_icon(sid, size):
    """Иконка заклинания из полосы `Spells.png` (клетка по id)."""
    sheet = _image("spells.png")
    if sheet is None or sid is None or sid < 0:
        return None
    count = 70
    pitch = sheet.width / float(count)
    x0 = int(round(sid * pitch))
    x1 = int(round((sid + 1) * pitch))
    if x0 >= sheet.width:
        return None
    cell = sheet.crop((x0, 0, min(x1, sheet.width), sheet.height))
    if cell.getbbox() is None:
        return None
    return popup_canvas.fit(cell, (size, size))


def hero_school_levels(hero):
    """Владение школами героя: {школа: Basic/Advanced/Expert}."""
    levels = {}
    for skill in hero.get("skills") or ():
        sid = skill.get("id")
        for school, skill_id in SCHOOL_SKILLS.items():
            if sid == skill_id and skill.get("level") in LEVEL_WORDS:
                levels[school] = skill["level"]
    return levels


def best_school_level(levels):
    """Самый высокий уровень владения среди школ героя (None — школ нет)."""
    best = None
    for level in levels.values():
        if best is None or LEVEL_RANK[level] > LEVEL_RANK[best]:
            best = level
    return best


def spell_rows(hero):
    """Заклинания героя для книги: имя, школа, уровень школы, иконка.

    Порядок — как в книге игры: сначала по уровню заклинания, потом по
    школе, потом по имени. У заклинаний «всех школ» (Magic Arrow, Visions)
    уровень школы не свой, а лучший из школ героя (решение 2026-12-08:
    вместо слова «все» — максимальный уровень любой из школ магии).
    """
    levels = hero_school_levels(hero)
    top = best_school_level(levels)
    rows = []
    for sid, name in enumerate_spells(hero):
        level, school = spell_level(sid)
        rank = top if school == "all" else levels.get(school)
        rows.append({
            "id": sid,
            "name": name,
            "spell_level": level,
            "school": school,
            "school_level": rank,
            "word": LEVEL_WORDS.get(rank, ""),
        })
    rows.sort(key=lambda r: ((r["spell_level"] or 9), str(r["school"]),
                             r["name"] or ""))
    return rows


def enumerate_spells(hero):
    """[(id, имя)] выученных заклинаний героя.

    `hero["spells"]` — только имена (так их собирает `gm1anim.extract_day`),
    а id нужен для иконки и уровня. Записи героя в сейве идут по порядку
    книги (id — позиция байта), но в `hero` доезжают лишь имена, поэтому
    id ищется по имени в `data/spells.json`; неизвестное имя — id -1
    (иконки и уровня не будет, запись всё равно показывается).
    """
    table = name_ids()
    out = []
    for name in hero.get("spells") or ():
        ids = table.get(name)
        out.append((ids[0] if ids else -1, name))
    return out


def name_ids():
    """Имя заклинания -> [id] из `data/spells.json` (кеш на процесс)."""
    if "names" not in _TABLES:
        table = {}
        for sid, name in (gm1anim._json_table("spells.json") or {}).items():
            table.setdefault(name, []).append(int(sid))
        _TABLES["names"] = table
    return _TABLES["names"]


def _layout(count):
    """Подобрать масштаб записи и сетку так, чтобы всё влезло на две страницы.

    Сетка считается в пикселях готовой картинки (страницы уже обрезаны и
    увеличены в `BOOK_SCALE`), а `ENTRY` и промежутки — в координатах
    спрайта, как и раньше: так `data/hero_modes/hero_modes.json` и тесты
    остаются в прежних числах.
    """
    pages = _text_areas()
    page_w = pages[0][2] - pages[0][0]
    page_h = pages[0][3] - pages[0][1]
    gap_x, gap_y = _px(GAP_X), _px(GAP_Y)
    for scale in SCALES:
        cw = max(_px(40), _px(ENTRY[0] * scale))
        ch = max(_px(20), _px(ENTRY[1] * scale))
        cols = max(1, (page_w + gap_x) // (cw + gap_x))
        rows = max(1, (page_h + gap_y) // (ch + gap_y))
        if 2 * cols * rows >= count:
            break
    else:
        scale = SCALES[-1]
        cw = max(_px(40), _px(ENTRY[0] * scale))
        ch = max(_px(20), _px(ENTRY[1] * scale))
        cols = max(1, (page_w + gap_x) // (cw + gap_x))
        rows = max(1, (page_h + gap_y) // (ch + gap_y))
    # запись тянется на всю ширину страницы, а не остаётся узкой колонкой:
    # так длинные названия влезают в одну строку, а поля слева/справа равные
    cw = (page_w - gap_x * (cols - 1)) // cols
    return scale, cw, ch, cols, rows


def _draw_entry(canvas, draw, row, xy, size):
    """Одна запись книги: иконка, название и уровень владения школой.

    Рамки нет: иконка стоит прямо на коже страницы, справа — название и
    сразу под ним уровень владения («Баз./Продв./Эксп.»). Оба текста
    чёрные, без обводки, в один цвет (2026-12-08): уровень больше не
    красится по школе, а название не обводится тёмным. Блок «название +
    уровень» центрируется по высоте записи — зазора между ними нет.
    """
    x, y = xy
    w, h = size
    icon_size = max(18, h - _px(4))
    icon = spell_icon(row.get("id"), icon_size)
    if icon is not None:
        canvas.paste(icon, (x + 2, y + (h - icon.height) // 2), icon)
    text_x = x + icon_size + _px(5)
    text_w = w - (text_x - x) - 2
    font = max(_px(8), min(_px(11), int(round(h * 0.30))))
    word_font = max(9, int(round(font * 0.72)))
    all_lines = _wrap(draw, row.get("name") or "", font, text_w)
    word = row.get("word") or ""
    line_h = font + _px(1)
    word_h = word_font + _px(1) if word else 0
    gap = _px(2) if word else 0
    # название — одной или двумя строками, сколько влезает по высоте записи:
    # в ужатом масштабе вторая строка налезла бы на уровень школы
    for limit in (2, 1):
        name_lines = all_lines[:limit]
        block = len(name_lines) * line_h + gap + word_h
        if block <= h or limit == 1:
            break
    if len(all_lines) > limit:
        name_lines[-1] = _ellipsis(draw, name_lines[-1], font, text_w)
    top = y + max(0, (h - block) // 2)
    for i, part in enumerate(name_lines):
        popup_canvas.text(draw, (text_x, top + i * line_h), part,
                          size=font, fill=INK, stroke=0)
    if word:
        popup_canvas.text(draw, (text_x, top + len(name_lines) * line_h + gap),
                          word, size=word_font, fill=INK, stroke=0)


def spellbook_image(hero):
    """Книга заклинаний героя: разворот `Spelbk2` с записями на двух страницах."""
    book = _book()
    if book is None:
        return None
    rows = spell_rows(hero)
    canvas = book.copy()
    draw = ImageDraw.Draw(canvas)
    areas = _text_areas()
    if not rows:
        popup_canvas.text(draw, (areas[0][0], areas[0][1] + _px(4)),
                          "заклинаний нет", size=_px(13), fill=INK, stroke=0)
        return canvas
    scale, cw, ch, cols, rows_per_page = _layout(len(rows))
    per_page = cols * rows_per_page
    gap_x, gap_y = _px(GAP_X), _px(GAP_Y)
    for page in range(2):
        x0, y0, x1, y1 = areas[page]
        chunk = rows[page * per_page:(page + 1) * per_page]
        if not chunk:
            continue
        grid_w = cols * cw + (cols - 1) * gap_x
        grid_h = rows_per_page * ch + (rows_per_page - 1) * gap_y
        left = x0 + max(0, (x1 - x0 - grid_w) // 2)
        top = y0 + max(0, (y1 - y0 - grid_h) // 2)
        for i, row in enumerate(chunk):
            cx = left + (i % cols) * (cw + 4)
            cy = top + (i // cols) * (ch + 3)
            _draw_entry(canvas, draw, row, (cx, cy), (cw, ch))
    return canvas


def backpack_image(hero):
    """Весь рюкзак героя: сетка 8×8 на игровой подложке `Bkpack`."""
    grid = _image("backpack.png")
    if grid is None:
        return None
    border = popup_canvas.meta()["border"]
    pad = 10
    width = grid.width + 2 * (border + pad)
    header_h = 64
    height = 2 * border + 2 * pad + header_h + 6 + grid.height
    canvas = popup_canvas.background(width, height)
    if canvas is None:
        return None
    canvas = canvas.copy()
    draw = ImageDraw.Draw(canvas)
    x = border + pad
    y = border + pad
    portrait = gm1anim.hero_portrait(hero.get("hero_id"), 64)
    if portrait is not None:
        canvas.paste(portrait, (x, y), portrait)
    name = (hero.get("name") or "").strip() or "без имени"
    items = hero.get("backpack") or []
    total = BACKPACK_CELLS * BACKPACK_CELLS
    popup_canvas.text(draw, (x + 72, y + 6), name, size=17, weight="semibold",
                      stroke=1)
    popup_canvas.text(draw, (x + 72, y + 32),
                      "рюкзак: %d из %d · надето: %d"
                      % (len(items), total, len(hero.get("artifacts") or [])),
                      size=12, fill=popup_canvas.DIM, stroke=1)
    grid_y = y + header_h + 6
    canvas.paste(grid, (x, grid_y), grid)
    cell = grid.width / float(BACKPACK_CELLS)
    for i, art in enumerate(items[:total]):
        icon = gm1anim.artifact_icon(art.get("artifact"), BACKPACK_ICON,
                                     art.get("sub", -1))
        if icon is None:
            continue
        cx = x + int(round((i % BACKPACK_CELLS) * cell
                           + (cell - icon.width) / 2.0))
        cy = grid_y + int(round((i // BACKPACK_CELLS) * cell
                                + (cell - icon.height) / 2.0))
        canvas.paste(icon, (cx, cy), icon)
    return canvas


def _ellipsis(draw, value, size, width):
    """Обрезать строку по ширине и поставить многоточие."""
    font = gm1anim._font(size)
    text = value
    while text and draw.textlength(text + "…", font=font) > width:
        text = text[:-1]
    return (text.rstrip() + "…") if text else "…"


def _wrap(draw, value, size, width):
    """Разбить строку по ширине (по словам) — как в `sprite_popups._wrap`."""
    font = gm1anim._font(size)
    words = str(value).split()
    lines = []
    current = ""
    for word in words:
        probe = word if not current else current + " " + word
        if draw.textlength(probe, font=font) <= width or not current:
            current = probe
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines or [""]


def popup_image(hero, mode):
    """Картинка попапа героя по режиму (RGB) или None, если не собрать."""
    if mode == MODE_BACKPACK:
        img = backpack_image(hero)
    elif mode == MODE_SPELLBOOK:
        img = spellbook_image(hero)
    else:
        return None
    if img is None:
        return None
    return img.convert("RGB")
