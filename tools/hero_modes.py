#!/usr/bin/env python3
"""Второй и третий режимы попапа героя: весь рюкзак и книга заклинаний.

Попап героя по клику правой кнопкой переключается между тремя видами
(`gm1gui.PlayerView.hero_mode`):

  0. `hero_window.hero_window` — обычный экран героя (режим по умолчанию);
  1. `backpack_image` — весь рюкзак: 8×8 слотов на игровой подложке `Bkpack`;
  2. `spellbook_image` — книга заклинаний: разворот `Spelbk2`, заклинания
     героя медальоном сверху и названием с уровнем владения под ним,
     по две страницы.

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

Правка 2026-12-09: вместо двух столбцов «медальон слева, текст справа» книга
стала сеткой из 4–5 столбцов, где спрайт стоит над текстом (`_layout`
перебирает `COLUMNS`, `_draw_entry` рисует ячейку). Потом человек попросил
ужать вертикальные промежутки ещё раз: `GAP_Y` = 3 (4 px в готовой
картинке) против `GAP_X` = 6 (9 px), а ячейка не растягивается выше, чем
нужно для `ROWS_MIN` = 7 строк на страницу.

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
from h3parser.i18n import tr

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
#: Поля внутри страницы под записи — в координатах спрайта. По краю страницы
#: идёт золотой орнамент, и иконки не должны на него налезать (замечание
#: 2026-12-08: «слева заклинания выходят за границу страницы»).
PAGE_PAD = (20, 12)
#: Промежутки сетки записей — в координатах спрайта. По вертикали зазор
#: теперь вдвое меньше горизонтального (просьба 2026-12-09, вторая итерация:
#: «сделать вертикальный зазор ещё меньше, в идеале уместить 7 строк»).
GAP_X = 6
GAP_Y = 3
#: Сколько строк должно влезать в страницу. Ячейка не растягивается выше
#: этого: иначе при 30–40 заклинаниях сетка шла по 5 строк, а низ страниц
#: пустовал (просьба 2026-12-09: «в идеале уместить 7 строк на странице»).
ROWS_MIN = 7
#: Сколько столбцов в сетке записей. Просьба 2026-12-09: 4–5 столбцов вместо
#: двух, медальон сверху, текст под ним — человек выбрал 5; шестой столбец
#: остаётся запасным, если пять не влезают даже в мелком масштабе.
COLUMNS = (5, 6)
#: Масштабы записи от «как есть» до мелкого. Высота ячейки считается по
#: содержимому (медальон + до двух строк названия + уровень), а масштаб
#: подбирается так, чтобы нужное число строк влезло в страницу.
SCALES = (1.0, 0.95, 0.9, 0.85, 0.8, 0.75, 0.7, 0.65, 0.6)
#: Шрифт названия: ≈`NAME_CHAR_PX` пикселей на символ ширины колонки, но не
#: мельче `NAME_MIN` и не крупнее `NAME_MAX` — мельче уже не читается.
#: 7.7 — чтобы в колонке 77 px (пять столбцов) шёл шрифт 10, а не 11: при 11
#: на строке уровня остаётся на 2–3 px больше, и медальон в ячейке 78 px
#: сжимается сильнее (варианты 2026-12-09 показаны человеку, выбран этот).
NAME_CHAR_PX = 7.7
NAME_MIN = 9
NAME_MAX = 18
#: Иконка заклинания в `spells.png`: медальоны стоят вплотную, их орнамент
#: («крылья») заходит в соседнюю клетку. Поэтому клетка режется не по
#: `round(id * pitch)`, а по «швам» — столбцам с минимумом непрозрачных
#: пикселей между центрами (`_spell_seams`): так у иконки целые завитки
#: слева и справа, а не обрезанный наискось орнамент (замечание 2026-12-08:
#: «немного криво обрезаны спрайты заклинаний»).
ICON_CELLS = 70
ICON_SEAM_WINDOW = 8
#: Ширина клетки медальона к её высоте (≈66×52): по ней считается колонка
#: иконки, чтобы текст во всех записях начинался с одного места.
ICON_ASPECT = 1.38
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


def spell_sort_key(sid, name):
    """Порядок заклинаний в списках, неизвестные уровни идут последними."""
    level, school = spell_level(sid)
    return (level or 9, str(school), name or "")


def spell_name_sort_key(name):
    ids = name_ids().get(name)
    return spell_sort_key(ids[0] if ids else None, name)


def _spell_seams():
    """Границы клеток иконок в `spells.png`: 71 столбец-«шов» между ними.

    Клетки стоят вплотную с шагом `width/70`, но их орнамент перекрывается,
    поэтому шов — не `round(i * pitch)`, а самый «тонкий» столбец рядом с
    ним (минимум непрозрачных пикселей): там завитки соседей сходятся
    в точку. Кеш на процесс.
    """
    if "seams" in _TABLES:
        return _TABLES["seams"]
    sheet = _image("spells.png")
    if sheet is None:
        _TABLES["seams"] = None
        return None
    alpha = sheet.getchannel("A")
    width, height = alpha.size
    data = alpha.tobytes()          # по байту на пиксель: быстро и без PIL
    heights = [0] * width
    for y in range(height):
        row = data[y * width:(y + 1) * width]
        for x, value in enumerate(row):
            if value:
                heights[x] += 1
    pitch = sheet.width / float(ICON_CELLS)
    seams = []
    for i in range(ICON_CELLS + 1):
        centre = int(round(i * pitch))
        lo = max(0, centre - ICON_SEAM_WINDOW)
        hi = min(sheet.width - 1, centre + ICON_SEAM_WINDOW)
        seams.append(min(range(lo, hi + 1), key=lambda x: heights[x]))
    seams[0], seams[-1] = 0, sheet.width
    _TABLES["seams"] = seams
    return seams


def _spell_cell(sid):
    """Клетка иконки заклинания: медальон с целыми завитками по бокам.

    Режем по «швам» (`_spell_seams`), поэтому орнамент не обрезан ни слева,
    ни справа. По вертикали оставляем только занятые строки. Кеш на процесс.
    """
    sheet = _image("spells.png")
    seams = _spell_seams()
    if sheet is None or seams is None or sid is None:
        return None
    if sid < 0 or sid >= ICON_CELLS:
        return None
    key = "cell:%d" % sid
    if key in _TABLES:
        return _TABLES[key]
    x0, x1 = seams[sid], seams[sid + 1]
    box = sheet.getchannel("A").crop((x0, 0, x1, sheet.height)).getbbox()
    if box is None:
        _TABLES[key] = None
        return None
    cell = sheet.crop((x0, box[1], x1, box[3]))
    _TABLES[key] = cell
    return cell


def spell_icon(sid, size, height=None):
    """Иконка заклинания из полосы `Spells.png` (None — такой нет).

    `size` — ширина колонки под иконку, `height` — высота (по умолчанию
    равна ширине): медальон вписывается в этот прямоугольник с сохранением
    пропорций.
    """
    cell = _spell_cell(sid)
    if cell is None:
        return None
    box = (size, size if height is None else height)
    return popup_canvas.fit(cell, box)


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
    for sid, name in sorted(enumerate_spells(hero),
                            key=lambda pair: spell_sort_key(*pair)):
        level, school = spell_level(sid)
        rank = top if school == "all" else levels.get(school)
        rows.append({
            "id": sid,
            "name": name,
            "spell_level": level,
            "school": school,
            "school_level": rank,
            "word": tr(LEVEL_WORDS.get(rank, "")),
        })
    return rows


def enumerate_spells(hero):
    """[(id, имя)] заклинаний, доступных в книге героя.

    В новых выгрузках есть id выученных и доступных от экипировки заклинаний.
    Старые выгрузки содержат только имена выученных заклинаний.
    """
    if "spellbook_ids" in hero:
        return [(sid, gm1anim.spell_name(sid)) for sid in hero["spellbook_ids"]]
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
        # Заклинание Титана есть в атласе, но отсутствует в обычной книге.
        table.setdefault("Titan's Lightning Bolt", [57])
        _TABLES["names"] = table
    return _TABLES["names"]


def _scratch():
    """Пустой ImageDraw под замеры текста (кеш на процесс, 1×1 пикселя)."""
    if "scratch" not in _TABLES:
        _TABLES["scratch"] = ImageDraw.Draw(Image.new("L", (1, 1)))
    return _TABLES["scratch"]


def _entry_metrics(cw, scale=1.0, max_h=None):
    """Геометрия записи от ширины колонки: шрифты, медальон, высота ячейки.

    Высота считается по содержимому — медальон, до двух строк названия и
    строка уровня владения, — а не делится от высоты страницы: иначе под
    текстом остаётся пустое поле, и строки выглядят разреженными (замечание
    2026-12-09: «уменьшить маржин между строками в 3–4 раза, примерно до
    размера горизонтальной маржины»).

    `scale` — общий коэффициент для слишком длинных списков: он одинаково
    ужимает шрифты и медальон (см. `SCALES`).

    `max_h` — предел высоты ячейки (`_cell_cap`): в него записи и так надо
    влезть, но если содержимое выше, то по решению человека от 2026-12-09
    ужимается только медальон, а шрифты остаются крупными: текст читается
    важнее, чем лишние пиксели иконки.
    """
    draw = _scratch()
    pad = _px(1)
    font = max(NAME_MIN, min(NAME_MAX,
                             int(round(cw * scale / NAME_CHAR_PX))))
    word_font = max(8, int(round(font * 0.78)))
    line_h = font + _px(1)
    icon_w = max(12, int(round((cw - 2 * pad) * scale)))
    icon_h = max(12, int(round(icon_w / ICON_ASPECT)))
    cap = draw.textbbox((0, 0), "Ag", font=gm1anim._font(font))
    word = draw.textbbox((0, 0), "Эксп.", font=gm1anim._font(word_font))
    # чернила блока: две строки названия, под ними уровень; `pad` снизу —
    # чтобы последняя строка не липла к медальону следующей строки
    text_h = max(line_h + cap[3], 2 * line_h + word[3]) - cap[1]
    height = icon_h + 2 * pad + text_h
    if max_h is not None and height > max_h:
        icon_h = max(12, max_h - 2 * pad - text_h)
        icon_w = max(12, int(round(icon_h * ICON_ASPECT)))
        height = icon_h + 2 * pad + text_h
    return {"font": font, "word_font": word_font, "line_h": line_h,
            "icon_w": icon_w, "icon_h": icon_h, "text_h": text_h,
            "height": height}


def _entry_metrics_for(w, h):
    """Геометрия записи, которая влезает в ячейку `w`×`h`.

    Тот же масштаб, что выбрал `_layout` для длинного списка: высота записи
    растёт вместе с `scale`, поэтому берётся первый подходящий вариант.
    `h` — предел и для медальона (см. `max_h` в `_entry_metrics`): так
    ячейка, ужатая до `_cell_cap`, рисуется ровно тем же содержимым, каким
    её посчитал `_layout`.
    """
    metrics = _entry_metrics(w, 1.0, h)
    for scale in SCALES:
        metrics = _entry_metrics(w, scale, h)
        if metrics["height"] <= h:
            break
    return metrics


def _cell_cap():
    """Высота ячейки, при которой на страницу влезает `ROWS_MIN` строк.

    Верхний предел для ячейки: при 33 заклинаниях сетка шла по 5 строк, и
    низ страниц пустовал (просьба 2026-12-09: «в идеале уместить 7 строк
    на странице»). На готовой картинке это 78 px при семи строках и зазоре
    4 px — ровно 7·78 + 6·4 = 570 при высоте страницы 570.
    """
    areas = _text_areas()
    page_h = areas[0][3] - areas[0][1]
    gap_y = _px(GAP_Y)
    return max(1, (page_h - (ROWS_MIN - 1) * gap_y) // ROWS_MIN)


def _layout(count):
    """Подобрать масштаб записи и сетку: `(cw, ch, cols, rows)`.

    Просьба 2026-12-09: вместо двух столбцов «иконка слева, текст справа» —
    4–5 столбцов, где медальон стоит сверху, а под ним название и уровень
    владения (человек выбрал 5). Высота ячейки — по содержимому, а масштаб
    берётся самый крупный из `SCALES`, при котором нужное число строк ещё
    влезает в страницу. Сверху высота ячейки ограничена `_cell_cap()`:
    иначе при 30–40 заклинаниях на страницу шло 5 строк, и низ страниц
    пустовал (вторая просьба 2026-12-09). В предел `_cell_cap` ужимается
    только медальон — шрифт остаётся крупным, см. `max_h`.

    Сетка считается в пикселях готовой картинки (страницы уже обрезаны и
    увеличены в `BOOK_SCALE`), а промежутки — в координатах спрайта, как и
    раньше: так `data/hero_modes/hero_modes.json` и тесты остаются в
    прежних числах.
    """
    pages = _text_areas()
    page_w = pages[0][2] - pages[0][0]
    page_h = pages[0][3] - pages[0][1]
    gap_x, gap_y = _px(GAP_X), _px(GAP_Y)
    cap = _cell_cap()                  # выше этого ячейка не растёт
    half = (count + 1) // 2            # столько записей достанется странице
    fallback = None
    for cols in COLUMNS:
        cw = (page_w - gap_x * (cols - 1)) // cols
        need = max(1, (half + cols - 1) // cols)
        for scale in SCALES:
            ch = min(cap, _entry_metrics(cw, scale)["height"])
            fit = max(1, (page_h + gap_y) // (ch + gap_y))
            if fallback is None or cols * fit > fallback[2] * fallback[3]:
                fallback = (cw, ch, cols, fit)
            if fit >= need:
                return cw, ch, cols, fit
    return fallback                  # не влезает ни в каком варианте


def _draw_entry(canvas, draw, row, xy, size):
    """Одна запись книги: медальон сверху, под ним название и уровень.

    Просьба 2026-12-09: спрайт и текст под спрайтом (раньше было «спрайт
    слева, текст справа» двумя столбцами). Запись занимает всю ширину
    колонки, поэтому название переносится по словам (до двух строк) и
    центрируется по иконке, а под ним мельче идёт уровень владения школой
    («Баз./Продв./Эксп.»).

    Медальон прижат к верху ячейки (то же замечание: «выровнять заклинания
    целиком по верху»): иконки в строке стоят на одной линии, а текст идёт
    под ними. Высота текста считается по чернилам (`textbbox`), а не по
    рамке шрифта — иначе под уровнем оставалось бы разное поле.
    """
    x, y = xy
    w, h = size
    pad = _px(1)
    metrics = _entry_metrics_for(w, h)
    icon_w, icon_h = metrics["icon_w"], metrics["icon_h"]
    text_w = w - 2 * pad
    name = tr(row.get("name")) or ""
    word = row.get("word") or ""
    base = metrics["font"]

    def span_of(lines, font, word_font, line_h):
        """Верх и низ блока по чернилам — относительно точки отрисовки.

        Считаются ровно те y, по которым потом рисуются строки: `i * line_h`
        для названия и `len(lines) * line_h` для уровня.
        """
        boxes = [draw.textbbox((0, 0), part, font=gm1anim._font(font))
                 for part in lines]
        top = boxes[0][1]
        bottom = (len(lines) - 1) * line_h + max(b[3] for b in boxes)
        if word:
            bottom = max(bottom, len(lines) * line_h + draw.textbbox(
                (0, 0), word, font=gm1anim._font(word_font))[3])
        return top, bottom

    # название — до двух строк; шрифт от базового к мелкому, пока блок
    # влезает под иконкой (в ужатой сетке может остаться одна строка)
    font = base
    lines, need = [""], []
    for size_opt in range(base, 8, -1):
        need = _wrap(draw, name, size_opt, text_w)
        lines = need[:2] or [""]
        word_font = max(8, int(round(size_opt * 0.78)))
        line_h = size_opt + _px(1)
        top, bottom = span_of(lines, size_opt, word_font, line_h)
        font = size_opt
        if len(need) <= 2 and bottom - top <= h - icon_h - pad:
            break
    if len(need) > len(lines):             # в две строки не влезло — многоточие
        lines[-1] = _ellipsis(draw, lines[-1], font, text_w)
    top, _bottom = span_of(lines, font, word_font, line_h)
    icon = spell_icon(row.get("id"), icon_w, icon_h)
    if icon is not None:
        canvas.paste(icon, (x + (w - icon.width) // 2, y), icon)
    text_y = y + icon_h + pad - top
    for i, part in enumerate(lines):
        popup_canvas.text(draw,
                          (x + (w - draw.textlength(
                              part, font=gm1anim._font(font))) / 2.0,
                           text_y + i * line_h),
                          part, size=font, fill=INK, stroke=0)
    if word:
        popup_canvas.text(draw,
                          (x + (w - draw.textlength(
                              word, font=gm1anim._font(word_font))) / 2.0,
                           text_y + len(lines) * line_h),
                          word, size=word_font, fill=INK, stroke=0)

def _page_slices(count, per_page, cols):
    """Границы записей по страницам: две страницы заполняются поровну.

    Иначе при 33 заклинаниях и ёмкости 28 первая страница забита доверху,
    а на второй две записи; если же всё влезает на одну страницу, вторая
    оставалась пустой при забитой первой. Делим по строкам сетки, чтобы
    колонки не рвались посередине; короткий список (меньше половины
    страницы) остаётся на одной странице.
    """
    if count <= per_page // 2:
        return [(0, count)]
    half = (count + 1) // 2
    first = min(per_page, ((half + cols - 1) // cols) * cols)
    return [(0, first), (first, count)]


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
                          tr("заклинаний нет"), size=_px(13), fill=INK, stroke=0)
        return canvas
    for row, (x, y, w, h) in spellbook_entries(rows):
        _draw_entry(canvas, draw, row, (x, y), (w, h))
    return canvas


def spellbook_entries(rows):
    """Координаты записей для отрисовки и подсказок в окне."""
    if not rows:
        return
    cw, ch, cols, rows_per_page = _layout(len(rows))
    pages_slices = _page_slices(len(rows), cols * rows_per_page, cols)
    gap_x, gap_y = _px(GAP_X), _px(GAP_Y)
    for page, (start, stop) in enumerate(pages_slices):
        x0, y0, x1, y1 = _text_areas()[page]
        chunk = rows[start:stop]
        if not chunk:
            continue
        grid_w = cols * cw + (cols - 1) * gap_x
        left = x0 + max(0, (x1 - x0 - grid_w) // 2)
        # записи прижаты к верху страницы (замечание 2026-12-09: сетка
        # стояла по центру, и над первой строкой была пустая полоса)
        top = y0
        for i, row in enumerate(chunk):
            cx = left + (i % cols) * (cw + gap_x)
            cy = top + (i // cols) * (ch + gap_y)
            yield row, (cx, cy, cw, ch)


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
    name = (hero.get("name") or "").strip() or tr("без имени")
    items = hero.get("backpack") or []
    total = BACKPACK_CELLS * BACKPACK_CELLS
    popup_canvas.text(draw, (x + 72, y + 6), tr(name), size=17, weight="semibold",
                      stroke=1)
    popup_canvas.text(draw, (x + 72, y + 32),
                      tr("рюкзак: %d из %d · надето: %d")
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
