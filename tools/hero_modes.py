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
    по id, шаг 4645/70 = 66.36, поэтому клетка режется по `round(i * шаг)`;
  * `school_air/fire/earth/water.png` — `SplevA/F/E/W` с вики: рамка записи
    заклинания в цвете школы (в игре ею обведена строка «иконка + название»).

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
LEVEL_COLORS = {"Basic": popup_canvas.DIM, "Advanced": popup_canvas.TEXT,
                "Expert": popup_canvas.ADD}

#: Разворот книги: прямоугольники страниц (без корешка и золотой рамки).
BOOK_PAGES = ((70, 46, 392, 450), (402, 46, 735, 450))
ENTRY = (214, 59)                 # запись заклинания — размер рамки школы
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


def school_frame(school, size):
    """Рамка записи заклинания в цвете школы (None — школы нет/нет файла)."""
    if not school or school == "all":
        return None
    img = _image("school_%s.png" % school)
    return popup_canvas.fit(img, size)


def hero_school_levels(hero):
    """Владение школами героя: {школа: Basic/Advanced/Expert}."""
    levels = {}
    for skill in hero.get("skills") or ():
        sid = skill.get("id")
        for school, skill_id in SCHOOL_SKILLS.items():
            if sid == skill_id and skill.get("level") in LEVEL_WORDS:
                levels[school] = skill["level"]
    return levels


def spell_rows(hero):
    """Заклинания героя для книги: имя, школа, уровень школы, иконка.

    Порядок — как в книге игры: сначала по уровню заклинания, потом по
    школе, потом по имени. У заклинаний «всех школ» (Magic Arrow, Visions)
    уровня школы нет — они не усиливаются школой.
    """
    levels = hero_school_levels(hero)
    rows = []
    for sid, name in enumerate_spells(hero):
        level, school = spell_level(sid)
        rank = levels.get(school)
        rows.append({
            "id": sid,
            "name": name,
            "spell_level": level,
            "school": school,
            "school_level": rank,
            "word": LEVEL_WORDS.get(rank, "все" if school == "all" else ""),
            "color": LEVEL_COLORS.get(rank, popup_canvas.DIM),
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
    """Подобрать масштаб записи и сетку так, чтобы всё влезло на две страницы."""
    page_w = BOOK_PAGES[0][2] - BOOK_PAGES[0][0]
    page_h = BOOK_PAGES[0][3] - BOOK_PAGES[0][1]
    for scale in SCALES:
        cw = max(40, int(round(ENTRY[0] * scale)))
        ch = max(20, int(round(ENTRY[1] * scale)))
        cols = max(1, (page_w + 4) // (cw + 4))
        rows = max(1, (page_h + 3) // (ch + 3))
        if 2 * cols * rows >= count:
            return scale, cw, ch, cols, rows
    scale = SCALES[-1]
    cw = max(40, int(round(ENTRY[0] * scale)))
    ch = max(20, int(round(ENTRY[1] * scale)))
    cols = max(1, (page_w + 4) // (cw + 4))
    rows = max(1, (page_h + 3) // (ch + 3))
    return scale, cw, ch, cols, rows


def _draw_entry(canvas, draw, row, xy, size):
    """Одна запись книги: рамка школы, иконка, название и уровень владения."""
    x, y = xy
    w, h = size
    frame = school_frame(row.get("school"), (w, h))
    if frame is not None:
        canvas.paste(frame, (x, y), frame)
    # иконка — в левом поле рамки, с отступом от орнамента
    icon_size = max(18, h - 10)
    icon = spell_icon(row.get("id"), icon_size)
    if icon is not None:
        canvas.paste(icon, (x + 4, y + (h - icon.height) // 2), icon)
    text_x = x + icon_size + 8
    text_w = w - text_x + x - 4
    font = max(8, min(11, int(round(h * 0.26))))
    # в низкой записи (сильно ужатый масштаб) название — одной строкой,
    # иначе уровень школы налезал на вторую
    limit = 2 if h >= 32 else 1
    all_lines = _wrap(draw, row.get("name") or "", font, text_w)
    name_lines = all_lines[:limit]
    if len(all_lines) > limit:
        name_lines[-1] = _ellipsis(draw, name_lines[-1], font, text_w)
    top = y + 3
    for i, part in enumerate(name_lines):
        popup_canvas.text(draw, (text_x, top + i * (font + 1)), part,
                          size=font, fill=popup_canvas.TEXT, stroke=1)
    word = row.get("word") or ""
    if word:
        popup_canvas.text(draw, (x + w - 4, y + h - 10), word, size=8,
                          fill=row.get("color") or popup_canvas.DIM,
                          anchor="ra", stroke=1)


def spellbook_image(hero):
    """Книга заклинаний героя: разворот `Spelbk2` с записями на двух страницах."""
    book = _image("spellbook.png")
    if book is None:
        return None
    rows = spell_rows(hero)
    canvas = book.copy()
    draw = ImageDraw.Draw(canvas)
    if not rows:
        popup_canvas.text(draw, (BOOK_PAGES[0][0] + 4, BOOK_PAGES[0][1] + 4),
                          "заклинаний нет", size=13, fill=popup_canvas.DIM,
                          stroke=1)
        return canvas
    scale, cw, ch, cols, rows_per_page = _layout(len(rows))
    per_page = cols * rows_per_page
    for page in range(2):
        x0, y0, x1, y1 = BOOK_PAGES[page]
        chunk = rows[page * per_page:(page + 1) * per_page]
        if not chunk:
            continue
        grid_w = cols * cw + (cols - 1) * 4
        grid_h = rows_per_page * ch + (rows_per_page - 1) * 3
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
