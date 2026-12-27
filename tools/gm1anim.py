#!/usr/bin/env python3
"""gm1anim — таймлапс партии HoMM3/HotA по набору сейвов `.GM1`/`.GM2`.

Инструмент работает **поверх** готового парсера (`tools/gm1map.py`) и ничего
не переразбирает сам: берёт террейн, города, шахты/жилища, артефакты и
монстров на карте, героев, ресурсы игроков, дату и журнал прошлого хода.

Что на кадре:

  * подложка  — террейн из `Tile.terrain_type` плюс непроходимые клетки
    полупрозрачным чёрным (`Tile+7`, бит 0); для двухуровневой карты два
    ряда (уровень 0 и уровень 1) либо один выбранный уровень;
  * города    — спрайт из сейва (`AVCforf0` и т.п.: форт/цитадель/замок) +
    флаг владельца нарисован на самом спрайте и залит его цветом; без
    спрайта (Bulwark, цитадель Dungeon) — квадрат 3×3 с числом зданий;
  * шахты     — спрайт под террейн клетки (`mine_sprites`) с флагом
    владельца; без спрайта — кружок с иконкой ресурса;
  * жилища    — спрайт по дефу из сейва (`avgpike0.def` и т. п.,
    `dwelling_sprites`) с флагом владельца; без спрайта — ромб с уровнем;
  * важные объекты — сокровищницы (нага-банк, сокровищница гномов и др.),
    утопия драконов и „качалки“ (башня Марлетто, колизей магов, библиотека
    Просвещения, сад Откровения и др.) — спрайтами по дефу из сейва;
  * мелкий масштаб (меньше 10 px на клетку **на экране**, `VW_ICON_MAX_S`;
    при показе кадр ещё и уменьшается — см. `Anim.view_factor`) — вместо
    спрайтов значки: шахты — иконки „просмотра мира“ (`VwSymbol`) в цвете
    владельца, город — флаг владельца, герой — щит владельца (кадры
    `VwSymbol` из `vwmarks`), жилище — ромб с уровнем, важный объект —
    тёмный ромб с золотым рантом. Спрайт жилища или сокровищницы занимает
    5–6 клеток, и на таком масштабе они закрывали карту целиком;
  * артефакты — иконки из инвентаря (только те, что ещё лежат на карте,
    тип 5), на мелком масштабе — голубая пятиконечная звезда (`VwSymbol`);
  * монстры   — спрайты существ (тип 54) и число существ под спрайтом
    мелким белым текстом с чёрной обводкой; на мелком масштабе — точки
    диаметром в одну клетку, без числа;
  * исчезнувшее — собранный вчера артефакт и убитый вчера монстр ещё один
    день видны полупрозрачными (30 %, `GHOST_ALPHA`): видно, что забрали;
  * герои     — спрайт всадника по классу героя, флаг владельца на пустом
    древке над головой и полоска цвета владельца (у классов без спрайта —
    кружок с уровнем, на мелком масштабе — щит владельца);
  * плашка    — месяц/неделя/день и номер хода;
  * сбоку     — ресурсы каждого цвета иконками и числами (дерево, ртуть,
    руда, сера, кристаллы, самоцветы, золото) и графики по дням:
    золото, число городов, сила армии цвета (AI value героев с множителями +
    гарнизоны городов и шахт, как в отчёте) и мощь героев;
  * стрелки   — движения героев за прошлый ход (`hota_state.replay_events`),
    плюс вспышка захвата города;
  * внутри дня — герой едет по прямой от точки к точке, стрелки дорисовываются
    за ним, а объекты перекрашиваются на приходе героя (`gm1timeline`);
  * флаг владельца — часть спрайта объекта: полотно (13–15×5 при клетке 32)
    уже нарисовано на городах, жилищах и шахтах, и игра заливает его цветом
    игрока — здесь то же самое по маскам `data/flag_masks.json`. У героев
    наоборот: над головой пустое древко, и на него кладётся спрайт флага
    (`data/flags.png`, зеркально — полотно висит слева от древка). У ничейных
    объектов (owner `0xFF`) полотно серое, как значок нейтрального города.

Слои `obstacles`, `artifacts`, `monsters` и `objects` (сокровищницы
с охраной, утопия драконов, «качалки») включаются/выключаются флагом
`--show` (в окне — клавишами o/a/m/v); по умолчанию включены все.
Что нарисовано и где, отдаёт `Anim.places()` — по этому же списку окно
строит горячие зоны, поэтому подсветка не может разъехаться с картинкой
(силуэт спрайта — `Anim.sprite_mask`).
Препятствия — непроходимые клетки из самого сейва (флаг доступа в записи
Tile): они рисуются полупрозрачным чёрным (#44000000, альфа 0x44) поверх
террейна, так что виден и цвет террейна, и то, что сюда войти нельзя.

Использование:

    python3 tools/gm1anim.py SAVES_DIR --frames DIR --fps 6 \\
            [--scale 4] [--level 0|1|both] \\
            [--show obstacles,artifacts,monsters,objects] \\
            [--from 111 --to 342]

Сборка видео (`--out clip.mp4`) временно выключена — как и проигрывание по
времени в окне-плеере: сейчас смотрим день за днём (`h`/`l`). Кадры PNG
собираются как раньше, на них стоят тесты. Вернуть — `VIDEO_ENABLED = True`.

Дни можно снимать **плавно**: позиции героев между днями интерполируются
линейно, шаги идут по очереди хода, а значки объектов меняются в тот момент,
когда кружок героя доехал до их клетки (вся эта логика — в `gm1timeline`).
`--frames-per-day N` снимает N кадров внутри каждого дня; без флага кадров
по одному на день.

Зависимости: только `Pillow` (и `ffmpeg`, когда сборку видео вернут);
имена и сила берутся из `data/*.json`
и модели `h3parser/power.py` (чистый Python, без h3sed).

Детерминированность: один и тот же вход даёт побайтово тот же набор кадров
(нет случайности, нет времени в тексте, фиксированный порядок рисования).
"""
import argparse
import glob
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from h3parser.i18n import add_language, select_language, tr  # noqa: E402
import gm1map                                                   # noqa: E402
import gm1props                                                 # noqa: E402
import gm1timeline                                              # noqa: E402

from PIL import Image, ImageDraw, ImageFont                     # noqa: E402

# --- палитры ---------------------------------------------------------------
# Расширения сейвов: .GM1 — одиночная партия, .GM2 — многопользовательская
# (hotseat). Раскладка одна и та же, см. docs/SAVE_FORMAT.md §20.
SAVE_SUFFIXES = (".gm1", ".gm2")

PLAYER_COLORS = {
    0: (198, 40, 40),        # Red
    1: (60, 96, 200),        # Blue
    2: (216, 176, 120),      # Tan
    3: (60, 156, 72),        # Green
    4: (232, 144, 40),       # Orange
    5: (152, 72, 184),       # Purple
    6: (64, 184, 184),       # Teal
    7: (232, 120, 190),      # Pink
}
NEUTRAL_COLOR = (170, 170, 170)
PLAYER_NAMES = {0: "Красный", 1: "Синий", 2: "Жёлтый", 3: "Зелёный",
                4: "Оранжевый", 5: "Фиолетовый", 6: "Бирюзовый", 7: "Розовый"}
# Непроходимая клетка: полупрозрачный чёрный поверх террейна (#44000000 —
# альфа 44, цвет 000000): цвет террейна виден, но видно и то, что сюда войти
# нельзя. Раньше стояло AA — на тёмных террейнах подложка выглядела почти
# чёрной и спорила с объектами карты.
BLOCKED_OVERLAY = (0, 0, 0, 0x44)
BG = (24, 24, 28)
PANEL_BG = (32, 32, 38)
DARK_MARKER = (26, 26, 30)      # подложка значков на карте: иконка/цифра читается
MARKER_MIN_R = 5                # меньше этого радиуса цифра/иконка не читается
TEXT = (235, 235, 240)
DIM_TEXT = (150, 150, 160)
ARROW = (255, 255, 255)
CAPTURE = (255, 80, 80)
# маркеры слоёв: артефакт — золотая звезда, монстр — тёмно-красный треугольник
ARTIFACT_FILL = (255, 205, 70)
ARTIFACT_EDGE = (90, 60, 0)
MONSTER_FILL = (160, 60, 50)
MONSTER_EDGE = (20, 8, 8)
# Полупрозрачные «призраки» того, что исчезло в этот день: собранный
# артефакт и побеждённый монстр остаются на карте на один день (30 %).
GHOST_ALPHA = 76
# Флаг владельца объекта — часть самого спрайта: у городов, жилищ и шахт
# полотно флага уже нарисовано, и его внутренность закрашивается цветом
# игрока по маске из `data/flag_masks.json` (маски считает
# `tools/gen_flag_masks.py`). У героев наоборот — над головой только пустое
# древко, и туда кладётся спрайт флага (`data/flags.png`), как в игре.


def small_scale(s):
    """Мелкий масштаб: вместо спрайтов рисуются значки (см. `VW_ICON_MAX_S`)."""
    return s < VW_ICON_MAX_S


def marker_radius(kind, s, small=None):
    """Радиус значка на карте (в пикселях кадра) — общая для рисования и хита.

    Окно-плеер считает по ней горячие зоны, а `_draw_map` — сами значки:
    если радиусы раз’едутся, подсветка встанет мимо объекта.
    На мелком масштабе монстры — точки размером с клетку (радиус — половина
    клетки, т.е. диаметр ровно один тайл), герои — маленький кружок, а не
    кружок с запасом под цифру уровня.

    `small` — признак мелкого масштаба. По умолчанию — `small_scale(s)`,
    но `places` передаёт свой (`Anim.small`, он учитывает ещё и
    `view_factor`): раньше значки выбирались по экранному масштабу, а радиус
    считался по масштабу кадра, и на границе 10 px/клетку кружки монстров
    выходили диаметром в две клетки.
    """
    if small is None:
        small = small_scale(s)
    if kind == "hero":
        return max(3, int(s * (0.9 if small else 1.6)))
    if kind == "monster":
        # на мелком масштабе точка = ровно одна клетка в диаметре (было 1.2
        # клетки: отряды при 6–9 px на клетку сливались в сплошные пятна)
        return max(2, int(round(s * (0.5 if small else 0.95))))
    if kind == "artifact":
        return max(2, int(round(s * 0.95)))
    if kind in ("mine", "dwelling", "object"):
        return max(2, int(round(s * 1.15)))
    return max(2, int(round(s * 0.95)))

# Классы переходов из шаблона объекта в сейве. Имя DEF зависит от
# цвета монолита и оформления карты, тип остаётся тем же.
PORTAL_NAMES = {
    43: "Вход в односторонний монолит",
    44: "Выход из одностороннего монолита",
    45: "Двусторонний монолит",
    103: "Врата подземного мира",
}
SUBTERRANEAN_GATE = 103

TERRAIN_COLORS = dict(gm1map.TERRAIN_COLORS)

# --- ресурсы и существа из data/ -------------------------------------------
DATA_DIR = os.path.join(os.path.dirname(HERE), "data")
CREATURES_PATH = os.path.join(DATA_DIR, "creatures.json")
RES_ICON_DIR = os.path.join(DATA_DIR, "res_icons")

# --- спрайты объектов (собраны tools/gen_sprites.py) ------------------------
# Иконки артефактов лежат по файлу на артефакт (имя = id), существа и герои —
# таблицами в одну строку: клетка нужного вида берётся по id.
ART_ICON_DIR = os.path.join(DATA_DIR, "art_icons")
UNITS_MAP_PATH = os.path.join(DATA_DIR, "units_map.png")
UNITS_MAP_JSON = os.path.join(DATA_DIR, "units_map.json")
# герои и города на карте: тоже таблицы в одну строку, но клетка — класс
# героя (hero_class) и имя дефа города из сейва (AVCforf0 и т.п.)
HERO_MAP_PATH = os.path.join(DATA_DIR, "hero_map.png")
HERO_MAP_JSON = os.path.join(DATA_DIR, "hero_map.json")
TOWN_SPRITES_PATH = os.path.join(DATA_DIR, "town_sprites.png")
TOWN_SPRITES_JSON = os.path.join(DATA_DIR, "town_sprites.json")
# шахты: клетка = (ресурс, террейн клетки), террейн берётся из сейва; флаги
# игроков — полоса 13×20 по цветам (заменяют прежние полоски под объектами)
MINE_SPRITES_PATH = os.path.join(DATA_DIR, "mine_sprites.png")
MINE_SPRITES_JSON = os.path.join(DATA_DIR, "mine_sprites.json")
# жилища и «важные объекты» (сокровищницы, утопия, качалки): клетка — имя
# дефа из сейва, как у городов
DWELLING_SPRITES_PATH = os.path.join(DATA_DIR, "dwelling_sprites.png")
BUILDING_ICONS_PATH = os.path.join(DATA_DIR, "building_icons.png")
BUILDING_ICONS_JSON = os.path.join(DATA_DIR, "building_icons.json")
DWELLING_SPRITES_JSON = os.path.join(DATA_DIR, "dwelling_sprites.json")
OBJECT_SPRITES_PATH = os.path.join(DATA_DIR, "object_sprites.png")
OBJECT_SPRITES_JSON = os.path.join(DATA_DIR, "object_sprites.json")
# иконки «просмотра мира» (VwSymbol): мелкий масштаб карты — иконки шахт
# (`vwsymbol.png`), значки города/героя/артефакта (`vwmarks.png`)
VWSYMBOL_PATH = os.path.join(DATA_DIR, "vwsymbol.png")
VWSYMBOL_JSON = os.path.join(DATA_DIR, "vwsymbol.json")
VWMARKS_PATH = os.path.join(DATA_DIR, "vwmarks.png")
VWMARKS_JSON = os.path.join(DATA_DIR, "vwmarks.json")
# с какого масштаба (px на клетку) рисуем иконки вместо спрайтов.
# Порог поднят с 6: на 108–144 клетках окно на весь экран даёт 6–9 px на
# клетку, и при пороге 6 подмена не включалась ни разу — спрайты жилищ,
# сокровищниц и монстров наезжали друг на друга и карту было не читать.
VW_ICON_MAX_S = 10
FLAG_SPRITES_PATH = os.path.join(DATA_DIR, "flags.png")
FLAG_SPRITES_JSON = os.path.join(DATA_DIR, "flags.json")
# маски полотна флага на спрайтах городов/жилищ/шахт (собраны
# `tools/gen_flag_masks.py`)
FLAG_MASKS_PATH = os.path.join(DATA_DIR, "flag_masks.json")
# клетка флагов в `flags.png`: полотно вместе с древком, древко — две левые
# колонки. Для героя клетка зеркалится: в игре полотно висит слева от древка.
FLAG_CELL = (13, 20)
FLAG_POLE_W = 2
UNITS_PORTRAITS_PATH = os.path.join(DATA_DIR, "units_portraits.png")
HERO_PORTRAITS_PATH = os.path.join(DATA_DIR, "hero_portraits.png")
HERO_UI_DIR = os.path.join(DATA_DIR, "hero_ui")
# свиток заклинания: клетка = заклинание, которое в нём лежит. В игре на свитке
# нарисовано его заклинание, а иконки «свиток с заклинанием N» в выгрузке вики
# нет — вместо неё берём спрайт заклинания из того же спрайтпака (Spellbon.png)
SPELL_SCROLL_PATH = os.path.join(DATA_DIR, "spell_scroll.png")
SPELL_SCROLL_JSON = os.path.join(DATA_DIR, "spell_scroll.json")
SCROLL_ARTIFACT = 1             # id артефакта «Spell Scroll» в сейве
MAP_TILE = 32                   # пикселей в клетке карты в самой игре
ART_ICON_CELL = 40             # иконка артефакта 40×40 = спрайт в клетке 32
UNITS_MAP_CELL = (32, 32)        # запасная клетка таблицы «существо на карте»
PORTRAIT_SIZE = (58, 64)         # портрет существа/героя, как в игре

# Сборка видео временно выключена: плеер сейчас — просмотр «по дням», и
# mp4 из таймлапса не нужен. Кадры PNG (`--frames`) собираются как раньше —
# на них стоят тесты и отладочные прогоны. Вернуть — VIDEO_ENABLED = True.
VIDEO_ENABLED = False

# тип шахты в сейве (u8) -> ресурс; проверено составом: 12 дерева/12 руды,
# по 4 ртути-серы-кристалла-самоцветов и 8 золотых на стартовом дне
MINE_RESOURCES = {0: "wood", 1: "mercury", 2: "ore", 3: "sulfur",
                  4: "crystal", 5: "gem", 6: "gold"}

_CREATURES = None
_ICONS = {}
_TABLES = {}
_AI = None

# --- имена и слоты из data/ (генерируются tools/gen_tables.py) --------------
CREATURE_AI_PATH = os.path.join(DATA_DIR, "creature_ai.json")

# Слоты тела героя: порядок из 19 записей по 8 байт с artifacts_body.
# Сверено с h3sed (`hero_byte_positions`): 0 шлем … 12 side4, 13–16 — машины,
# 17 — книга заклинаний, 18 — side5. Машины и книгу артефактами не считаем.
ARTIFACT_SLOTS = {0: "шлем", 1: "плащ", 2: "амулет", 3: "оружие", 4: "щит",
                  5: "доспех", 6: "правое кольцо", 7: "левое кольцо",
                  8: "сапоги", 9: "слот 1", 10: "слот 2", 11: "слот 3",
                  12: "слот 4", 18: "слот 5"}
# 13–17 (машины и книга заклинаний) сюда не входят — они не артефакты, и в
# окне героя у них свои места (см. hero_window.SLOT_POS).
# Порядок сверен по сейвам: 13 — баллиста, 14 — повозка, 15 — палатка,
# 16 — катапульта, 17 — книга.
MACHINE_SLOTS = {13: "баллиста", 14: "повозка боеприпасов",
                 15: "палатка первой помощи", 16: "катапульта",
                 17: "книга заклинаний"}
SKILL_LEVELS = ("Basic", "Advanced", "Expert")

# Тип объекта из шаблона (+26): 5 — артефакт, 54 — монстр, 72–75 и 162–164 —
# случайные монстры 1–4 и 5–7 уровня. В корпусе встречается только 54, но
# остальные разобраны по той же записи (h3save-parser, SOD_OBJECT_TYPES).
ARTIFACT_OBJECT = 5
GRAIL_ARTIFACT = 2
MONSTER_LEVELS = {54: None, 71: None, 72: 1, 73: 2, 74: 3, 75: 4,
                  162: 5, 163: 6, 164: 7}
# Объект города в таблице прототипов (тип 98). В списке объектов у него лежит
# тот .def, который нарисовала игра: он уже учитывает, построен ли форт,
# цитадель или замок. Сам объект стоит со сдвигом +2 по x от записи города:
# спрайт шириной 5–6 клеток привязан низом-центром к клетке.
TOWN_OBJECT = 98
TOWN_DEF_DX = 2
# Объекты-жилища в таблице прототипов: 17 — обычное жилище, 20 — фабрика
# големов (`AVGgolm0.def`), 21–22 — случайное жилище. Спрайт жилища в игре
# тоже выбирается дефом объекта. Без 20 у фабрики големов не находился деф
# в списке объектов, и на карте оставался ромб с уровнем.
DWELLING_OBJECTS = (17, 20, 21, 22)
# Слои кадра: препятствия (подложка), артефакты, отряды и важные объекты
# (сокровищницы с охраной, утопия драконов, качалки). По умолчанию включены
# все; `--show` в CLI и клавиши в окне выключают их по одному.
SHOW_LAYERS = ("obstacles", "artifacts", "monsters", "objects")
LAYERS_DEFAULT = ("obstacles", "artifacts", "monsters", "objects")


def parse_layers(text):
    """Строка `obstacles,artifacts,monsters,objects` (или `none`) -> слои."""
    layers = {s.strip() for s in (text or "").split(",")
              if s.strip() and s.strip() != "none"}
    unknown = layers - set(SHOW_LAYERS)
    if unknown:
        raise ValueError(tr("неизвестный слой: %s (есть %s, none)")
                         % (", ".join(sorted(unknown)), ", ".join(SHOW_LAYERS)))
    return layers


# Идентификаторы построек (0..43) — стандартные H3/VCMI BuildingID; русские
# подписи общие, а не по фракциям: у фракции своё имя только у special1–4
# (17, 21–23) и жилищ, поэтому они названы по уровню, а не выдуманным именем.
BUILDING_NAMES = {
    0: "гильдия магов 1", 1: "гильдия магов 2", 2: "гильдия магов 3",
    3: "гильдия магов 4", 4: "гильдия магов 5", 5: "таверна",
    6: "верфь", 7: "форт", 8: "цитадель", 9: "замок",
    10: "деревня", 11: "ратуша", 12: "городская ратуша",
    13: "капитолий", 14: "рынок", 15: "хранилище ресурсов",
    16: "кузница",
    17: "особое здание 1", 18: "орда 1", 19: "орда 1 (улучш.)",
    20: "корабль", 21: "особое здание 2", 22: "особое здание 3",
    23: "особое здание 4", 24: "орда 2", 25: "орда 2 (улучш.)",
    26: "грааль", 27: "доп. ратуша", 28: "доп. городская ратуша",
    29: "доп. капитолий",
}
for _level in range(1, 8):
    BUILDING_NAMES[29 + _level] = "жилище %d ур." % _level
    BUILDING_NAMES[36 + _level] = "жилище %d ур. (улучш.)" % _level


def creature_table():
    """id существа из сейва -> {name, level, town}; пусто, если файла нет."""
    global _CREATURES
    if _CREATURES is None:
        try:
            with open(CREATURES_PATH, encoding="utf-8") as fh:
                _CREATURES = {int(k): v for k, v in json.load(fh).items()}
        except (OSError, ValueError):
            _CREATURES = {}
    return _CREATURES


def resource_icon(name, size):
    """Иконка ресурса, отмасштабированная под размер (кеш по паре имя+размер)."""
    key = (name, size)
    if key in _ICONS:
        return _ICONS[key]
    icon = None
    if name:
        try:
            icon = Image.open(os.path.join(RES_ICON_DIR, "%s.png" % name))
            icon = icon.convert("RGBA").resize((size, size), Image.LANCZOS)
        except OSError:
            icon = None
    _ICONS[key] = icon
    return icon


def short_value(value, brief=False):
    """Короткая запись числа для узкой колонки панели: 1234 → 1.2k.

    Нужна только когда точные числа не влезают в панель: у золота к концу
    партии шесть знаков, а на панели семь колонок на восемь цветов.
    `brief` — совсем коротко (124k, 1.2M) — когда не влезает и это.
    """
    value = int(value)
    if abs(value) < 10000:
        return "%d" % value
    if abs(value) < 1000000:
        if brief:
            return "%.0fk" % (value / 1000.0)
        return ("%.1fk" % (value / 1000.0)).replace(".0k", "k")
    if brief:
        return "%.1fM" % (value / 1000000.0)
    return ("%.1fM" % (value / 1000000.0)).replace(".0M", "M")


def _res_texts(values, mode=None):
    """Тексты ресурсов одной строки панели: точные, короткие или совсем короткие.

    `mode`: None — как есть, "short" — 12.3k, "brief" — 12k.
    """
    if mode == "short":
        return [short_value(v) for v in values]
    if mode == "brief":
        return [short_value(v, brief=True) for v in values]
    return ["%d" % int(v) for v in values]


# Таблицы спрайтов открываются один раз на процесс: 167 портретов в одной
# строке — это один PNG, а не 167 файлов.
_ATLASES = {}
_SPRITES = {}
_CELLS = {}                      # ключ -> (ширина, высота) клетки таблицы


def _atlas(path):
    """Открыть таблицу спрайтов (кеш на процесс); None, если файла нет."""
    if path not in _ATLASES:
        try:
            _ATLASES[path] = Image.open(path).convert("RGBA")
        except OSError:
            _ATLASES[path] = None
    return _ATLASES[path]


def _scaled(img, size, crisp=False):
    """Вписать картинку в квадрат size с сохранением пропорций.

    `crisp` — пиксельная графика карты: её нельзя сглаживать ни на увеличении,
    ни на уменьшении. Окно-плеер тянет готовый кадр при зуме без сглаживания
    (`SmoothPixmapTransform` выключен), и LANCZOS-«мыло» в кадре после этого
    выглядело как спрайты в разы мельче оригинала. Иконки в окне героя и
    портреты не зумятся и там LANCZOS остаётся — он там как раз полезен.
    """
    if img is None:
        return None
    if img.width == size and img.height == size:
        return img
    k = min(size / float(img.width), size / float(img.height))
    resample = (Image.NEAREST if (crisp or k > 1.0) else Image.LANCZOS)
    return img.resize((max(1, int(round(img.width * k))),
                       max(1, int(round(img.height * k)))), resample)


# --- флаги владельцев ------------------------------------------------------
# У городов, жилищ и шахт флаг нарисован на самом спрайте: древко и полотно,
# внутренность которого в игре заливается цветом игрока. Маски этой
# внутренности лежат в `data/flag_masks.json` (по-клеточно, в пикселях клетки
# таблицы) — их считает `tools/gen_flag_masks.py`.
FLAG_TABLES = {TOWN_SPRITES_PATH: "town_sprites",
               DWELLING_SPRITES_PATH: "dwelling_sprites",
               MINE_SPRITES_PATH: "mine_sprites"}
# ключ серого (ничейного) флага в таблице цветов
NEUTRAL_FLAG = -1
_FLAG_COLORS = None


def _flag_colors():
    """Плоские цвета полотна флага: 0…7 — игроки, `NEUTRAL_FLAG` — ничейный.

    Цвета игроков — из спрайтов `AdventureFlags` (`data/flags.png`): полотно
    там закрашено с градиентом, берётся медиана по яркости — один цвет без
    переходов, как в игре на карте. Серый — из значка нейтрального города
    в `data/vwmarks.png` (тот же серый, что у иконок мелкого масштаба).
    """
    global _FLAG_COLORS
    if _FLAG_COLORS is not None:
        return _FLAG_COLORS
    out = {}
    sheet = _atlas(FLAG_SPRITES_PATH)
    cw, ch = FLAG_CELL
    if sheet is not None:
        for i in range(sheet.width // cw):
            cell = sheet.crop((i * cw, 0, (i + 1) * cw, ch))
            px = cell.load()
            # полотно — широкие строки правее древка (само древко — две
            # левые колонки, ниже полотна оно тоньше)
            pts = []
            for y in range(ch):
                row = [px[x, y][:3] for x in range(FLAG_POLE_W, cw)
                       if px[x, y][3] >= 200]
                if len(row) >= 4:
                    pts.extend(row)
            if pts:
                pts.sort(key=lambda c: c[0] + c[1] + c[2])
                out[i] = pts[len(pts) // 2]
    out[NEUTRAL_FLAG] = _neutral_flag_color()
    if not out.get(0):
        # таблицы флагов нет — остаются прежние цвета игроков
        for who, rgb in PLAYER_COLORS.items():
            out[who] = rgb
    _FLAG_COLORS = out
    return _FLAG_COLORS


def _neutral_flag_color():
    """Серый ничейного флага — из значка нейтрального города (`vwmarks`)."""
    meta = vw_marks()
    sheet = _atlas(VWMARKS_PATH)
    kinds = list(meta.get("kinds") or ())
    per_color = int(meta.get("per_color") or 0)
    if sheet is None or not per_color or "flag" not in kinds:
        return NEUTRAL_COLOR
    index = ((max(0, int(meta.get("players") or 1) - 1)) * per_color
             + kinds.index("flag"))
    cw = int(meta.get("cell_width") or 20)
    ch = int(meta.get("cell_height") or 16)
    cell = sheet.crop((index * cw, 0, (index + 1) * cw, ch))
    px = cell.load()
    pts = sorted((px[x, y][:3] for y in range(ch) for x in range(cw)
                  if px[x, y][3] >= 200), key=lambda c: c[0] + c[1] + c[2])
    return pts[len(pts) // 2] if pts else NEUTRAL_COLOR


def flag_color(owner):
    """Цвет полотна флага: цвет игрока 0…7, у ничейного объекта — серый."""
    colors = _flag_colors()
    if owner is None:
        return colors.get(NEUTRAL_FLAG)
    try:
        who = int(owner)
    except (TypeError, ValueError):
        return colors.get(NEUTRAL_FLAG)
    return colors.get(who, colors.get(NEUTRAL_FLAG))


def player_flag(owner):
    """Номер цвета игрока 0…7 из записи объекта; None — цвета нет.

    Нужно там, где рисуется отдельный спрайт флага (герой): у ничейного
    героя флага нет, а серым ничейным полотном помечаются только объекты.
    """
    if owner is None:
        return None
    try:
        who = int(owner)
    except (TypeError, ValueError):
        return None
    return who if who in _flag_colors() and who != NEUTRAL_FLAG else None


def flag_masks(table):
    """Маски полотна: номер клетки таблицы → [(x, y, w, h, строки)].

    В JSON маски лежат по именам клеток (`avccast0`, `wood/snow`) — так файл
    читается глазами; в спрайтах же адресация по номеру клетки, поэтому
    здесь имена переводятся в номера (таблицы уже загружены выше).
    """
    cache_key = "flag_masks:" + table
    if cache_key in _CELLS:
        return _CELLS[cache_key]
    raw = _json_meta(FLAG_MASKS_PATH).get(table)
    out = {}
    if isinstance(raw, dict):
        if table == "mine_sprites":
            names = {"%s/%s" % (res, terr): index
                     for res, by in mine_sprites().items()
                     for terr, index in by.items()}
        elif table == "town_sprites":
            names = town_sprites()
        else:
            names = dwelling_sprites()
        for name, boxes in raw.items():
            index = names.get(name)
            if index is not None:
                out[int(index)] = boxes
    _CELLS[cache_key] = out
    return out


def flag_tint(sprite, path, index, owner):
    """Залить полотно флага на клетке спрайта цветом владельца.

    `path` — таблица (`town_sprites.png` и т. п.), `index` — номер клетки в
    ней. Маски лежат в координатах клетки, поэтому вызывать это надо до
    обрезки клетки по альфе (и до любого масштабирования).
    """
    table = FLAG_TABLES.get(path)
    colour = flag_color(owner)
    if sprite is None or table is None or colour is None:
        return sprite
    boxes = flag_masks(table).get(index)
    if not boxes:
        return sprite
    out = sprite.copy()
    px = out.load()
    fill = colour + (255,)
    for x0, y0, _w, _h, rows in boxes:
        for dy, row in enumerate(rows):
            y = y0 + dy
            if not 0 <= y < out.height:
                continue
            for dx, ch in enumerate(row):
                x = x0 + dx
                if ch == "#" and 0 <= x < out.width:
                    px[x, y] = fill
    return out


def hero_flag_anchor(cls):
    """Верх пустого древка над головой героя: (dx, dy) от угла спрайта."""
    if cls is None:
        return None
    if "hero_flag" not in _CELLS:
        raw = _def_table(HERO_MAP_JSON, "flag_anchors")
        anchors = {}
        for key, value in raw.items():
            if not value:
                continue
            try:
                anchors[int(key)] = (int(value[0]), int(value[1]))
            except (TypeError, ValueError):
                continue
        _CELLS["hero_flag"] = anchors
    try:
        return _CELLS["hero_flag"].get(int(cls))
    except (TypeError, ValueError):
        return None


def hero_flag_sprite(owner, k):
    """Спрайт флага над древком героя — клетка `flags.png`, зеркально.

    В `flags.png` полотно нарисовано справа от древка, а в игре над головой
    героя висит слева, поэтому клетка зеркалится. Размер — как в игре: один
    пиксель спрайта на пиксель карты (`k` = scale / 32), клетка 13×20.
    None — если у героя нет цвета игрока (у ничейного героя флага нет).
    """
    who = player_flag(owner)
    if who is None:
        return None
    key = ("heroflag", who, round(float(k), 4))
    if key in _SPRITES:
        return _SPRITES[key]
    sheet = _atlas(FLAG_SPRITES_PATH)
    cw, ch = FLAG_CELL
    sprite = None
    if sheet is not None and (who + 1) * cw <= sheet.width:
        sprite = sheet.crop((who * cw, 0, (who + 1) * cw, ch))
        sprite = sprite.transpose(Image.FLIP_LEFT_RIGHT)
        sprite = sprite.resize((max(1, int(round(cw * k))),
                                max(1, int(round(ch * k)))), Image.NEAREST)
    _SPRITES[key] = sprite
    return sprite


def _atlas_cell(path, index, cell, size, crisp=False):
    """Клетка `index` из таблицы `path`, вписанная в квадрат `size`.

    `cell` — (ширина, высота) клетки: у портретов это 58×64, у спрайтов на
    карте — (cell_width, cell_height) из `units_map.json`, и перепутать их
    нельзя, иначе у портрета срежется низ.
    """
    cell_w, cell_h = (cell, cell) if isinstance(cell, int) else cell
    key = (path, index, cell_w, cell_h, size, crisp)
    if key in _SPRITES:
        return _SPRITES[key]
    sheet = _atlas(path)
    sprite = None
    if (sheet is not None and index is not None and index >= 0
            and (index + 1) * cell_w <= sheet.width):
        sprite = sheet.crop((index * cell_w, 0, (index + 1) * cell_w, cell_h))
        bbox = sprite.split()[3].getbbox()
        if bbox:
            sprite = sprite.crop(bbox)
        sprite = _scaled(sprite, size, crisp)
    _SPRITES[key] = sprite
    return sprite


def artifact_icon(aid, size, sub=-1, crisp=False):
    """Иконка артефакта по id из сейва, вписанная в квадрат `size`.

    У свитка заклинания (`aid == 1`) иконка зависит от `sub` — id заклинания,
    которое в нём лежит: на свитке рисуется именно оно (`data/spell_scroll.*`).
    None — если id неизвестен (HotA-артефакты, которых нет в выгрузке вики)
    или файла нет: вызывающий рисует прежний векторный значок.
    """
    key = ("art", aid, size, sub if aid == SCROLL_ARTIFACT else None, crisp)
    if key in _SPRITES:
        return _SPRITES[key]
    icon = None
    if aid == SCROLL_ARTIFACT and sub is not None and sub >= 0:
        icon = _atlas_cell(SPELL_SCROLL_PATH, sub, spell_scroll_cell(), size,
                           crisp)
    if icon is None and aid is not None and aid >= 0:
        try:
            icon = Image.open(os.path.join(ART_ICON_DIR, "%s.png" % int(aid)))
            icon = _scaled(icon.convert("RGBA"), size, crisp)
        except (OSError, ValueError):
            icon = None
    _SPRITES[key] = icon
    return icon


def _json_cell(path, fallback):
    """(ширина, высота) клетки таблицы из её json-описания.

    Кешируется по пути: функция зовётся на каждом нарисованном объекте, и
    без кеша это был разбор одного и того же JSON сотни раз на кадр (на
    приближенной карте — четверть всего времени рендера).
    """
    key = "cell:" + path
    if key not in _CELLS:
        try:
            with open(path, encoding="utf-8") as fh:
                meta = json.load(fh)
            _CELLS[key] = (int(meta["cell_width"]), int(meta["cell_height"]))
        except (OSError, ValueError, KeyError):
            _CELLS[key] = fallback
    return _CELLS[key]


def units_map_cell():
    """Клетка таблицы «существо на карте» (размер — из `units_map.json`)."""
    if "units_map" not in _CELLS:
        _CELLS["units_map"] = _json_cell(UNITS_MAP_JSON, UNITS_MAP_CELL)
    return _CELLS["units_map"]


def spell_scroll_cell():
    """Клетка таблицы «свиток с заклинанием» (из `spell_scroll.json`)."""
    if "spell_scroll" not in _CELLS:
        _CELLS["spell_scroll"] = _json_cell(SPELL_SCROLL_JSON, (58, 64))
    return _CELLS["spell_scroll"]


def creature_map_icon(cid, size):
    """Существо на карте (первый кадр спрайта), вписанное в квадрат `size`.

    Это вариант «в квадрат» — нужен там, где размер задаётся слотом (портрет
    в окне героя). На карте спрайт рисуется в масштабе карты — см.
    `creature_map_sprite`.
    """
    return _atlas_cell(UNITS_MAP_PATH, cid, units_map_cell(), size,
                       crisp=True)


def _atlas_cell_k(path, index, cell, k, owner=None):
    """Клетка `index` в масштабе `k` пикселей картинки на пиксель спрайта.

    На карте один пиксель спрайта — это один пиксель карты (в игре существа
    и артефакты нарисованы пиксель в пиксель при клетке 32×32), а в кадре
    пикселей на клетку `scale`, то есть `k = scale / 32`. Так спрайт на зуме
    остаётся таким же пиксельным, как в игре, а не раздувается в десяток
    огромных квадратов.

    `owner` — цвет владельца: тогда внутренность нарисованного на спрайте
    флага заливается его цветом (`flag_tint`), ещё до масштабирования.
    """
    cell_w, cell_h = (cell, cell) if isinstance(cell, int) else cell
    key = (path, index, cell_w, cell_h, round(float(k), 4), owner)
    if key in _SPRITES:
        return _SPRITES[key]
    sheet = _atlas(path)
    sprite = None
    if (sheet is not None and index is not None and index >= 0
            and (index + 1) * cell_w <= sheet.width):
        sprite = sheet.crop((index * cell_w, 0, (index + 1) * cell_w, cell_h))
        bbox = sprite.split()[3].getbbox()
        sprite = flag_tint(sprite, path, index, owner)
        if bbox:
            sprite = sprite.crop(bbox)
        sprite = sprite.resize(
            (max(1, int(round(sprite.width * k))),
             max(1, int(round(sprite.height * k)))), Image.NEAREST)
    _SPRITES[key] = sprite
    return sprite


def creature_map_sprite(cid, k):
    """Спрайт существа на карте в масштабе карты (`k` = scale / 32)."""
    return _atlas_cell_k(UNITS_MAP_PATH, cid, units_map_cell(), k)


def artifact_map_sprite(aid, k, sub=-1):
    """Иконка артефакта на карте в масштабе карты.

    `k` — пикселей картинки на пиксель иконки. Иконка из инвентаря 40×40 — это
    тот же спрайт, что в игре рисуется в клетке 32×32, поэтому на карте ей
    даётся `k = scale / ART_ICON_CELL` (примерно клетка).
    """
    key = ("artk", aid, sub if aid == SCROLL_ARTIFACT else None,
           round(float(k), 4))
    if key in _SPRITES:
        return _SPRITES[key]
    sprite = None
    if aid == SCROLL_ARTIFACT and sub is not None and sub >= 0:
        sprite = _atlas_cell_k(SPELL_SCROLL_PATH, sub, spell_scroll_cell(), k)
    if sprite is None and aid is not None and aid >= 0:
        try:
            icon = Image.open(os.path.join(ART_ICON_DIR, "%s.png" % int(aid)))
            icon = icon.convert("RGBA")
            sprite = icon.resize(
                (max(1, int(round(icon.width * k))),
                 max(1, int(round(icon.height * k)))), Image.NEAREST)
        except (OSError, ValueError):
            sprite = None
    _SPRITES[key] = sprite
    return sprite


def _atlas_cell_k_raw(path, index, cell, k, owner=None):
    """Клетка `index` в масштабе `k` — без обрезки по альфе.

    У существ и иконок обрезка полей только помогает (значок вписывается
    в значок), но у героев и городов она ломает привязку: спрайт лежит в
    клетке уже выровненным (низ — низ клетки, центр — центр клетки), а
    альфа-bbox у города смещён вбок флагом и трубами. Поэтому тут клетка
    берётся как есть. `owner` — как у `_atlas_cell_k`: залить флаг на спрайте.
    """
    cell_w, cell_h = (cell, cell) if isinstance(cell, int) else cell
    key = (path, index, cell_w, cell_h, round(float(k), 4), "raw", owner)
    if key in _SPRITES:
        return _SPRITES[key]
    sheet = _atlas(path)
    sprite = None
    if (sheet is not None and index is not None and index >= 0
            and (index + 1) * cell_w <= sheet.width):
        sprite = sheet.crop((index * cell_w, 0, (index + 1) * cell_w, cell_h))
        sprite = flag_tint(sprite, path, index, owner)
        sprite = sprite.resize(
            (max(1, int(round(sprite.width * k))),
             max(1, int(round(sprite.height * k)))), Image.NEAREST)
    _SPRITES[key] = sprite
    return sprite


_GHOSTS = {}


def ghost_sprite(spr, alpha=None):
    """Полупрозрачная копия готового значка (кеш по самой картинке).

    Ключ — `id(spr)`, но в кеше лежит и сама картинка: пока она жива, `id`
    не переиспользуется (спрайты приходят из `_SPRITES`, т.е. живут долго).
    Картинка копируется один раз: пересобирать альфу на каждый кадр нельзя.
    """
    a = GHOST_ALPHA if alpha is None else int(alpha)
    key = (id(spr), a)
    entry = _GHOSTS.get(key)
    if entry is not None and entry[0] is spr:
        return entry[1]
    ghost = spr.copy()
    ghost.putalpha(spr.getchannel("A").point(lambda v: v * a // 255))
    _GHOSTS[key] = (spr, ghost)
    return ghost


def sprite_box(spr):
    """Видимая часть спрайта: (dx, dy, ширина, высота) от его угла.

    Клетка таблицы у городов, жилищ и важных объектов — одна на все спрайты
    (192×192, 160×137, 196×141), и вокруг маленького спрайта в ней остаётся
    много прозрачного запаса. Рисовать по клетке целиком правильно (спрайт в
    ней уже выровненн низом и центром), а вот подсветка и горячая зона должны
    обводить сам спрайт, а не пустые поля — иначе белая рамка вокруг жилища
    выходит втрое больше картинки.

    Результат кешируется на самой картинке: `spr` — готовый спрайт из кеша
    `_SPRITES`, он живёт долго, а `split()[3].getbbox()` — это проход по всем
    пикселям.
    """
    box = getattr(spr, "sprite_box", None)
    if box is None:
        bbox = spr.split()[3].getbbox() or (0, 0, spr.width, spr.height)
        box = (bbox[0], bbox[1], bbox[2] - bbox[0], bbox[3] - bbox[1])
        spr.sprite_box = box
    return box


# Пиксель силуэта: альфа не ниже — «свой». Порог, а не нуль: у спрайтов
# карты есть полупрозрачная тень по краю, и по нулю силуэт раздувался на
# 1–2 px в каждую сторону, а горячая зона цепляла воздух рядом с объектом.
MASK_ALPHA = 96


def sprite_mask(spr):
    """Силуэт спрайта для горячей зоны: (dx, dy, ширина, высота, ряды).

    `ряды` — по кортежу прогонов `(x0, x1)` на каждую строку видимой части
    (их может быть несколько: у звезды, например, две нижние лапы). Прямо-
    угольника мало: у города, жилища и сокровищницы вокруг спрайта остаются
    прозрачные поля, и обводка по bbox цепляла пустоту рядом с картинкой.

    Кешируется на самой картинке (как `sprite_box`): `spr` — готовый спрайт
    из кеша `_SPRITES`, и он живёт долго.
    """
    mask = getattr(spr, "sprite_mask", None)
    if mask is not None:
        return mask
    alpha = spr.getchannel("A")
    bbox = alpha.getbbox() or (0, 0, spr.width, spr.height)
    px = alpha.load()
    rows = []
    for y in range(bbox[1], bbox[3]):
        runs = []
        start = None
        for x in range(bbox[0], bbox[2]):
            if px[x, y] >= MASK_ALPHA:
                if start is None:
                    start = x
            elif start is not None:
                runs.append((start, x))
                start = None
        if start is not None:
            runs.append((start, bbox[2]))
        rows.append(tuple(runs))
    mask = (bbox[0], bbox[1], bbox[2] - bbox[0], bbox[3] - bbox[1],
            tuple(rows))
    spr.sprite_mask = mask
    return mask


def mask_hit(mask, x, y):
    """Точка (в пикселях спрайта) попала ли в силуэт `mask`."""
    dx, dy, w, h, rows = mask
    x = int(math.floor(x))
    y = int(math.floor(y))
    if not (dx <= x < dx + w and dy <= y < dy + h):
        return False
    for x0, x1 in rows[y - dy]:
        if x0 <= x < x1:
            return True
    return False


def hero_map_cell():
    """Клетка таблицы «герой на карте» (из `hero_map.json`)."""
    if "hero_map" not in _CELLS:
        _CELLS["hero_map"] = _json_cell(HERO_MAP_JSON, (51, 59))
    return _CELLS["hero_map"]


def hero_map_sprite(cls, k):
    """Спрайт героя на карте в масштабе карты (`k` = scale / 32).

    Клетка таблицы — `hero_class` героя: в игре герой одного класса на карте
    выглядит одинаково. Классы, которых нет в выгрузке вики (Bulwark 22–23),
    дают None — вызывающий рисует прежний кружок с уровнем.
    """
    if cls is None or cls < 0:
        return None
    return _atlas_cell_k_raw(HERO_MAP_PATH, int(cls), hero_map_cell(), k)


def town_sprites():
    """Таблица «имя дефа города → клетка» из `town_sprites.json`."""
    if "towns" not in _CELLS:
        table = {}
        try:
            with open(TOWN_SPRITES_JSON, encoding="utf-8") as fh:
                table = dict(json.load(fh).get("towns") or {})
        except (OSError, ValueError):
            table = {}
        _CELLS["towns"] = table
    return _CELLS["towns"]


def town_sprites_cell():
    """Клетка таблицы «город на карте» (из `town_sprites.json`)."""
    if "town_sprites" not in _CELLS:
        _CELLS["town_sprites"] = _json_cell(TOWN_SPRITES_JSON, (192, 192))
    return _CELLS["town_sprites"]


def town_map_sprite(def_name, k, owner=None):
    """Спрайт города в масштабе карты; None — если такого дефа в таблице нет.

    `def_name` — имя дефа из сейва (`AVCforf0.def`), в таблице — нижний
    регистр без расширения. Именно деф, а не пара (замок, форт): игра уже
    выбрала спрайт по постройкам, и пересчитывать нечего. `owner` — цвет
    игрока: им заливается полотно флагов, уже нарисованных на спрайте.
    """
    if not def_name:
        return None
    stem = def_name.lower()
    if stem.endswith(".def"):
        stem = stem[:-4]
    index = town_sprites().get(stem)
    if index is None:
        return None
    return _atlas_cell_k_raw(TOWN_SPRITES_PATH, index, town_sprites_cell(), k,
                             owner)


def mine_sprites():
    """Таблица «ресурс → террейн → клетка» из `mine_sprites.json`."""
    if "mines" not in _CELLS:
        table = {}
        try:
            with open(MINE_SPRITES_JSON, encoding="utf-8") as fh:
                table = dict(json.load(fh).get("mines") or {})
        except (OSError, ValueError):
            table = {}
        _CELLS["mines"] = table
    return _CELLS["mines"]


def mine_sprites_cell():
    """Клетка таблицы шахт (из `mine_sprites.json`)."""
    if "mine_sprites" not in _CELLS:
        _CELLS["mine_sprites"] = _json_cell(MINE_SPRITES_JSON, (142, 96))
    return _CELLS["mine_sprites"]


def mine_map_sprite(resource, terrain, k, owner=None):
    """Спрайт шахты в масштабе карты (`k` = scale / 32).

    `resource` — ресурс из `MINE_RESOURCES` (`wood`, `gold`, ...), `terrain` —
    имя террейна клетки, на которой стоит шахта: в игре шахта нарисована
    по-разному на снегу, в лаве, в пустоши. Если варианта для террейна нет
    (у лесопилки нет болота, у серы и кристаллов — один на все террейны),
    берётся `grass`; если нет и его — None, и вызывающий рисует прежний
    кружок с иконкой ресурса.

    `owner` — цвет игрока: им заливается полотно флага, уже нарисованное на
    спрайте (None/`0xFF` — ничей объект, полотно серое).

    В клетке спрайт прижат низом, а сверху может остаться прозрачный запас
    (клетка одна на все шахты: самая большая из них — 142×96), поэтому
    картинка обрезается по альфе: привязка идёт к самому спрайту, а не к
    пустому верху клетки.
    """
    by_terrain = mine_sprites().get(resource)
    if not by_terrain:
        return None
    index = by_terrain.get(terrain)
    if index is None:
        index = by_terrain.get("grass")
    if index is None:
        return None
    return _atlas_cell_k(MINE_SPRITES_PATH, index, mine_sprites_cell(), k,
                         owner)


def mine_map_cell(resource, terrain):
    """Номер клетки таблицы шахт для пары (ресурс, террейн) — для якоря флага."""
    by_terrain = mine_sprites().get(resource)
    if not by_terrain:
        return None
    index = by_terrain.get(terrain)
    if index is None:
        index = by_terrain.get("grass")
    return index


def _json_meta(path):
    """JSON-описание таблицы спрайтов целиком (с кешем на процесс)."""
    cache_key = "json:" + path
    if cache_key not in _CELLS:
        meta = {}
        try:
            with open(path, encoding="utf-8") as fh:
                meta = json.load(fh)
        except (OSError, ValueError):
            meta = {}
        _CELLS[cache_key] = meta
    return _CELLS[cache_key]


def _def_table(path, key):
    """Словарь из JSON-описания таблицы (пустой, если файла или ключа нет).

    Возвращается тот же объект из кеша, без копии: таблица вызывается на
    каждом объекте кадра (сотни раз), а копия словаря на 70 ключей на каждый
    вызов — это десятки миллисекунд на кадр. Никто из вызывающих таблицу
    не меняет.
    """
    value = _json_meta(path).get(key)
    return value if isinstance(value, dict) else {}


def _def_cell(path, fallback):
    return _json_cell(path, fallback)


def dwelling_sprites():
    """Таблица «имя дефа жилища → клетка» (`dwelling_sprites.json`)."""
    return _def_table(DWELLING_SPRITES_JSON, "dwellings")


def dwelling_map_sprite(def_name, k, owner=None):
    """Спрайт жилища в масштабе карты (`k` = scale / 32).

    В записи жилища лежит только id существа, а спрайт в игре выбирается
    дефом объекта (`avgpike0.def`, `avggorg0.def` …), поэтому таблица
    индексируется именем дефа из списка объектов сейва (см. `extract_day`).
    None — если дефа нет в таблице (тогда рисуется прежний ромб). `owner` —
    цвет игрока: им заливается полотно флага, уже нарисованное на спрайте.
    """
    if not def_name:
        return None
    stem = def_name.lower()
    if stem.endswith(".def"):
        stem = stem[:-4]
    index = dwelling_sprites().get(stem)
    if index is None:
        return None
    # клетка берётся целой (как у городов): спрайт в ней уже выровнен низом
    # и центром, а альфа-bbox сдвинут флагом и трубками
    return _atlas_cell_k_raw(DWELLING_SPRITES_PATH, index,
                             _def_cell(DWELLING_SPRITES_JSON, (160, 137)), k,
                             owner)


def object_sprites():
    """Таблица «имя дефа объекта → клетка» (`object_sprites.json`)."""
    return _def_table(OBJECT_SPRITES_JSON, "objects")


def object_info(def_name):
    """Имя и категория важного объекта по дефу (None, если не важный)."""
    stem = (def_name or "").lower()
    if stem.endswith(".def"):
        stem = stem[:-4]
    if not stem:
        return None
    names = _def_table(OBJECT_SPRITES_JSON, "names")
    if stem not in names:
        return None
    meta = names[stem]
    kinds = _def_table(OBJECT_SPRITES_JSON, "kinds")
    return {"def": stem, "en": meta.get("en"), "ru": meta.get("ru"),
            "kind": kinds.get(stem)}


# ---------------------------------------------------------------------------
# 1b. Содержимое объектов, у которых оно есть в сейве
# ---------------------------------------------------------------------------
# Порядок ресурсов в записях сейва (i32[7] у игрока и у награды банка).
# Имена — как у `MINE_RESOURCES` и в `data/res_icons` (`gem.png`): одни и те же
# иконки рисуются и на шахтах, и в линии ресурсов панели.
RESOURCES = ("wood", "mercury", "ore", "sulfur", "crystal", "gem", "gold")
# Размеры шрифта строки ресурсов в панели — от крупного к мелкому. Берётся
# первый, при котором семь колонок ещё влезают во всю ширину панели: чем
# шире панель, тем крупнее цифры и иконки (было жёстко 12 px в левом углу).
RES_ROW_SIZES = (24, 22, 20, 18, 16, 15, 14, 13, 12)
# Родительный падеж — текст идёт только с числом: «6 серы, 3000 золота».
RESOURCE_WORDS = {"wood": "дерева", "mercury": "ртути", "ore": "руды",
                  "sulfur": "серы", "crystal": "кристаллов",
                  "gem": "самоцветов", "gold": "золота"}

# Банк в сейве: тип объекта (16 — сокровищницы HotA/SoD, 25 — утопия
# драконов), у каждого своя запись в `tail.creature_banks`. Константы живут
# в `gm1map` — там же, где их читает `object_states`.
BANK_OBJECT_TYPE, UTOPIA_OBJECT_TYPE = gm1map.BANK_OBJECT_TYPES
UNIVERSITY_OBJECT_TYPE = gm1map.UNIVERSITY_OBJECT_TYPE
TREE_OBJECT_TYPE = gm1map.TREE_OBJECT_TYPE
# Биты поля `Tile+14` с клетки-входа (см. `gm1map.object_states`): с 13-го
# бита — номер записи в списке состояний, у древа знаний в 13–14 — cost_type.
STATE_INDEX_SHIFT = 13
STATE_INDEX_MASK = 0x7FF
TREE_COST_MASK = 0x3
# Древо знаний: чем платить за уровень (cost_type из сейва).
TREE_COSTS = {0: "бесплатно", 1: "2000 золота", 2: "10 самоцветов"}
BANK_LEVELS_JSON = os.path.join(DATA_DIR, "bank_levels.json")


def object_state_index(props, mask=STATE_INDEX_MASK,
                      shift=STATE_INDEX_SHIFT):
    """Номер записи в списке состояний объекта (банк, университет)."""
    if props is None:
        return None
    return (props >> shift) & mask


def bank_key(type_id, subtype):
    """Ключ таблицы `bank_levels.json`: «тип объекта:подтип шаблона»."""
    return "%d:%d" % (type_id, subtype)


def bank_title(type_id, subtype):
    """Имя банка по типу/подтипу (None, если такого банка в таблице нет)."""
    return _def_table(BANK_LEVELS_JSON, "names").get(
        bank_key(type_id, subtype))


def bank_level(type_id, subtype, record):
    """Уровень банка 1…4 — по составу охраны (`data/bank_levels.json`).

    Отдельного поля «уровень» в сейве нет: в редакторе HotA это настройка
    объекта, а в сохранении от неё остаётся тот же след, что и от уровня, —
    размер охраны. Каждый уровень даёт свой размер стольких-то существ,
    и лестницы этих размеров лежат в `data/bank_levels.json` (сверены с
    вики и документацией HotA на 284 банках 1.7.3 и 81 банке 1.8.1).

    Для «чёрной башни» охрана — один дракон, и размер у всех уровней
    одинаковый, поэтому там уровень считается по существу (зелёный → красный
    → золотой → чёрный).

    None — если запись пустая (банк разграблен) или банка нет в таблице.
    """
    stacks = (record or {}).get("guards", {}).get("stacks") or []
    if not stacks:
        return None
    key = bank_key(type_id, subtype)
    order = _def_table(BANK_LEVELS_JSON, "creature_order").get(key)
    if order:
        names = {creature_name(s["creature"]) for s in stacks}
        for i, name in enumerate(order):
            if name in names:
                return i + 1
        return None
    ladder = _def_table(BANK_LEVELS_JSON, "guards_total").get(key)
    if not ladder:
        return None
    total = sum(s.get("count") or 0 for s in stacks)
    level = sum(1 for size in ladder if size < total) + 1
    return max(1, min(len(ladder), level))


def bank_contents(type_id, subtype, record):
    """Содержимое сокровищницы/утопии: уровень, охрана, награда, артефакты.

    `record` — запись из `tail.creature_banks` (её номер берётся по
    `object_state_index` с клетки-входа объекта). None — записи нет.
    """
    if not record:
        return None
    guards = [{"creature": s["creature"],
               "name": creature_name(s["creature"]),
               "count": s.get("count") or 0}
              for s in record.get("guards", {}).get("stacks") or ()]
    resources = [{"resource": RESOURCES[i], "count": value}
                 for i, value in enumerate(record.get("resources") or ())
                 if value]
    cid = record.get("reward_creature", -1)
    creature_reward = (None if cid is None or cid < 0
                       else {"creature": cid, "name": creature_name(cid),
                             "count": record.get("reward_count") or 0})
    artifacts = [{"id": aid, "name": artifact_name(aid)}
                 for aid in record.get("artifacts") or ()]
    return {"level": bank_level(type_id, subtype, record),
            "guards": guards,
            "guards_total": sum(g["count"] for g in guards),
            "guards_ai": int(round(army_ai(guards))),
            "resources": resources,
            "creature_reward": creature_reward,
            "artifacts": artifacts,
            "cleared": not guards}


def university_skills(record):
    """Навыки университета из записи `tail.universities` (4 id навыков)."""
    return [{"id": sid, "name": skill_name(sid)} for sid in record or ()]


def object_map_sprite(def_name, k):
    """Спрайт важного объекта (сокровищница, утопия, качалка) в масштабе карты."""
    stem = (def_name or "").lower()
    if stem.endswith(".def"):
        stem = stem[:-4]
    if not stem:
        return None
    index = object_sprites().get(stem)
    if index is None:
        return None
    return _atlas_cell_k_raw(OBJECT_SPRITES_PATH, index,
                             _def_cell(OBJECT_SPRITES_JSON, (196, 141)), k)


def vw_icons():
    """Метаданные таблицы иконок «просмотра мира» (`vwsymbol.json`)."""
    return _json_meta(VWSYMBOL_JSON)


def vw_icon(name, owner, size, crisp=False):
    """Иконка «просмотра мира» в цвете игрока, вписанная в квадрат `size`.

    `name` — из `vwsymbol.json` (`mine_wood` … `mine_gold`), `owner` — цвет
    игрока 0…7 или None/`0xFF` у ничейной шахты: тогда берётся последний,
    нейтральный набор (`players - 1`). Иконка в таблице 27×16, а на карте
    она ужимается до 13–16 px: уменьшение идёт LANCZOS-ом (`crisp=False`),
    иначе от щита с ресурсом остаются одни угловатые пятна.
    """
    meta = vw_icons()
    icons = list(meta.get("icons") or ())
    if name not in icons:
        return None
    per = int(meta.get("per_player") or len(icons))
    players = int(meta.get("players") or 8)
    neutral = max(0, players - 1)
    who = int(owner) if owner is not None and 0 <= int(owner) < neutral else neutral
    index = who * per + icons.index(name)
    cell = (int(meta.get("cell_width") or 16), int(meta.get("cell_height") or 16))
    return _atlas_cell(VWSYMBOL_PATH, index, cell, size, crisp=crisp)


def vw_marks():
    """Метаданные таблицы значков города/героя/артефакта (`vwmarks.json`)."""
    return _json_meta(VWMARKS_JSON)


def vw_mark(kind, owner, size, crisp=False):
    """Значок «просмотра мира» в цвете игрока, вписанный в квадрат `size`.

    `kind` — `flag` (город), `shield` (герой) или `star` (артефакт). В полосе
    `Vwsymbol.png` значки склеены парами: флаг и щит на каждый из девяти
    цветов (0…7 — игроки, последний — нейтральный, туда же попадает
    `None`/`0xFF`); звезда одна и лежит последней клеткой. Раскладка — из
    `vwmarks.json`: `цвет × per_color + (0 — флаг, 1 — щит)`.
    """
    meta = vw_marks()
    kinds = list(meta.get("kinds") or ())
    if kind not in kinds:
        return None
    count = int(meta.get("count") or 0)
    per_color = int(meta.get("per_color") or 0)
    where = kinds.index(kind)
    if per_color <= 0:
        return None
    if where >= per_color:
        # значки вне цветовых наборов (звезда) лежат в конце полосы
        index = count - len(kinds) + where
    else:
        neutral = max(0, int(meta.get("players") or 1) - 1)
        try:
            who = int(owner) if owner is not None else neutral
        except (TypeError, ValueError):
            who = neutral
        if not 0 <= who < neutral:
            who = neutral
        index = who * per_color + where
    cell = (int(meta.get("cell_width") or 20),
            int(meta.get("cell_height") or 16))
    return _atlas_cell(VWMARKS_PATH, index, cell, size, crisp=crisp)


def creature_portrait(cid, size):
    """Портрет существа 58×64 (армия, гарнизоны), вписанный в квадрат `size`."""
    return _atlas_cell(UNITS_PORTRAITS_PATH, cid, PORTRAIT_SIZE, size)


def hero_portrait(hid, size):
    """Портрет героя по hero_id, включая героев кампаний с id 144–155."""
    return _atlas_cell(HERO_PORTRAITS_PATH, hid, PORTRAIT_SIZE, size)


_HEROES_JSON = None


def hero_classes():
    """Названия классов героев из data/heroes.json (индекс = hero_class)."""
    global _HEROES_JSON
    if _HEROES_JSON is None:
        try:
            with open(os.path.join(DATA_DIR, "heroes.json"),
                      encoding="utf-8") as fh:
                _HEROES_JSON = json.load(fh)
        except (OSError, ValueError):
            _HEROES_JSON = {}
    return _HEROES_JSON.get("classes") or []


def _json_table(name):
    """Таблица «id → имя» из data/*.json (кеш на процесс)."""
    if name not in _TABLES:
        try:
            with open(os.path.join(DATA_DIR, name), encoding="utf-8") as fh:
                _TABLES[name] = {int(k): v for k, v in json.load(fh).items()}
        except (OSError, ValueError):
            _TABLES[name] = {}
    return _TABLES[name]


def hero_specialty(hid):
    """Название специализации героя HotA по id или None."""
    return _json_table("hero_specialties.json").get(hid)


def creature_name(cid):
    return (creature_table().get(cid) or {}).get("name") or ("creature %d" % cid)


def creature_level(cid):
    return (creature_table().get(cid) or {}).get("level")


def spell_name(sid):
    return _json_table("spells.json").get(sid) or ("spell %d" % sid)


def skill_name(sid):
    return _json_table("skills.json").get(sid) or ("skill %d" % sid)


def artifact_name(aid, sub=-1):
    """Имя артефакта; свиток (artifact 1) называется по заклинанию в `sub`."""
    if aid == 1 and sub is not None and sub >= 0:
        return "Spell Scroll: %s" % spell_name(sub)
    return _json_table("artifacts.json").get(aid) or ("artifact %d" % aid)


def building_name(bid):
    if 30 <= bid <= 43:
        template = tr("жилище %d ур.") if bid <= 36 else tr("жилище %d ур. (улучш.)")
        return template % ((bid - 30) % 7 + 1)
    return tr(BUILDING_NAMES.get(bid, tr("здание %d") % bid))


def power_model():
    """Модуль модели силы (`h3parser.power`) с путём к корню репозитория."""
    root = os.path.dirname(HERE)
    if root not in sys.path:
        sys.path.insert(0, root)
    import h3parser.power as power
    return power


def ai_values():
    """Модель силы — точно та же, что в отчёте (`h3parser.power`)."""
    global _AI
    if _AI is None:
        _AI = power_model().CreatureValues(CREATURE_AI_PATH)
    return _AI


def army_ai(stacks):
    """AI value стопки [{'name','count'}] (гарнизоны — без множителей)."""
    cv = ai_values()
    return sum((s.get("count") or 0) * cv.ai(s.get("name"))
               for s in stacks or ())


def hero_strength(stacks, attack, defense):
    """Сила армии героя: AI value × множители атаки/защиты (как в отчёте)."""
    return power_model().hero_eff(army_ai(stacks), attack, defense)


_GLYPHS = {}


def glyph(text, size, weight="regular", stroke=1, fill=TEXT,
          stroke_fill=(20, 20, 20)):
    """Готовая RGBA-картинка цифры/буквы (кеш по всем параметрам).

    На кадре до трёхсот цифр (уровни жилищ/героев, число зданий), и каждый
    `draw.text` с обводкой растрирует глиф заново — это половина времени
    рендера. Цифра рисуется один раз на (текст, размер, начертание, цвета),
    затем вставляется как картинка с прозрачным фоном.
    """
    key = (str(text), int(size), weight, int(stroke), tuple(fill),
           tuple(stroke_fill))
    if key not in _GLYPHS:
        font = _font(int(size), weight)
        box = font.getbbox(str(text), stroke_width=int(stroke))
        w = max(1, box[2] - box[0])
        h = max(1, box[3] - box[1])
        img = Image.new("RGBA", (w + 2, h + 2), (0, 0, 0, 0))
        ImageDraw.Draw(img).text((1 - box[0], 1 - box[1]), str(text),
                                 fill=tuple(fill) + (255,), font=font,
                                 stroke_width=int(stroke),
                                 stroke_fill=tuple(stroke_fill) + (255,))
        _GLYPHS[key] = img
    return _GLYPHS[key]


def draw_glyph(frame, cx, cy, text, size, fill=TEXT):
    """Цифра/буква по центру (cx, cy) с тёмной обводкой, из кеша картинок."""
    img = glyph(text, size, fill=fill)
    x = int(round(cx - img.width / 2.0))
    y = int(round(cy - img.height / 2.0))
    frame.paste(img, (x, y), img)


def dwelling_creature(rec):
    """Жилище -> (id существа, имя, уровень); в сейве id лежат в creature_types."""
    for cid in rec.get("creature_types") or ():
        if cid == 255:
            continue
        info = creature_table().get(cid) or {}
        return cid, info.get("name"), info.get("level")
    return None, None, None


# тип города (байт `type` в записи города) -> фракция; те же имена, что
# в data/creatures.json, источник — h3sed `version/hota.py` (TOWN_TYPES)
TOWN_TYPES = {0: "Castle", 1: "Rampart", 2: "Tower", 3: "Inferno",
              4: "Necropolis", 5: "Dungeon", 6: "Stronghold",
              7: "Fortress", 8: "Conflux", 9: "Cove", 10: "Factory",
              11: "Bulwark"}


def town_faction(typ):
    """Фракция города по типу (None, если тип незнакомый)."""
    return TOWN_TYPES.get(typ)


def building_icons():
    """Таблица «имя иконки постройки → клетка» (`building_icons.json`)."""
    return _def_table(BUILDING_ICONS_JSON, "icons")


def building_icon_cell(index):
    """Иконка постройки 58×64 по номеру клетки в `building_icons.png`.

    Атлас открывается один раз на процесс (`_atlas`) и клетка кешируется:
    раньше файл читался и **целиком декодировался** на каждый вызов, а в
    попапе города два десятка иконок — попап собирался ~0.35 с (тикет
    2026-12-08, «попап города отображается с задержкой»).
    """
    if index is None or index < 0:
        return None
    key = ("building", index)
    if key in _SPRITES:
        return _SPRITES[key]
    cell = _def_cell(BUILDING_ICONS_JSON, (58, 64))
    sheet = _atlas(BUILDING_ICONS_PATH)
    sprite = None
    if sheet is not None and (index + 1) * cell[0] <= sheet.width:
        sprite = sheet.crop((index * cell[0], 0, (index + 1) * cell[0],
                             cell[1]))
    _SPRITES[key] = sprite
    return sprite


def creature_of_level(faction, level, upgraded):
    """Существо города по фракции и уровню: улучшенное, если просили.

    Раньше выбор жил прямо в цикле `town_dwelling_rows` и выглядел так:
    `if cid is None: cid = c`, а на следующем витке — `if cid is not None:
    break`. То есть на первой же записи своего уровня, не совпавшей по
    признаку «улучшенное», запоминалось **базовое** существо и цикл сразу
    выходил — поэтому в попапе города все существа показывались
    неулучшенными, даже когда жилища апгрейднуты (тикет 2026-12-08).
    """
    same = [(c, info) for c, info in sorted(creature_table().items())
            if info.get("town") == faction and info.get("level") == level]
    for c, info in same:
        if bool(info.get("upgraded")) == upgraded:
            return c
    return same[0][0] if same else None


def town_dwelling_rows(town, ext_growth=None):
    """Жилища города: что построено, что улучшено, сколько ждёт найма и прирост.

    `town` — запись города из `gm1map` (маска зданий и счётчики найма),
    `ext_growth` — {(фракция, уровень): сколько лишних существ даёт прирост}
    от захваченных жилищ на карте. Прирост = базовый прирост существа,
    умноженный на цитадель (×1.5) или замок (×2), плюс эти лишние существа
    (H3: каждое жилище того же существа с флагом даёт +1 в неделю).

    Возвращает список словарей по уровням 1..7 (у Factory 8):
    `level`, `creature`, `name`, `built`, `upgraded`, `available`, `growth`,
    `base_growth`, `booster` (прирост выше того, что даёт замок), `sprite`.
    """
    built = set(town.get("buildings") or ())
    mask = town.get("buildings_mask")
    if mask is None:
        mask = sum(1 << b for b in built)
    faction = town_faction(town.get("type"))
    levels = sorted({info.get("level") for cid, info in creature_table().items()
                     if info.get("town") == faction and info.get("level")})
    # у Factory восьмой уровень — отдельные биты (44/45), у остальных 7
    citadel, castle = mask >> 8 & 1, mask >> 9 & 1
    mult = 2.0 if castle else (1.5 if citadel else 1.0)
    # «орды» дают жилищу своего уровня фиксированное число существ в неделю,
    # Грааль (бит 26) — ещё +50 % ко всему, что уже набежало (правило H3:
    # цитадель и замок множат только базовый прирост, Грааль применяется
    # последним)
    import town_buildings
    hordes = town_buildings.horde_growth(faction, built)
    grail = 26 in built
    avail = list(town.get("available") or ()) + [None] * 7
    extra_upgrade = town_buildings.EXTRA_UPGRADE.get(faction) or {}
    rows = []
    for level in levels:
        if level == 8:
            low, up = 44, 45
        else:
            low, up = 29 + level, 36 + level
        is_built = low in built or up in built
        upgraded = up in built
        # у Cove третий уровень улучшается дважды: второй апгрейд — свой бит
        # и своё существо (Sea Dog)
        variant = 1 if upgraded else 0
        cid = None
        if level in extra_upgrade and extra_upgrade[level][0] in built:
            variant = 2
            cid = extra_upgrade[level][1]
            is_built = upgraded = True
        if cid is None:
            cid = creature_of_level(faction, level, upgraded)
        info = creature_table().get(cid) or {}
        base = info.get("growth")
        extra = (ext_growth or {}).get((faction, level), 0)
        growth = int(base * mult) + extra + hordes.get(level, 0) if base else None
        if growth is not None and grail:
            growth = int(growth * 1.5)
        rows.append({"level": level, "creature": cid,
                     "name": info.get("name"), "built": is_built,
                     "upgraded": upgraded, "variant": variant,
                     "available": avail[level - 1] if is_built else 0,
                     "growth": growth, "base_growth": base,
                     "booster": bool(base) and growth > int(base * mult),
                     "sprite": None})
    return rows


_STAR_CACHE = {}


def blocked_overlay(img, blocked, lvl):
    """Подложка с непроходимыми клетками: полупрозрачный чёрный поверх террейна.

    `blocked` — байты из `gm1map.tiles_blocked` (1 — клетка непроходима),
    клетки лежат подряд по уровням (`w²` на уровень). Возвращает RGB-картинку
    того же размера; при отсутствии данных отдаёт её же как есть.
    """
    if not blocked:
        return img
    w = img.width
    per = w * w
    cells = blocked[lvl * per:(lvl + 1) * per]
    if len(cells) < per:                 # неполный слой — не рисуем
        return img
    mask = Image.new("L", (w, w), 0)
    mask.putdata([255 if v else 0 for v in cells])
    layer = Image.new("RGBA", (w, w), BLOCKED_OVERLAY)
    layer.putalpha(mask.point(lambda v: BLOCKED_OVERLAY[3] if v else 0))
    return Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")


# Направления выходов дорожного тайла до зеркального отражения (Tile+6,
# биты 4 и 5). Соседние клетки с дорогой не обязательно соединены.
_ROAD_N, _ROAD_W, _ROAD_E, _ROAD_S = (0, -1), (-1, 0), (1, 0), (0, 1)
_ROAD_EXITS = (
    ((_ROAD_E, _ROAD_S),) * 6
    + ((_ROAD_N, _ROAD_E, _ROAD_S),) * 2
    + ((_ROAD_W, _ROAD_E, _ROAD_S),) * 2
    + ((_ROAD_N, _ROAD_S),) * 2
    + ((_ROAD_W, _ROAD_E),) * 2
    + ((_ROAD_S,), (_ROAD_E,))
)
_ROAD_COLORS = {1: (166, 112, 63), 2: (175, 161, 130), 3: (169, 169, 169)}


def _road_cells(res):
    """Дорожные тайлы каждого уровня: (x, y, цвет, направления выходов)."""
    raw = res["raw"]
    w = res["map_size"]
    levels = [[] for _ in range(res["levels"])]
    for i, off in enumerate(res["tiles"]["offsets"]):
        kind, variant, flags = raw[off + 4:off + 7]
        if kind == 0:
            continue
        z, index = divmod(i, w * w)
        y, x = divmod(index, w)
        # Для незнакомого варианта хотя бы отмечаем саму клетку дороги.
        exits = _ROAD_EXITS[variant] if variant < len(_ROAD_EXITS) else ()
        sx = -1 if flags & 0x10 else 1
        sy = -1 if flags & 0x20 else 1
        levels[z].append((x, y, _ROAD_COLORS.get(kind, _ROAD_COLORS[2]),
                          tuple((dx * sx, dy * sy) for dx, dy in exits)))
    return levels


def _draw_roads(img, roads, scale, x0, y0, cols, rows):
    """Рисуем от середины клетки до её края, на том же масштабе, что карта."""
    draw = ImageDraw.Draw(img)
    width = max(1, scale // 3)
    half = scale // 2
    inset = (width - 1) // 2
    for x, y, color, exits in roads:
        if not (x0 <= x < x0 + cols and y0 <= y < y0 + rows):
            continue
        left = (x - x0) * scale
        top = (y - y0) * scale
        cx, cy = left + half, top + half
        draw.rectangle((cx - inset, cy - inset,
                        cx - inset + width - 1, cy - inset + width - 1),
                       fill=color)
        for dx, dy in exits:
            if dx:
                edge = left + (scale - 1 if dx > 0 else 0)
                box = (min(cx, edge), cy - inset,
                       max(cx, edge), cy - inset + width - 1)
            else:
                edge = top + (scale - 1 if dy > 0 else 0)
                box = (cx - inset, min(cy, edge),
                       cx - inset + width - 1, max(cy, edge))
            draw.rectangle(box, fill=color)

def _star(cx, cy, r, inner=0.45):
    """Восемь точек четырёхконечной звезды радиуса r вокруг (cx, cy).

    Смещения кешируются по (r, inner): на кадре до четырёхсот артефактов,
    синусы-косинусы для каждой звезды не нужны.
    """
    key = (r, round(inner, 2))
    offsets = _STAR_CACHE.get(key)
    if offsets is None:
        offsets = []
        for k in range(8):
            angle = -math.pi / 2 + k * math.pi / 4
            radius = r if k % 2 == 0 else r * inner
            offsets.append((radius * math.cos(angle),
                            radius * math.sin(angle)))
        _STAR_CACHE[key] = offsets
    return [(cx + dx, cy + dy) for dx, dy in offsets]


def player_color(owner):
    return PLAYER_COLORS.get(owner, NEUTRAL_COLOR)


# ---------------------------------------------------------------------------
# 1. Чтение набора сейвов
# ---------------------------------------------------------------------------
def save_code(stem):
    """Номер сейва по схеме имени «месяц-неделя-день» → (месяц, неделя, день).

    Так автозейвы и называют сами: `111.GM1` — месяц 1, неделя 1, день 1,
    `342.GM1` — месяц 3, неделя 4, день 2 (= ход 79). Месяцы 10–12 дают
    четыре цифры (`1011.GM1` — месяц 10, неделя 1, день 1): одну цифру на
    месяц без неоднозначности не уложить. Расширение бывает `.GM1`
    (одиночная партия) и `.GM2` (многопользовательская, hotseat) — схема
    имени у них одна.

    Всё остальное (`AutoSave.GM1`, `111 (2).GM1`, `999.GM1` — недели 9 не
    бывает, `1234.GM1` — дня 34 тоже) считается не сейвом партии и молча
    выкидывается: в папке рядом с сейвами обычно лежит еще куча хлама.
    Возвращает None для не-сейвов.
    """
    digits = "0123456789"
    if len(stem) not in (3, 4) or any(c not in digits for c in stem):
        return None
    month, week, day = int(stem[:-2]), int(stem[-2]), int(stem[-1])
    if not (1 <= month <= 12 and 1 <= week <= 4 and 1 <= day <= 7):
        return None
    return month, week, day


def list_saves(saves_dir, from_, to_):
    """Сейвы партии в порядке дней: только файлы по схеме «месяц-неделя-день».

    `from_`/`to_` — границы по номеру сейва (`111`…`342`, т.е. тот же код
    в виде числа); посторонние имена в диапазон не попадают вовсе.
    """
    try:
        names = sorted(os.listdir(saves_dir))
    except OSError:
        return []
    out = []
    for name in names:
        if not name.lower().endswith(SAVE_SUFFIXES):
            continue
        path = os.path.join(saves_dir, name)
        if not os.path.isfile(path):
            continue
        code = save_code(os.path.splitext(name)[0])
        if code is None:
            continue
        v = code[0] * 100 + code[1] * 10 + code[2]
        if from_ is not None and v < from_:
            continue
        if to_ is not None and v > to_:
            continue
        out.append((code, name, path))
    out.sort()
    return [path for _, _, path in out]


def _moves_from_state(raw, state):
    """Стрелки за прошлый ход: события `move` (0x01) и захваты города (0x04)."""
    moves = []
    caps = []
    pos = state["replay_events"]["offset"] + 4
    for _ in range(state["replay_events"]["count"]):
        tag = raw[pos]
        size, _sub = gm1props._event_size(raw, pos, len(raw))
        if tag == 0x01 or tag == 0x02:            # движение/телепорт героя
            # tag u8 + player u8 + hero u32 + dir u8 + 4 × u16 (x1,y1,x2,y2)
            player = raw[pos + 1]
            hero = struct.unpack_from("<I", raw, pos + 2)[0]
            x1, y1, x2, y2 = struct.unpack_from("<4H", raw, pos + 7)
            # hero нужен плану дня (tools/gm1timeline.py): по нему шаг
            # привязывается к своему герою, а teleport — не к ходьбе
            moves.append({"player": player, "hero": hero, "x1": x1,
                          "y1": y1, "x2": x2, "y2": y2,
                          "teleport": tag == 0x02})
        elif tag == 0x04:                          # город захвачен
            new_owner, town_idx, old_owner = struct.unpack_from("<BIB",
                                                                raw, pos + 1)
            caps.append((new_owner, town_idx, old_owner))
        pos += size
    return moves, caps


def _object_contents(type_id, subtype, state, bank_records, uni_records):
    """Содержимое важного объекта по стейту его клетки-входа.

    Число берётся из хвоста сейва: у банка и утопии — из
    `tail.creature_banks`, у университета — из `tail.universities`, у древа
    знаний — прямо из битов стейта (`cost_type`).
    """
    if state is None:
        return {}
    props = state["props"]
    if type_id in (BANK_OBJECT_TYPE, UTOPIA_OBJECT_TYPE):
        rec_no = object_state_index(props)
        record = (bank_records[rec_no]
                  if rec_no is not None and rec_no < len(bank_records) else None)
        info = bank_contents(type_id, subtype, record)
        if info:
            return {"bank": info, "level": info["level"],
                    "guards": info["guards"], "cleared": info["cleared"],
                    "bank_type": bank_title(type_id, subtype)}
        return {}
    if type_id == UNIVERSITY_OBJECT_TYPE:
        rec_no = object_state_index(props)
        record = (uni_records[rec_no]
                  if rec_no is not None and rec_no < len(uni_records) else None)
        return {"skills": university_skills(record)} if record else {}
    if type_id == TREE_OBJECT_TYPE:
        cost = (props >> STATE_INDEX_SHIFT) & TREE_COST_MASK
        return {"tree_cost_code": cost,
                "tree_cost": TREE_COSTS.get(cost, "?")}
    return {}


def extract_day(path):
    """Всё, что нужно кадру, из одного сейва (сырые байты дальше не держим)."""
    res = gm1map.parse_save(path)
    raw = res["raw"]
    w = res["map_size"]
    levels = res["levels"]
    op = res["object_properties"]

    heroes = []
    for h in res["heroes"]["list"]:
        # `on_map` = координаты настоящие, но у побеждённого героя они остаются
        # на месте гибели, а владелец становится 0xFF. Такой герой на карте не
        # стоит (он в таверне/пуле), поэтому фильтруем ещё и по владельцу:
        # иначе с дня смерти и до конца партии висит серый кружок.
        if not h["on_map"] or not (0 <= h["owner"] < gm1map.PLAYER_COUNT):
            continue
        stacks = [{"creature": s["creature"],
                   "name": creature_name(s["creature"]),
                   "count": s["count"]} for s in h["army_filled"]]
        army = sum(s["count"] for s in stacks)
        prim = list(h["primary_skills"])         # attack, defence, power, knowledge
        worn = [{"slot": a["slot"], "slot_name": ARTIFACT_SLOTS[a["slot"]],
                 "artifact": a["artifact"], "sub": a["sub"],
                 "name": artifact_name(a["artifact"], a["sub"])}
                for a in h["artifacts"] if a["slot"] in ARTIFACT_SLOTS]
        # машины и книга заклинаний (слоты 13–17): артефактами не считаются,
        # но в окне героя у них свои места — рисуем их в нижнем ряду куклы
        machines = [{"slot": a["slot"],
                     "slot_name": MACHINE_SLOTS.get(a["slot"], tr("машина")),
                     "artifact": a["artifact"], "sub": a["sub"],
                     "name": artifact_name(a["artifact"], a["sub"])}
                    for a in h["artifacts"] if a["slot"] in MACHINE_SLOTS]
        backpack = [{"artifact": a["artifact"], "sub": a["sub"],
                     "name": artifact_name(a["artifact"], a["sub"])}
                    for a in h["backpack"]]
        skills = [{"id": s["id"], "name": skill_name(s["id"]),
                   "level": (SKILL_LEVELS[s["level"] - 1]
                             if 1 <= s["level"] <= 3 else "?")}
                  for s in h["skills"]]
        spells = [spell_name(sid) for sid in h["spells_learned"]]
        spellbook = sorted(set(h["spells_learned"]) | set(h["spells_available"]))
        heroes.append({"slot": h["slot"], "hero_id": h["hero_id"],
                       "owner": h["owner"], "x": h["x"], "y": h["y"],
                       "z": h["z"], "level": h["level"], "army": army,
                       "army_stacks": stacks,
                       "strength": hero_strength(stacks, prim[0], prim[1]),
                       "artifacts": worn, "backpack": backpack,
                       "machines": machines, "locked_slots": h["locked_slots"],
                       "artifacts_total": len(worn) + len(backpack),
                       "skills": skills, "spells": spells, "spellbook_ids": spellbook,
                       "prim": prim, "power": sum(prim),
                       "experience": h.get("experience"),
                       "mana": h.get("spell_points"),
                       "hero_class": h.get("hero_class"),
                       "name": h["name"]})

    players = []
    for i in range(gm1map.PLAYER_COUNT):
        off = res["players"]["offset"] + i * res["players"]["size"]
        players.append({
            "color": raw[off],
            "resources": list(struct.unpack_from("<7i", raw, off + 98)),
            "num_towns": raw[off + 24],
        })

    moves, caps = _moves_from_state(raw, res["tail"]["state"])
    # Уровень героя на момент хода: событие `move` z не хранит, а стрелка
    # рисуется только на своём уровне (см. `_draw_map`). Берём z из записей
    # героев — в том числе погибших/уволенных за этот ход, у них координаты
    # ещё настоящие (`on_map`), — без героя считаем поверхность (0).
    hero_z = {h["hero_id"]: h["z"] for h in res["heroes"]["list"]
              if h["on_map"]}
    for mv in moves:
        mv["z"] = hero_z.get(mv.get("hero"), 0)

    # имя дефа города и жилища — из списка объектов (у города сдвиг +2 по x)
    tpl_all_names = res["templates"]["names"]
    tpl_all_types = res["templates"]["types"]
    town_defs = {(o["z"], o["x"], o["y"]): tpl_all_names[o["def"]]
                 for o in res["objects"]["list"]
                 if tpl_all_types[o["def"]] == TOWN_OBJECT}
    dwell_defs = {(o["z"], o["x"], o["y"]): tpl_all_names[o["def"]]
                  for o in res["objects"]["list"]
                  if tpl_all_types[o["def"]] in DWELLING_OBJECTS}

    dwelling_rows = []
    for d in op["dwellings"]["entries"]:
        cid, cname, clevel = dwelling_creature(d)
        # Клетка записи жилища — та, куда встаёт герой; объект с дефом стоит
        # на ней же или на клетку правее (как у монстров, SAVE_FORMAT.md
        # §6.1): 94 из 107 совпадают точно, остальные — через клетку.
        def_name, def_x = None, d["x"]
        for dx in (0, 1, -1):
            found = dwell_defs.get((d["z"], d["x"] + dx, d["y"]))
            if found:
                def_name, def_x = found, d["x"] + dx
                break
        dwelling_rows.append({"owner": d["owner"], "x": d["x"], "y": d["y"],
                              "z": d["z"], "creature": cid,
                              "creature_name": cname,
                              "creature_level": clevel,
                              # сколько существ ждёт найма: в записи жилища
                              # лежат четыре счётчика по типам существ, для
                              # обычного жилища заполнен первый (на 1-м дне
                              # карты 2 ганслингера, 1 дредноут). Растёт
                              # каждую неделю, как в игре.
                              "available": (d.get("creature_counts") or [0])[0],
                              "sprite": def_name, "sprite_x": def_x})

    # Захваченные жилища на карте дают +1 к приросту в неделю за каждое
    # жилище того же существа — по игроку, фракции и уровню.
    ext_by_owner = {}
    for d in dwelling_rows:
        cid = d["creature"]
        info = creature_table().get(cid) or {}
        if d["owner"] == 0xFF or not info.get("town") or not info.get("level"):
            continue
        key = (d["owner"], info["town"], info["level"])
        ext_by_owner[key] = ext_by_owner.get(key, 0) + 1

    town_hero_names = {h["hero_id"]: h["name"] for h in heroes}
    town_rows = []
    for t in res["towns"]["list"]:
        garrison = [{"creature": s["creature"],
                     "name": creature_name(s["creature"]),
                     "count": s["count"]} for s in t.get("garrison") or ()]
        faction = town_faction(t["type"])
        ext = {key[1:]: value for key, value in ext_by_owner.items()
               if key[0] == t["owner"]}
        town_rows.append({"owner": t["owner"], "type": t["type"],
                          "x": t["x"], "y": t["y"], "z": t["z"],
                          "name": t["name"],
                          "faction": faction,
                          "sprite": town_defs.get((t["z"], t["x"] + TOWN_DEF_DX,
                                                   t["y"])),
                          "buildings": list(t.get("buildings") or ()),
                          "buildings_names": [building_name(b) for b in
                                              t.get("buildings") or ()],
                          "buildings_count": t.get("buildings_count", 0),
                          "available": list(t.get("available") or ()),
                          "dwelling_rows": town_dwelling_rows(t, ext),
                          "garrison": garrison,
                          "garrisoned_hero": t["garrisoned_hero"],
                          "visiting_hero": t["visiting_hero"],
                          "garrisoned_hero_name": town_hero_names.get(t["garrisoned_hero"]),
                          "visiting_hero_name": town_hero_names.get(t["visiting_hero"]),
                          "built_this_turn": t["built_this_turn"],
                          "guild_spells": t["guild_spells"],
                          "garrison_ai": army_ai(garrison)})

    mine_rows = []
    for m in op["mines"]["entries"]:
        guards = [{"creature": s["creature"],
                   "name": creature_name(s["creature"]),
                   "count": s["count"]} for s in m["guards"]["stacks"]]
        mine_rows.append({"owner": m["owner"], "type": m["type"],
                          "resource": MINE_RESOURCES.get(m["type"]),
                          "abandoned": bool(m.get("abandoned")),
                          "x": m["x"], "y": m["y"], "z": m["z"],
                          "guards": guards, "guards_ai": army_ai(guards)})

    # Артефакты и монстры на карте: только те, что ещё стоят — индекс объекта
    # встречается в записях отрисовки Tile (gm1map.tile_objects). Так за партию
    # пропадают подобранные артефакты и убитые монстры.
    snap = gm1map.tile_objects(res)
    present = set(snap["present"])
    tpl_types = res["templates"]["types"]
    tpl_subs = res["templates"]["subtypes"]
    # Размер отряда в HotA лежит не в клетке, а в 33-байтных записях журнала
    # хода (`state.monsters`, +0 u32 количество). Записи идут в том же
    # порядке, что и объекты типа 54 в списке objects; проверено: все 258
    # записей с count 0 — это отсутствующие на карте монстры.
    records = res["tail"]["state"]["monsters"]["entries"]
    monster_idx = [i for i, o in enumerate(res["objects"]["list"])
                   if tpl_types[o["def"]] == 54]
    counts = {}
    if len(records) == len(monster_idx):
        for idx, rec in zip(monster_idx, records):
            counts[idx] = struct.unpack_from("<I", bytes(rec), 0)[0]
    # Переходы узнаём по классу объекта, а сокровищницы, утопии и «качалки»
    # — по имени дефа из списка объектов, ключу в `object_sprites.json`;
    # тип и подтип — для содержимого: у банков, университетов и древа знаний
    # оно лежит в хвосте сейва, а номер записи — в стейте клетки-входа
    # (`gm1map.object_states`).
    states = gm1map.object_states(res)
    bank_records = res["tail"]["creature_banks"]["entries"]
    uni_records = res["tail"]["universities"]["entries"]
    object_rows = []
    for idx, o in enumerate(res["objects"]["list"]):
        if idx not in present:
            continue
        typ = tpl_types[o["def"]]
        portal_name = PORTAL_NAMES.get(typ)
        if portal_name is not None:
            # Клетка входа служит центром спрайта и обзорной метки.
            x, y = o["x"], o["y"]
            state = states.get(idx)
            if state is not None and state["class"] == typ:
                y, x = divmod(state["tile"] % (w * w), w)
            elif typ == SUBTERRANEAN_GATE:
                x -= 1
            object_rows.append({"x": x, "y": y, "z": o["z"], "idx": idx,
                                "name": portal_name, "kind": "portal",
                                "def": tpl_all_names[o["def"]],
                                "type": typ})
            continue
        info = object_info(tpl_all_names[o["def"]])
        if info is None:
            continue
        row = {"x": o["x"], "y": o["y"], "z": o["z"], "idx": idx,
               "def": info["def"], "name": info["ru"],
               "name_en": info["en"], "kind": info["kind"]}
        row.update(_object_contents(typ, tpl_subs[o["def"]], states.get(idx),
                                   bank_records, uni_records))
        object_rows.append(row)

    artifact_rows, monster_rows = [], []
    for idx, o in enumerate(res["objects"]["list"]):
        if idx not in present:
            continue
        typ, sub = tpl_types[o["def"]], tpl_subs[o["def"]]
        if typ == ARTIFACT_OBJECT:
            artifact_rows.append({"x": o["x"], "y": o["y"], "z": o["z"],
                                  "artifact": sub,
                                  "name": artifact_name(sub)})
        elif typ in MONSTER_LEVELS:
            if typ == 54:
                count = counts.get(idx, 0)
            else:
                # у случайных монстров своих записей в журнале нет, а поле
                # клетки количество не хранит — размер неизвестен
                count = 0
            cid = sub if sub < 0x80000000 else -1
            name = creature_name(cid) if cid >= 0 else tr("случайные монстры")
            level = MONSTER_LEVELS[typ] or creature_level(cid)
            # клетка отряда: в списке объектов x записан на клетку правее
            # настоящей (gm1map.object_tile, SAVE_FORMAT.md §6.1) — рисовать
            # и подсвечивать надо ту клетку, где отряд стоит в игре
            mx, my = gm1map.object_tile(typ, o["x"], o["y"])
            # Мощь отряда — AI value существа × количество: та же цифра, что
            # игра показывает у бродячих монстров (по ней решается, нападать
            # ли). У случайных монстров количество неизвестно (0) — None.
            power = (int(round(army_ai([{"name": name, "count": count}])))
                     if count else None)
            monster_rows.append({"x": mx, "y": my, "z": o["z"],
                                 "creature": cid, "name": name,
                                 "level": level, "count": count,
                                 "power": power})

    grail = gm1map.buried_grail(res)
    if grail is not None:
        x, y, z = grail
        grail = {"x": x, "y": y, "z": z,
                 "artifact": GRAIL_ARTIFACT, "name": tr("Грааль")}

    day = {
        "file": path,
        "stem": os.path.splitext(os.path.basename(path))[0],
        "suffix": os.path.splitext(os.path.basename(path))[1].upper(),
        "turn": res["turn"]["number"],
        "date": (res["turn"]["month"], res["turn"]["week"], res["turn"]["day"]),
        "map_size": w,
        "levels": levels,
        "terrain": res["terrain"],
        "roads": _road_cells(res),
        # непроходимые клетки из самого сейва (Tile+7, бит 0) — слой препятствий
        "blocked": gm1map.tiles_blocked(res),
        "towns": town_rows,
        "mines": mine_rows,
        "artifacts": artifact_rows,
        "grail": grail,
        "monsters": monster_rows,
        "objects": object_rows,
        "dwellings": dwelling_rows,
        "heroes": heroes,
        "players": players,
        "moves": moves,
        "captures": caps,
        "map_name": (res["map_settings"].get("name") or "").split("\x02")[-1],
    }
    # статистика по игрокам для графиков
    towns_per = [0] * gm1map.PLAYER_COUNT
    for t in day["towns"]:
        if 0 <= t["owner"] < gm1map.PLAYER_COUNT:
            towns_per[t["owner"]] += 1
    army_per = [0] * gm1map.PLAYER_COUNT
    for h in heroes:
        if 0 <= h["owner"] < gm1map.PLAYER_COUNT:
            army_per[h["owner"]] += h["army"]
    # сила армии цвета: AI value армий героев (с множителями атаки/защиты)
    # плюс гарнизоны городов и шахт без множителей — как в отчёте h3parser
    army_power_per = [0] * gm1map.PLAYER_COUNT
    for h in heroes:
        if 0 <= h["owner"] < gm1map.PLAYER_COUNT:
            army_power_per[h["owner"]] += h["strength"]
    for t in day["towns"]:
        if 0 <= t["owner"] < gm1map.PLAYER_COUNT:
            army_power_per[t["owner"]] += t["garrison_ai"]
    for m in day["mines"]:
        if 0 <= m["owner"] < gm1map.PLAYER_COUNT:
            army_power_per[m["owner"]] += m["guards_ai"]
    # мощь героев: сумма первичных статов (A+D+P+K) по живым героям игрока
    power_per = [0] * gm1map.PLAYER_COUNT
    for h in heroes:
        if 0 <= h["owner"] < gm1map.PLAYER_COUNT:
            power_per[h["owner"]] += h["power"]
    day["towns_per"] = towns_per
    day["army_per"] = army_per
    day["army_power_per"] = army_power_per
    day["power_per"] = power_per
    # ресурсы по цветам — вместо прежних счётчиков «города / шахты / герои»:
    # список из 8 списков в порядке RESOURCES (дерево … золото)
    day["res_per"] = [list(p["resources"]) for p in players]
    day["gold_per"] = [p["resources"][6] for p in players]
    return day


def _fill_bank_levels(days):
    """Подставить уровень уже разграбленным банкам по прежним дням.

    Уровень виден только по охране, а разграбленный банк теряет её: в записи
    `creature_banks` все количества обнуляются. Поэтому идём по дням по
    порядку: что было видно раньше, запоминаем и подставляем в следующие дни.
    """
    known = {}
    for day in days:
        for obj in day.get("objects") or ():
            if obj.get("kind") not in ("bank", "utopia"):
                continue
            key = (obj["x"], obj["y"], obj["z"])
            level = obj.get("level")
            if level is None and key in known:
                obj["level"] = known[key]
                if isinstance(obj.get("bank"), dict):
                    obj["bank"]["level"] = known[key]
            elif level is not None:
                known[key] = level


# ---------------------------------------------------------------------------
# 2. Рендер кадра
# ---------------------------------------------------------------------------
class Anim:
    def __init__(self, days, scale=4, level="both", player=None, fps=6,
                 title=None, panel_w=None, speed=gm1timeline.SPEED_DEFAULT,
                 hold=gm1timeline.HOLD_SEC, show=None, view_factor=1.0):
        self.days = days
        self._grail_history = []
        last_grail = None
        for day in days:
            last_grail = day.get("grail") or last_grail
            self._grail_history.append(last_grail)
        _fill_bank_levels(days)
        self.scale = scale
        # Во сколько раз готовый кадр уменьшается при показе. Окно-плеер
        # подбирает масштаб «крупнее, но со сжатием»: карта 108×108 может
        # рисоваться 10 px на клетку и показываться 8.6 — и тогда спрайты
        # в четыре клетки — это каша, а не карта (см. `Anim.small`).
        self.view_factor = float(view_factor)
        self.fps = fps
        self.speed = speed                  # клеток в секунду (темп анимации)
        self.hold = hold                    # пауза на итоговом кадре дня
        self._plans = {}                    # номер дня -> план перехода (gm1timeline)
        self._ghost_cache = {}              # номер дня -> что исчезло в этот день
        self._sprites = {}                  # значок объекта -> готовый RGBA-спрайт
        self.level_opt = level
        # `player` больше ни на что не влияет: туман войны из кадра убран,
        # аргумент остался только чтобы не ломать старые вызовы
        self.player = player
        # Слои: препятствия и маркеры; по умолчанию включены все (--show /
        # клавиши a, m, o). Препятствия — часть подложки, поэтому их
        # включение попадает в ключ кеша террейна (см. `_terrain_image`).
        self.show = set(show if show is not None
                        else LAYERS_DEFAULT)
        self.title = title or (days[0]["map_name"] or "HoMM3")
        self.w = days[0]["map_size"]
        self.levels = days[0]["levels"]
        self.shown = self._levels_to_show()
        # террейн в масштабе кадра — прогреваем сразу, чтобы первый кадр не
        # платил за разбор клеток; в масштабе зума он дорисуется по запросу
        self.base = {lvl: self._terrain_image(lvl) for lvl in self.shown}
        # иконки шахт нужны в каждом кадре — грузим сразу, чтобы первый кадр
        # не платил за открытие семи PNG
        icon_r = max(2, int(round(scale * 1.15)))
        for res in MINE_RESOURCES.values():
            resource_icon(res, max(4, int(icon_r * 1.7)))
        # ширина панели: по умолчанию от масштаба карты, но её содержимое
        # (дата 24 px, счётчики, три графика) требует ~430 px — иначе дата
        # обрезается, а графики наезжают на счётчики (интерактивное окно
        # подбирает масштаб под размер окна и передаёт panel_w явно)
        self.panel_w = panel_w or min(560, max(340, int(self.w * scale * 0.55)))
        self.header_h = 76
        self.map_w = self.w * scale * len(self.shown)
        self.map_h = self.w * scale
        self.width = self.map_w + self.panel_w
        self.height = self.map_h + self.header_h
        self.width += self.width % 2
        self.height += self.height % 2
        # размеры шрифтов — от размера панели, а не от масштаба карты
        self.font_big = _font(24, "semibold")     # заголовок карты и дата
        self.font = _font(16)
        self.font_small = _font(12)
        # иконки линии ресурсов в панели — те же семь, что у шахт на карте;
        # греем сразу, чтобы первый кадр не открывал семь PNG
        for name in RESOURCES:
            resource_icon(name, max(10, self.font_small.size + 1))
        # геометрия графиков последнего отрисованного кадра: окно-плеер по ней
        # находит точку под курсором и показывает её значение
        self.charts = []

    def _levels_to_show(self):
        if self.levels == 1:
            return [0]
        if self.level_opt == "both":
            return [0, 1]
        return [int(self.level_opt)]

    def display_scale(self, zoom=1.0):
        """Пикселей на клетку, с каким карта рисуется при этом зуме.

        При зуме окно просит карту заново (`map_view`) с масштабом
        `scale * zoom`, а не растягивает кадр. По этому же масштабу считаются
        горячие зоны: иначе на приближенной карте подсветка встаёт по форме
        мелкого значка, а не по спрайту под курсором.
        """
        return max(1, int(round(self.scale * max(1.0, float(zoom)))))

    def small(self, s):
        """Мелкий ли масштаб вида: клетка на экране меньше `VW_ICON_MAX_S` px.

        `s` — пикселей на клетку в самом кадре (или в куске карты в масштабе
        зума). Смотреть надо не на него, а на то, что видит человек: кадр
        показывается с коэффициентом `view_factor`, и при масштабе 10 в окне
        на клетку приходится 8.6 px — спрайт жилища в 5×4 клетки закрывает
        пол-экрана. По этой же проверке окно строит горячие зоны, иначе
        попадание и картинка раз’едутся.
        """
        return small_scale(s * self.view_factor)

    def _terrain_image(self, lvl, scale=None, *, roads=True):
        """Террейн уровня, растянутый на `scale` пикселей на клетку.

        Кешируется по уровню, масштабу, видимости препятствий и дорог. Окно
        просит террейн в масштабе зума каждый раз, а разбор клеток — одна и та
        же работа. Флаг препятствий в ключе потому, что они запекаются в ту же
        картинку (клавиша `o` в окне должна перерисовывать подложку).
        """
        scale = self.scale if scale is None else scale
        obstacles = "obstacles" in self.show
        cache = getattr(self, "_terrain", None)
        if cache is None:
            cache = self._terrain = {}
        key = (lvl, scale, obstacles, roads)
        if key in cache:
            return cache[key]
        w = self.w
        per = w * w
        cells = self.days[0]["terrain"][lvl * per:(lvl + 1) * per]
        buf = bytearray()
        for v in cells:
            buf.extend(TERRAIN_COLORS.get(v, (255, 0, 255)))
        img = Image.frombytes("RGB", (w, w), bytes(buf))
        if obstacles:
            img = blocked_overlay(img, self.days[0].get("blocked"), lvl)
        img = img.resize((w * scale, w * scale), Image.NEAREST)
        if roads:
            self._draw_level_roads(img, lvl, scale, 0, 0, w, w)
        if len(cache) > 8:                 # зум 1..8 плюс два вида — хватает
            cache.clear()
        cache[key] = img
        return img

    def _terrain_crop(self, lvl, scale, x0, y0, cols, rows):
        """Кусок террейна `cols`×`rows` в масштабе `scale` (px на клетку).

        Сначала вырезаем клетки из карты в масштабе 1, потом растягиваем
        вырезку. Растягивать террейн целиком в масштабе зума нельзя: на
        восьмикратном зуме при масштабе кадра 8 это 108·64 = 6912 пикселей
        в сторону — сотни мегабайт на уровень и секунды работы, а видно всё
        равно кусок. Пиксели те же, что у `resize` целой карты: масштаб
        целый, а границы вырезки кратны клетке (это проверяет тест «кусок
        карты в масштабе кадра = кадр пиксель в пиксель»).
        """
        base = self._terrain_image(lvl, 1, roads=False)
        x0, y0 = int(x0), int(y0)
        crop = base.crop((x0, y0, x0 + cols, y0 + rows))   # за картой — чёрное
        img = crop.resize((cols * scale, rows * scale), Image.NEAREST)
        self._draw_level_roads(img, lvl, scale, x0, y0, cols, rows)
        return img

    def _draw_level_roads(self, img, lvl, scale, x0, y0, cols, rows):
        roads = self.days[0].get("roads")
        if roads:
            _draw_roads(img, roads[lvl], scale, x0, y0, cols, rows)

    # --- значки карты как спрайты ------------------------------------------
    def _sprite(self, key, size, paint):
        """Готовый значок: рисуется один раз и дальше только вставляется.

        Центр значка — в середине спрайта, а сам спрайт на 1 px больше радиуса
        с каждой стороны: толстая обводка (line width=2) вылезает за вершину
        ромба, и без запаса она обрезалась бы. Вставка в кадр с координатой
        `px()` даёт те же пиксели, что и прежняя отрисовка прямо в кадр, —
        это проверяется сравнением кадров с эталонными в тестах. Прозрачные
        пиксели спрайта кадр не меняют.
        """
        spr = self._sprites.get(key)
        if spr is not None:
            return spr
        spr = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        paint(spr, ImageDraw.Draw(spr), size // 2)
        # запас с большим излишком: у городов ключ включает число зданий,
        # у героев — уровень, и на большой партии разных значков набегает
        # несколько сотен. Если чистить кеш на каждом кадре, спрайты будут
        # перерисовываться постоянно и вся выгода пропадёт.
        if len(self._sprites) > 2000:
            self._sprites.clear()
        self._sprites[key] = spr
        return spr

    def _paint_mine(self, r, owner):
        """Кружок шахты: тёмная подложка и обводка владельца (иконка — сверху).

        Мелко (r < MARKER_MIN_R) — иконка не читается, остаётся цветная точка.
        """
        color = player_color(owner)

        def paint(img, draw, c):
            box = [c - r, c - r, c + r, c + r]
            if r >= MARKER_MIN_R:
                draw.ellipse(box, fill=DARK_MARKER, outline=(10, 10, 10))
                draw.ellipse(box, outline=color, width=2)
            else:
                draw.ellipse(box, fill=color, outline=(10, 10, 10))
        return paint

    def _paint_dwelling(self, r, owner, level):
        """Ромб жилища: цвет владельца обводкой, внутри — уровень существа."""
        color = player_color(owner)

        def paint(img, draw, c):
            points = [(c, c - r), (c + r, c), (c, c + r), (c - r, c)]
            if r >= MARKER_MIN_R:
                draw.polygon(points, fill=DARK_MARKER, outline=color)
                draw.line(points + [points[0]], fill=color, width=2)
                if level:
                    font = _font(max(8, int(r * 1.4)))
                    draw.text((c, c), str(level), fill=TEXT, font=font,
                              anchor="mm")
            else:
                # мелко: рамка в 2 px съедала середину, оставались точки —
                # рисуем сплошной ромб цвета владельца с тёмной обводкой
                draw.polygon(points, fill=color, outline=(10, 10, 10))
        return paint

    def _paint_object(self, r):
        """Значок важного объекта на мелком масштабе: тёмный ромб с золотом.

        Спрайт сокровищницы или «качалки» — 196×141 при клетке 32, то есть
        шесть на четыре клетки: на 6–9 px на клетку они закрывают карту
        целиком. На мелком масштабе остаётся метка «здесь что-то есть»; что
        именно — в подсказке под курсором. Золотой рант отличает её и от
        жилища (ромб цвета владельца), и от артефакта (звезда без фона).
        """
        def paint(img, draw, c):
            # пустой (не залитый) ромб: на мелком масштабе залитый значок
            # читался золотым пятном и спорил с ромбом жилища и звездой
            # артефакта — а это просто «здесь стоит объект»
            points = [(c, c - r), (c + r, c), (c, c + r), (c - r, c)]
            draw.polygon(points, outline=ARTIFACT_FILL,
                         width=2 if r >= MARKER_MIN_R else 1)
        return paint

    def _paint_portal(self, r, gate):
        """Силуэт арки для врат, кольцо для монолита."""
        width = max(1, r // 3)
        color = (235, 187, 111) if gate else (126, 212, 245)

        def paint(img, draw, c):
            box = (c - r, c - r, c + r, c + r)
            if gate:
                draw.rounded_rectangle(box, radius=r, fill=DARK_MARKER)
                draw.arc(box, 180, 360, fill=color, width=width)
                draw.line((c - r, c, c - r, c + r), fill=color, width=width)
                draw.line((c + r, c, c + r, c + r), fill=color, width=width)
            else:
                draw.ellipse(box, fill=DARK_MARKER, outline=color, width=width)
        return paint

    def _paint_town(self, s, owner, built):
        """Город: квадрат 3×3 клетки цветом владельца и число зданий."""
        def paint(img, draw, c):
            edge = 3 * s - 1
            draw.rectangle([0, 0, edge, edge], fill=player_color(owner),
                           outline=(20, 20, 20), width=max(1, s // 3))
            if built and s >= MARKER_MIN_R:
                font = _font(max(8, int(s * 1.3)))
                draw.text((3 * s / 2, 3 * s / 2), str(built),
                          fill=(255, 255, 255), font=font, anchor="mm",
                          stroke_width=1, stroke_fill=(20, 20, 20))
        return paint

    def _paint_hero(self, r, owner, level, s):
        """Герой: кружок игрока с белой обводкой и уровнем внутри."""
        def paint(img, draw, c):
            draw.ellipse([c - r, c - r, c + r, c + r],
                         fill=player_color(owner),
                         outline=(255, 255, 255), width=max(1, s // 3))
            if r >= MARKER_MIN_R + 1:          # мелко цифра не влезает
                font = _font(max(7, int(r * 1.15)))
                draw.text((c, c), str(level), fill=(255, 255, 255), font=font,
                          anchor="mm", stroke_width=1,
                          stroke_fill=(20, 20, 20))
        return paint

    @staticmethod
    def _paste_count(frame, right, bottom, count, s):
        """Число существ под спрайтом: мелко, белым с чёрной обводкой.

        В игре количество написано под существом мелким шрифтом — на 46×60
        спрайте это ~9 px при клетке 32. `right`, `bottom` — правый нижний
        угол спрайта: число выравнивается по нему вправо и уходит вниз,
        в следующую строку клеток, чтобы не закрывать само существо.
        Цвет — белый с тёмной обводкой: читается и на снегу, и в лаве.
        """
        if not count:
            return
        # В игре цифра почти в половину клетки (в кадре с вики при клетке 32
        # число занимает ~17 px), поэтому размер — 0.5 клетки, но не мельче
        # 8 px: меньше уже не читается.
        size = max(8, int(round(s * 0.5)))
        img = glyph(str(int(count)), size, fill=(255, 255, 255),
                    stroke_fill=(10, 10, 10))
        frame.paste(img, (right - img.width, bottom + 2), img)

    def ghosts(self, day_no):
        """Что исчезло в этот день: вчерашние артефакты и монстры.

        Собранный артефакт и побеждённый монстр в новом дне уже не
        стоят на карте, но в первый день после этого их ещё видно —
        полупрозрачными (30 %), чтобы было понятно, что именно забрали
        или кого убили. Сравнение — по клетке и объекту: артефакт
        узнаётся по id, монстр — по id существа.

        Записи берутся из прошлого дня: там настоящие координаты
        того места, где они стояли. Кеш по номеру дня: кадр
        рисуется много раз, а сравнение двух дней — проход по сотням
        записей (на 180×180 это 400 артефактов и 700 монстров).
        """
        if day_no <= 0 or day_no >= len(self.days):
            return {}
        if day_no in self._ghost_cache:
            return self._ghost_cache[day_no]

        def key(item, kind):
            return (item.get("z"), item.get("x"), item.get("y"),
                    item.get("artifact") if kind == "artifacts"
                    else item.get("creature"))

        today, yesterday = self.days[day_no], self.days[day_no - 1]
        out = {}
        for kind in ("artifacts", "monsters"):
            now = {key(a, kind) for a in today.get(kind) or ()}
            out[kind] = [a for a in yesterday.get(kind) or ()
                         if key(a, kind) not in now]
        self._ghost_cache[day_no] = out
        return out

    # --- раскладка объектов карты -------------------------------------------
    def places(self, scene, lvl, day_no, s, ox, oy):
        """Что и где рисуется на уровне: спрайты, значки и их довески.

        Список кормит и кадр (`_draw_map` только кладёт значки на места), и
        горячие зоны окна (`gm1gui` берёт по нему силуэты). Раньше окно
        повторяло геометрию кадра своими формулами, и они раз’езжались:
        подсветка вставала по форме запасного значка, а не по самому спрайту.

        Элемент списка:

          * `kind` — `artifact`, `monster`, `mine`, `object`, `dwelling`,
            `town`, `hero`;
          * `data` — запись дня (`m`, `d`, `t`, `h`), из неё строятся
            подсказки;
          * `spr` — готовая картинка значка (RGBA) или None, если объекта на
            этом уровне или в этом слое не видно;
          * `pos` — (x, y) левого верхнего угла в координатах кадра;
          * `count` — (right, bottom, число) под спрайтом отряда;
          * `bar` — (x0, y0, x1, y1, цвет) полоска владельца под героем;
          * `flag` — (x, y, владелец) — куда пририсовать флаг над древком
            героя (у городов, жилищ и шахт флаг заливается прямо на спрайте
            и в список не попадает).
        """
        w = self.w
        per = w * w
        terrain_cells = self.days[0]["terrain"]
        small = self.small(s)
        icon_size = max(12, int(round(1.6 * s)))
        k_map = s / float(MAP_TILE)
        out = []

        def cell(v):
            """Клетка → пиксель: целые координаты как раньше, дробные
            (плывущий кружок героя) округляются до пикселя."""
            return int(round(v * s)) + s // 2

        def px(x, y):
            return (ox + cell(x), oy + cell(y))

        def add(kind, data, spr, pos, **extra):
            item = {"kind": kind, "data": data, "spr": spr, "pos": pos}
            item.update(extra)
            out.append(item)
            return item

        def top_left(spr, cx, cy):
            """Угол вставки: низ спрайта — низ клетки, центр — центр клетки.

            Так рисуются все спрайты карты (существа, артефакты, шахты,
            жилища, города, герои) и значки, которые тоже «стоят» на клетке.
            """
            return (cx - spr.width // 2, cy + s // 2 - spr.height)

        def centered(spr, cx, cy):
            return (cx - spr.width // 2, cy - spr.height // 2)

        # Артефакты и отряды — под стратегическими объектами. Первыми идут
        # вчерашние: того, что собрали или убили в этот день, на карте уже
        # нет, но весь день, пока оно только исчезло, оно видно
        # полупрозрачным (см. `ghosts`).
        ghosts = self.ghosts(day_no)

        def artifact_sprite(a, ghost):
            """Картинка артефакта и её угол: иконка инвентаря или звезда."""
            cx, cy = px(a["x"], a["y"])
            r = marker_radius("artifact", s, small)
            # иконка 1:1 к пикселям карты (как в игре), NEAREST: она
            # пиксельная и на зуме остаётся чёткой
            icon = (artifact_map_sprite(a.get("artifact"),
                                        s / float(ART_ICON_CELL))
                    if r >= 3 and not small else None)
            if icon is not None:
                pos = centered(icon, cx, cy)
            else:
                icon = self._artifact_mark(icon_size)
                if icon is None:
                    return None, None
                pos = top_left(icon, cx, cy)
            return (ghost_sprite(icon) if ghost else icon), pos

        if "artifacts" in self.show:
            for a in ghosts.get("artifacts") or ():
                if a["z"] != lvl or not 0 <= a["x"] < w or not 0 <= a["y"] < w:
                    continue
                spr, pos = artifact_sprite(a, True)
                add("artifact", a, spr, pos)
            for a in scene["artifacts"]:
                if a["z"] != lvl or not 0 <= a["x"] < w or not 0 <= a["y"] < w:
                    continue
                spr, pos = artifact_sprite(a, False)
                add("artifact", a, spr, pos)
            # После раскопки сохраняем полупрозрачную метку прежнего места.
            buried = scene.get("grail")
            grail = buried or self._grail_history[day_no]
            if grail is not None and grail["z"] == lvl:
                cx, cy = px(grail["x"], grail["y"])
                spr = artifact_icon(grail["artifact"], max(12, s), crisp=True)
                if spr is None:
                    spr = self._artifact_mark(icon_size)
                if buried is None:
                    spr = ghost_sprite(spr)
                add("artifact", grail, spr, centered(spr, cx, cy))

        if "monsters" in self.show:
            for a in ghosts.get("monsters") or ():
                if (a["z"] != lvl or not 0 <= a["x"] < w
                        or not 0 <= a["y"] < w):
                    continue
                spr, pos, extra = self._monster_place(a, s, small, True,
                                                      px, top_left, centered)
                add("monster", a, spr, pos, **extra)
            for a in scene["monsters"]:
                if (a["z"] != lvl or not 0 <= a["x"] < w
                        or not 0 <= a["y"] < w):
                    continue
                spr, pos, extra = self._monster_place(a, s, small, False,
                                                      px, top_left, centered)
                add("monster", a, spr, pos, **extra)

        # Переходы, сокровищницы, утопии и качалки входят в слой объектов.
        objects = (scene.get("objects") or ()) if "objects" in self.show else ()
        for o in objects:
            if o["z"] != lvl or not 0 <= o["x"] < w or not 0 <= o["y"] < w:
                continue
            cx, cy = px(o["x"], o["y"])
            spr = None if small else object_map_sprite(o.get("def"), k_map)
            if spr is not None:
                add("object", o, spr, top_left(spr, cx, cy))
                continue
            if o["kind"] == "portal":
                r = max(2, int(round(s * 0.65)))
                gate = o["type"] == SUBTERRANEAN_GATE
                mark = self._sprite(("portal", gate, r), 2 * r + 3,
                                    self._paint_portal(r, gate))
                add("object", o, mark, centered(mark, cx, cy))
                continue
            if not small:
                continue
            r = marker_radius("object", s, small)
            mark = self._sprite(("object", r), 2 * r + 3, self._paint_object(r))
            add("object", o, mark, (cx - r - 1, cy - r - 1))

        for m in scene["mines"]:
            if m["z"] != lvl or m["x"] >= w or m["y"] >= w:
                continue
            cx, cy = px(m["x"], m["y"])
            r = marker_radius("mine", s, small)
            # террейн клетки нужен шахтам: в игре они нарисованы по-разному
            # на снегу, в лаве, в пустоши, а в сейве от шахты только ресурс
            terrain = gm1map.TERRAIN_NAMES.get(
                terrain_cells[lvl * per + m["y"] * w + m["x"]])
            if small:
                icon = vw_icon("mine_%s" % m.get("resource"), m["owner"],
                               icon_size)
                if icon is not None:
                    add("mine", m, icon, centered(icon, cx, cy))
                    continue
            spr = (mine_map_sprite(m.get("resource"), terrain, k_map,
                                   m.get("owner"))
                   if r >= 3 else None)
            if spr is not None:
                add("mine", m, spr, top_left(spr, cx, cy))
                continue
            mark = self._mine_marker(r, m["owner"], m.get("resource"))
            add("mine", m, mark, (cx - r - 1, cy - r - 1))

        for d in scene["dwellings"]:
            if d["z"] != lvl or d["x"] >= w or d["y"] >= w:
                continue
            cx, cy = px(d["x"], d["y"])
            r = marker_radius("dwelling", s, small)
            # Спрайт жилища — по дефу из сейва (`avgpike0.def` и т. п.), низом
            # на клетке.
            # На мелком масштабе спрайт занимает 5×4 клетки и закрывает карту —
            # остаётся ромб с уровнем существа и цветом владельца.
            spr = (None if small
                   else dwelling_map_sprite(d.get("sprite"), k_map,
                                            d.get("owner")))
            if spr is not None:
                # спрайт стоит на клетке объекта, а не на клетке-входе
                cx = px(d.get("sprite_x", d["x"]), d["y"])[0]
                add("dwelling", d, spr, top_left(spr, cx, cy))
                continue
            mark = self._sprite(
                ("dwelling", d.get("creature_level"), d["owner"], r), 2 * r + 3,
                self._paint_dwelling(r, d["owner"], d.get("creature_level")))
            add("dwelling", d, mark, (cx - r - 1, cy - r - 1))

        for t in scene["towns"]:
            if t["z"] != lvl or t["x"] >= w or t["y"] >= w:
                continue
            cx, cy = px(t["x"], t["y"])
            # Спрайт города из самого сейва (тот .def, что нарисовала игра):
            # он уже учитывает форт/цитадель/замок. Привязан низом по центру
            # клетки — как в игре, где город занимает 5–6 клеток в ширину,
            # а низ спрайта стоит на клетке города.
            spr = (None if small
                   else town_map_sprite(t.get("sprite"), k_map, t.get("owner")))
            if spr is not None:
                add("town", t, spr, top_left(spr, cx, cy))
                continue
            # мелкий масштаб — флаг владельца из `VwSymbol` (как в игре в
            # «просмотре мира»); без таблицы значков — прежний квадрат 3×3
            # с числом построек
            mark = self._town_mark(t["owner"], icon_size) if small else None
            if mark is not None:
                add("town", t, mark, top_left(mark, cx, cy))
                continue
            spr = self._sprite(
                ("town", t["owner"], t.get("buildings_count"), s), 3 * s,
                self._paint_town(s, t["owner"], t.get("buildings_count")))
            add("town", t, spr, (ox + (t["x"] - 1) * s, oy + (t["y"] - 1) * s))

        for h in scene["heroes"]:
            if h["z"] != lvl or h["x"] >= w or h["y"] >= w:
                continue
            cx, cy = px(h["x"], h["y"])
            # Спрайт героя (на коне) вместо кружка. Цифры уровня на нём нет —
            # уровень в подсказке и в окне героя; зато под копытами остаётся
            # полоска цвета владельца: по силуэту не понять, чей герой.
            # На мелком масштабе — щит владельца из `VwSymbol`: всадник 51×59
            # при 6–8 px на клетку занимает две клетки.
            spr = None if small else hero_map_sprite(h.get("hero_class"), k_map)
            if spr is not None:
                x0, y0 = top_left(spr, cx, cy)
                extra = {}
                if 0 <= h["owner"] < gm1map.PLAYER_COUNT:
                    bw = max(3, s)
                    bh = max(1, s // 4)
                    extra["bar"] = (cx - bw // 2, cy + s // 2 - bh,
                                    cx + bw // 2 - 1, cy + s // 2 - 1,
                                    player_color(h["owner"]))
                anchor = hero_flag_anchor(h.get("hero_class"))
                if anchor is not None and player_flag(h["owner"]) is not None:
                    extra["flag"] = (x0 + int(round(anchor[0] * k_map)),
                                     y0 + int(round(anchor[1] * k_map)),
                                     h["owner"])
                add("hero", h, spr, (x0, y0), **extra)
                continue
            mark = self._hero_mark(h["owner"], icon_size) if small else None
            if mark is not None:
                add("hero", h, mark, top_left(mark, cx, cy))
                continue
            # мелкий масштаб — маленький кружок, крупный — кружок с запасом
            # под цифру уровня
            r = marker_radius("hero", s, small)
            spr = self._sprite(("hero", h["owner"], h["level"], r), 2 * r + 3,
                               self._paint_hero(r, h["owner"], h["level"], s))
            add("hero", h, spr, (cx - r - 1, cy - r - 1))

        # Порядок отрисовки — по возрастанию низа спрайта: кто ниже на карте,
        # тот рисуется позже и перекрывает верхних, как на карте игры. Сортировка
        # устойчивая, поэтому при равном низе остаётся прежний порядок слоёв
        # (артефакты и отряды → объекты → шахты → жилища → города → герои).
        def bottom(item):
            spr = item.get("spr")
            pos = item.get("pos")
            if spr is None or pos is None:
                return 0
            return pos[1] + spr.height

        out.sort(key=bottom)
        return out

    def _monster_place(self, a, s, small, ghost, px, top_left, centered):
        """Отряд: картинка, угол и довески (число существ).

        Вынесено из `places`, чтобы порядок ветвей читался: спрайт существа —
        на мелком масштабе точка цвета отряда — треугольник с уровнем (если
        существа нет в выгрузке вики).
        """
        cx, cy = px(a["x"], a["y"])
        r = marker_radius("monster", s, small)
        # 1:1 к пикселям карты, как в игре: спрайт 46×60 рисуется в 46×60
        # пикселей карты (при клетке 32)
        icon = (creature_map_sprite(a.get("creature"), s / float(MAP_TILE))
                if r >= 3 and not small else None)
        if icon is not None:
            if ghost:
                return ghost_sprite(icon), top_left(icon, cx, cy), {}
            x0, y0 = top_left(icon, cx, cy)
            # число существ — мелким белым текстом с чёрной обводкой сразу
            # под спрайтом (как в игре); у вчерашнего убитого числа нет
            return icon, (x0, y0), {"count": (x0 + icon.width, y0 + icon.height,
                                              a.get("count"))}
        mark = self._monster_marker(r, s, ghost, small, a.get("level"))
        return mark, (cx - r - 1, cy - r - 1), {}

    @staticmethod
    def _paste_place(frame, draw, item, s):
        """Положить готовый значок из `places` в кадр со всеми довесками."""
        spr = item.get("spr")
        if spr is not None:
            frame.paste(spr, item["pos"], spr)
        if item.get("count"):
            right, bottom, count = item["count"]
            Anim._paste_count(frame, right, bottom, count, s)
        if item.get("bar"):
            x0, y0, x1, y1, color = item["bar"]
            draw.rectangle([x0, y0, x1, y1], fill=color)
        if item.get("flag"):
            ax, ay, owner = item["flag"]
            flag = hero_flag_sprite(owner, s / float(MAP_TILE))
            if flag is not None:
                # спрайт флага зеркалён: полотно слева, древко — две правые
                # колонки. Древко флага ложится на пустое древко героя, верх
                # флага — на верх древка: как в игре, где флаг висит на нём.
                pole = max(1, int(round(FLAG_POLE_W * s / float(MAP_TILE))))
                frame.paste(flag, (ax - flag.width + pole, ay), flag)

    def _artifact_mark(self, size):
        """Значок артефакта, когда иконки инвентаря нет (мелкий масштаб).

        Голубая пятиконечная звезда из полосы `Vwsymbol.png` — тот самый
        значок, которым игра помечает артефакты в «просмотре мира». Если
        таблицы значков нет — прежняя золотая звезда многоугольником.
        """
        icon = vw_mark("star", None, size)
        if icon is not None:
            return icon
        r = max(2, int(round(size * 0.45)))
        key = ("art", r)
        return self._sprite(key, 2 * r + 3, lambda img, dr, c: dr.polygon(
            _star(c, c, r, inner=0.34), fill=ARTIFACT_FILL,
            outline=ARTIFACT_EDGE if r >= 6 else None))

    def _town_mark(self, owner, size):
        """Значок города на мелком масштабе: флаг в цвете владельца.

        Раньше был квадрат 3×3 с числом построек. Флаг из `VwSymbol` — то,
        чем игра рисует города в «просмотре мира»: он вчетверо меньше и не
        закрывает соседние клетки; число построек осталось в подсказке.
        None — если таблицы значков нет: тогда остаётся прежний квадрат.
        """
        return vw_mark("flag", owner, size)

    def _hero_mark(self, owner, size):
        """Значок героя на мелком масштабе: щит в цвете владельца.

        Уровень героя был написан внутри кружка, но на 6–9 px на клетку
        цифра не читалась; теперь она в подсказке, а на карте — щит, как в
        «просмотре мира» (по цвету видно, чей герой). None — если таблицы
        значков нет: тогда остаётся прежний кружок.
        """
        return vw_mark("shield", owner, size)

    def _monster_marker(self, r, s, ghost, small, level):
        """Значок отряда без спрайта: точка на мелком, треугольник на крупном.

        На мелком масштабе — круг диаметром в клетку (`marker_radius`), на
        крупном — прежний треугольник с цифрой уровня.
        """
        if ghost or small:
            alpha = GHOST_ALPHA if ghost else 255
            key = ("ghost-mon" if ghost else "mon", r)
            return self._sprite(key, 2 * r + 3, lambda img, dr, c: dr.ellipse(
                [c - r, c - r, c + r, c + r],
                fill=MONSTER_FILL + (alpha,),
                outline=MONSTER_EDGE + (alpha,)))
        key = ("mon-tri", r, level if r >= MARKER_MIN_R else None)
        return self._sprite(key, 2 * r + 3, self._paint_monster_tri(r, level))

    def _paint_monster_tri(self, r, level):
        """Треугольник отряда с уровнем — для существ, которых нет на вики."""
        def paint(img, draw, c):
            points = [(c, c - r), (c + r, c + r * 0.85),
                      (c - r, c + r * 0.85)]
            draw.polygon(points, fill=MONSTER_FILL, outline=MONSTER_EDGE)
            if r >= MARKER_MIN_R and level:
                digit = glyph(str(level), max(7, int(r * 1.0)))
                img.alpha_composite(digit, (c - digit.width // 2,
                                            c + int(round(r * 0.25))
                                            - digit.height // 2))
        return paint

    def _mine_marker(self, r, owner, resource):
        """Кружок шахты без спрайта: подложка, обводка владельца, иконка.

        Иконка вклеивается в сам значок через `alpha_composite`: у неё
        частичная прозрачность по краям, и при вставке маской она темнела бы
        на тёмной подложке.
        """
        key = ("mine-full", owner, resource, r)
        cached = self._sprites.get(key)
        if cached is not None:
            return cached
        mark = self._sprite(("mine", owner, r), 2 * r + 3,
                            self._paint_mine(r, owner)).copy()
        if r >= MARKER_MIN_R:
            icon = resource_icon(resource, max(4, int(r * 1.7)))
            if icon is not None:
                mark.alpha_composite(icon, (r + 1 - icon.width // 2,
                                            r + 1 - icon.height // 2))
        self._sprites[key] = mark
        return mark

    def _draw_map(self, frame, scene, lvl, ox, day_no, scale=None, oy=None,
                  terrain=True, label=True):
        """Нарисовать уровень `lvl` в картинку `frame`.

        `ox`, `oy` — пиксель `frame`, в который попадает клетка (0,0) уровня
        (по умолчанию — колонка уровня в кадре и строка под шапкой); `scale` —
        пикселей на клетку (по умолчанию `self.scale`); `terrain` — вставлять ли
        террейн (в приближенном виде он уже нарисован снаружи); `label` —
        рисовать ли подпись уровня в шапке (в приближенном виде шапки нет).

        Так один и тот же код рисует и кадр целиком, и видимый кусок карты в
        масштабе зума (см. `map_view`).
        """
        s = self.scale if scale is None else scale
        oy = self.header_h if oy is None else oy
        w = self.w
        # террейн уровня как есть: тумана войны в кадре нет
        if terrain:
            frame.paste(self._terrain_image(lvl, s), (ox, oy))

        draw = ImageDraw.Draw(frame)

        def cell(v):
            """Клетка → пиксель: целые координаты считаются как раньше,
            дробные (плывущий кружок героя) округляются до пикселя."""
            return int(round(v * s)) + s // 2

        def px(x, y):
            return (ox + cell(x), oy + cell(y))

        # Траектории движений за прошлый ход считаются ПЕРВЫМИ: строки, цифры и
        # иконки рисуются поверх, иначе линия зачёркивает содержимое маркера.
        # В анимации список `trails` растёт по мере движения героев.
        arrow_w = 1 if s <= 5 else 2
        dot_r = 1 if s <= 5 else 2
        if day_no > 0:
            # Стрелка — только на своём уровне: `z` у концов отрезка приходит
            # от героя (`gm1timeline`), а события хода его не хранят. Пока
            # уровень не проверялся, на двухуровневой карте путь героя
            # рисовался по обоим уровням сразу.
            for (x1, y1, z1), (x2, y2, z2) in scene.get("trails", ()):
                if z1 != lvl or z2 != lvl:
                    continue
                if x1 >= w or y1 >= w or x2 >= w or y2 >= w:
                    continue
                a = px(x1, y1)
                b = px(x2, y2)
                if a == b:
                    continue
                draw.line([a, b], fill=ARROW, width=arrow_w)
                draw.ellipse([b[0] - dot_r, b[1] - dot_r,
                              b[0] + dot_r, b[1] + dot_r], fill=ARROW)
            for tx, ty, tz in scene.get("flashes", ()):
                if tz != lvl:
                    continue
                cx, cy = px(tx, ty)
                r = max(6, 2 * s)
                draw.ellipse([cx - r, cy - r, cx + r, cy + r],
                             outline=CAPTURE, width=max(2, s // 2))

        # Все объекты уровня — списком из `places`: те же спрайты, позиции и
        # довески, что берёт окно для горячих зон. Раньше окно считало
        # геометрию своими формулами, и рамка подсветки вставала по форме
        # запасного значка, а не по самому спрайту.
        for item in self.places(scene, lvl, day_no, s, ox, oy):
            self._paste_place(frame, draw, item, s)

        if not label:
            return
        title = (tr("уровень 0 (поверхность)") if lvl == 0
                 else tr("уровень 1 (подземелье)")) if len(self.shown) > 1 else tr("карта")
        # подпись — в шапке над своей колонкой, чтобы не закрывать карту
        draw.text((ox + 8, oy - self.font.size - 6), title,
                  fill=DIM_TEXT, font=self.font)

    def map_view(self, scene, lvl, scale, x0, y0, cols, rows, day_no=0):
        """Видимый кусок уровня, нарисованный в масштабе зума (PIL RGB).

        Окно-плеер при зуме больше не растягивает готовый кадр: оно просит у
        этого метода именно то, что видно, и в том масштабе, с каким карта
        показывается на экране. Тогда спрайты и цифры на зуме такие же чёткие,
        как в кадре, а террейн не превращается в квадраты.

        `x0`, `y0`, `cols`, `rows` — прямоугольник в клетках уровня (может
        выходить за карту — там будет чёрное). Верхний левый пиксель картинки
        — это клетка (x0, y0), ровно то же место, где в кадре стоит пиксель
        `x0*scale`, `y0*scale`: рисуем тем же `_draw_map`, сдвинув начало
        координат наружу.
        """
        scale = max(1, int(scale))
        cols, rows = max(1, int(cols)), max(1, int(rows))
        img = Image.new("RGB", (cols * scale, rows * scale), (0, 0, 0))
        img.paste(self._terrain_crop(lvl, scale, x0, y0, cols, rows), (0, 0))
        self._draw_map(img, scene, lvl, -int(round(x0 * scale)), int(day_no),
                       scale=scale, oy=-int(round(y0 * scale)),
                       terrain=False, label=False)
        return img

    def day_number(self, pos):
        """Номер дня, который играется в позиции `pos` (см. `frame_at`)."""
        last = len(self.days) - 1
        pos = max(0.0, min(float(pos), float(last)))
        return min(int(math.ceil(pos - 1e-9)), last)

    def _draw_graph(self, draw, x, y, w, h, series, peak, label, key=None):
        """Мини-график: несколько линий (по игрокам) в одном поле.

        `series` — `[(игрок, значения, номера дней)]`, `peak` — максимум по
        этим значениям **на этот кадр**: график масштабируется по максимуму
        к данному моменту, а не по всей партии, иначе первый день прижат
        к нулю из-за накоплений четвёртого месяца.

        Координаты нарисованных точек складываются в `self.charts`: по ним
        окно-плеер находит точку под курсором и показывает её значение.
        """
        draw.rectangle([x, y, x + w, y + h], outline=(70, 70, 80))
        draw.text((x + 4, y - self.font_small.size - 3), label, fill=DIM_TEXT,
                  font=self.font_small)
        txt = str(int(round(peak)))
        tw = int(draw.textlength(txt, font=self.font_small))
        draw.text((x + w - 6 - tw, y + 2), txt, fill=DIM_TEXT,
                  font=self.font_small)
        for k in (1, 2):
            gy = y + h * k // 3
            draw.line([(x + 1, gy), (x + w - 1, gy)], fill=(52, 52, 62))
        dots = []
        for p, values, day_numbers in series:
            n = len(values)
            if n < 2 or not any(values):
                continue
            pts = []
            for i, v in enumerate(values):
                px = x + 2 + (w - 4) * i // (n - 1)
                py = y + h - 2 - int((h - 4) * min(1.0, v / peak))
                pts.append((px, py))
                dots.append((p, day_numbers[i], v, px, py))
            draw.line(pts, fill=player_color(p), width=2)
            draw.ellipse([pts[-1][0] - 2, pts[-1][1] - 2,
                          pts[-1][0] + 2, pts[-1][1] + 2],
                         fill=player_color(p))
        self.charts.append({"key": key, "label": label,
                            "rect": (x, y, w, h), "peak": peak,
                            "points": dots})

    def _draw_resources(self, frame, draw, x0, cur_y, width, scene):
        """Ресурсы каждого цвета иконками — во всю ширину панели.

        Семь колонок (дерево, ртуть, руда, сера, кристаллы, самоцветы,
        золото) — в том же порядке, что и в игре. Колонки разложены по всей
        ширине панели (`width`), как и графики под ними: раньше строка
        жалась в левый край мелкими иконками и цифрами 12 px, а справа
        до края панели оставалось пустое место.

        Иконка стоит в начале своей колонки, число — по её правому краю, так
        что цифры одного ресурса у всех цветов выстраиваются в столбик.
        Шрифт и иконки берутся самые крупные из тех, при которых число ещё
        влезает в колонку; если даже мелкий шрифт не влезает — числа
        сокращаются (12.3k, 1.2M). Иконки — из `data/res_icons` (те же, что
        у шахт на карте: линия ресурсов Heroes III, `tsresour`).
        """
        per = scene.get("res_per") or []
        if not per:
            return cur_y
        players = [p for p in range(min(len(per), gm1map.PLAYER_COUNT))
                   if any(v for v in per[p])]
        if not players:
            return cur_y
        swatch = None                    # ширина плашки цвета — от иконок
        text_w = 0                       # ширина самой длинной цифры
        chosen = None
        # Сначала точные числа самым крупным шрифтом, потом мельче,
        # и только если совсем не влезают — сокращённые. Панель у CLI
        # бывает и 300 px, и тогда семь колонок на восемь цветов с
        # шестизначным золотом помещаются только так.
        for mode in (None, "short", "brief"):
            texts = [_res_texts(per[p], mode) for p in players]
            for size in RES_ROW_SIZES:
                icon = size + 1
                swatch = icon + 4
                cell = (width - swatch) / float(len(RESOURCES))
                text_w = max(int(draw.textlength(t[i], font=_font(size)))
                             for t in texts for i in range(len(RESOURCES)))
                if icon + 3 + text_w <= cell:
                    chosen = (mode, size, icon, texts)
                    break
            if chosen:
                break
        if chosen is None:
            mode, size = "brief", RES_ROW_SIZES[-1]
            texts = [_res_texts(per[p], mode) for p in players]
            icon, swatch = size + 1, size + 5
            text_w = max(int(draw.textlength(t[i], font=_font(size)))
                         for t in texts for i in range(len(RESOURCES)))
            chosen = (mode, size, icon, texts)
        mode, size, icon, texts = chosen
        font = _font(size)
        draw.text((x0, cur_y), tr("ресурсы по цветам:"), fill=DIM_TEXT,
                  font=_font(max(12, size)))
        cur_y += max(12, size) + 3

        step = max(size + 5, icon + 3)
        cell = (width - swatch) / float(len(RESOURCES))
        for row, text in zip(players, texts):
            draw.rectangle([x0, cur_y + 2, x0 + swatch - 4, cur_y + size],
                           fill=player_color(row), outline=(0, 0, 0))
            for i, name in enumerate(RESOURCES):
                cx = x0 + swatch + int(round(i * cell))
                # пара «иконка + число» стоит по правому краю колонки: столбики
                # цифр одного ресурса у всех цветов выстраиваются друг под другом
                text_px = int(draw.textlength(text[i], font=font))
                tx = cx + int(cell) - 2 - text_px
                pic = resource_icon(name, icon)
                if pic is not None:
                    frame.paste(pic, (max(cx, tx - 3 - icon),
                                      cur_y + (size - icon) // 2), pic)
                draw.text((tx, cur_y), text[i], fill=TEXT, font=font)
            cur_y += step
        return cur_y

    def _draw_panel(self, frame, scene, day_no):
        draw = ImageDraw.Draw(frame)
        self.charts = []                 # геометрия графиков — заново на кадр
        x0 = self.map_w + 8
        width = self.width - self.map_w - 16
        cur_y = self.header_h + 4
        m, wk, d = scene["date"]
        draw.text((x0, cur_y), tr("Месяц %d, неделя %d, день %d") % (m, wk, d),
                  fill=TEXT, font=self.font_big)
        cur_y += self.font_big.size + 4
        draw.text((x0, cur_y), tr("ход %d · %s%s")
                  % (scene["turn"], scene["stem"], scene.get("suffix", ".GM1")),
                  fill=DIM_TEXT, font=self.font)
        cur_y += self.font.size + 8

        cur_y = self._draw_resources(frame, draw, x0, cur_y, width - 4, scene)

        # история — дни до текущего + сцена дня: на промежуточном кадре её
        # последняя точка едет по прямой к значениям нового дня
        hist = self.days[:day_no] + [scene]
        charts = ((tr("золото по игрокам"), "gold", "gold_per"),
                  (tr("городов у игрока"), "towns", "towns_per"),
                  (tr("сила армии (AI value, с гарнизонами)"), "strength",
                   "army_power_per"),
                  (tr("мощь героев (сумма A+D+P+K)"), "power", "power_per"))
        # + подпись графика: она рисуется НАД его рамкой, иначе на низкой
        # карте наезжает на счётчики игроков
        label_h = self.font_small.size + 3
        # графики начинаются сразу под счётчиками, но не выше 30 % карты:
        # при четырёх графиках старый отступ 42 % оставлял в панели дырку
        cur_y = max(cur_y + 10 + label_h,
                    self.header_h + int(self.map_h * 0.30))
        gap = self.font_small.size + 12
        # высота графика — от реально оставшегося места: окно плеера
        # подбирает масштаб карты, и число графиков не должно ломать кадр
        avail = (self.map_h + self.header_h - cur_y
                 - (len(charts) - 1) * gap - 6)      # 6 px — нижний отступ
        gh = max(26, avail // len(charts))
        for label, key, field in charts:
            players = [p for p in range(gm1map.PLAYER_COUNT)
                       if any(d_[field][p] for d_ in self.days)]
            series = [(p, [d_[field][p] for d_ in hist],
                       [i + 1 for i in range(len(hist))]) for p in players]
            # масштаб — по максимуму к этому дню включительно, а не по всей
            # партии: на седьмом дне потолок графика тот, что был достигнут
            # к седьмому дню, а не к четвертому месяцу
            peak = max([v for _p, vals, _d in series for v in vals] or [0]) or 1
            self._draw_graph(draw, x0, cur_y, width - 4, gh, series, peak,
                             label, key=key)
            cur_y += gh + gap

    # --- время дня и сцена --------------------------------------------------
    def plan(self, day_no):
        """План перехода в день `day_no` (кеш: план зависит только от данных)."""
        if day_no <= 0:
            return None
        plan = self._plans.get(day_no)
        if plan is None:
            plan = gm1timeline.day_plan(self.days[day_no - 1],
                                        self.days[day_no],
                                        speed=self.speed, hold=self.hold)
            self._plans[day_no] = plan
        return plan

    def day_seconds(self, day_no):
        """Сколько длится переход в день `day_no` (у первого дня — ноль)."""
        plan = self.plan(day_no)
        return plan["total"] if plan else 0.0

    def scene_at(self, pos):
        """Сцена на дробной позиции: `pos = 3.25` — четверть пути в день 4.

        Целая позиция — день целиком (как статичный кадр), дробная — переход
        из этого дня в следующий: `pos = 3.25` значит «сыграли четверть
        действий четвёртого дня».
        """
        last = len(self.days) - 1
        pos = max(0.0, min(float(pos), float(last)))
        base = int(math.floor(pos + 1e-9))
        frac = pos - base
        if frac <= 1e-9 or base >= last:
            return gm1timeline.static_scene(self.days[base])
        return gm1timeline.scene(self.days[base], self.days[base + 1],
                                 self.plan(base + 1), frac)

    def frame(self, idx):
        """Кадр дня `idx` — то же, что раньше: день целиком, прогресс = 1."""
        return self.frame_at(idx)

    def frame_at(self, pos):
        """Кадр на дробной позиции ленты (анимация внутри дня)."""
        last = len(self.days) - 1
        pos = max(0.0, min(float(pos), float(last)))
        # день, который играем: на целом шаге — он сам, на дробном — следующий
        day_no = self.day_number(pos)
        scene = self.scene_at(pos)
        img = Image.new("RGB", (self.width, self.height), BG)
        draw = ImageDraw.Draw(img)
        draw.rectangle([0, 0, self.width, self.header_h - 1], fill=PANEL_BG)
        draw.text((8, 4), self.title, fill=TEXT, font=self.font_big)
        draw.text((self.map_w + 8, self.header_h - self.font_small.size - 6),
                  tr("%d клеток · %s")
                  % (scene["map_size"] ** 2 * scene["levels"],
                     tr("2 уровня") if scene["levels"] == 2 else tr("1 уровень")),
                  fill=DIM_TEXT, font=self.font_small)
        for i, lvl in enumerate(self.shown):
            self._draw_map(img, scene, lvl, i * self.w * self.scale, day_no)
        draw.rectangle([self.map_w, self.header_h, self.width, self.height],
                       fill=PANEL_BG)
        self._draw_panel(img, scene, day_no)
        return img

    def positions(self, frames_per_day=1):
        """Позиции ленты для сборки ролика: равномерно по времени каждого дня."""
        per_day = max(1, int(frames_per_day))
        out = [0.0]
        for day_no in range(1, len(self.days)):
            for k in range(1, per_day + 1):
                out.append(day_no - 1 + k / float(per_day))
        return out

    # --- сборка ------------------------------------------------------------
    def render(self, out_path, frames_dir=None, verbose=True,
               frames_per_day=1):
        tmp = None
        if frames_dir:
            os.makedirs(frames_dir, exist_ok=True)
            png_dir = frames_dir
        else:
            tmp = tempfile.mkdtemp(prefix="gm1anim-")
            png_dir = tmp
        paths = []
        positions = self.positions(frames_per_day)
        for i, pos in enumerate(positions):
            img = self.frame_at(pos)
            p = os.path.join(png_dir, "frame_%04d.png" % i)
            img.save(p, optimize=False)
            paths.append(p)
            if verbose and (i % 10 == 0 or i == len(positions) - 1):
                print(tr("кадр %d/%d %s") % (i + 1, len(positions),
                                         os.path.basename(p)), flush=True)
        if out_path:
            _encode(png_dir, out_path, self.fps)
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        return paths


# --- шрифты ----------------------------------------------------------------
# Кириллица в кадре рисуется шрифтом из файла, потому что встроенный в Pillow
# её не знает: вместо букв получались квадратики. В репозитории лежат свои
# начертания Inter (SIL OFL 1.1 — свободная лицензия, включение в проект и
# распространение разрешены; текст лицензии в tools/fonts/LICENSE-Inter.txt).
# Они идут первыми и дают кириллицу на любой машине, а системные шрифты
# остаются запасными — на случай, если папку fonts/ не скопировали целиком.
FONT_DIR = os.path.join(HERE, "fonts")
BUNDLED_FONTS = {
    "regular": os.path.join(FONT_DIR, "Inter-Regular.ttf"),
    "semibold": os.path.join(FONT_DIR, "Inter-SemiBold.ttf"),
}
# запасной вариант: системные шрифты с кириллицей (первый найденный)
FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    # другие ОС: без DejaVu/Noto встроенный шрифт Pillow не знает кириллицы
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
)
# жёстких путей мало: дистрибутивы раскладывают шрифты по-своему (именно на
# этом кириллица и пропадала). Поэтому второй проход — поиск по имени файла
# в стандартных каталогах шрифтов.
SYSTEM_FONT_DIRS = (
    "/usr/share/fonts",
    "/usr/local/share/fonts",
    os.path.expanduser("~/.local/share/fonts"),
    os.path.expanduser("~/.fonts"),
)
SYSTEM_FONT_NAMES = ("DejaVuSans.ttf", "NotoSans-Regular.ttf",
                     "LiberationSans-Regular.ttf", "FreeSans.ttf",
                     "Inter-Regular.ttf")
_FONT_CACHE = {}
_SYSTEM_FONT = []                  # кэш на один элемент: путь или None


def _system_font_path():
    """Путь к системному шрифту с кириллицей (None, если такого нет)."""
    if _SYSTEM_FONT:
        return _SYSTEM_FONT[0]
    found = None
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            found = path
            break
    if found is None:
        for root in SYSTEM_FONT_DIRS:
            if not os.path.isdir(root):
                continue
            for name in SYSTEM_FONT_NAMES:
                hits = sorted(glob.glob(os.path.join(root, "**", name),
                                        recursive=True))
                if hits:
                    found = hits[0]
                    break
            if found:
                break
    _SYSTEM_FONT.append(found)
    return found


def _font(size, weight="regular"):
    """Шрифт с кириллицей: встроенный Inter → системный → встроенный в PIL.

    `weight` — `regular` или `semibold` (полужирный есть только у Inter;
    для системного запасного шрифта он не отличается от обычного).
    """
    key = (max(8, int(size)), weight)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    # порядок: своё начертание → своё обычное (если запрошенного веса нет)
    # → системный шрифт с кириллицей
    for path in (BUNDLED_FONTS.get(weight), BUNDLED_FONTS.get("regular"),
                 _system_font_path()):
        if path and os.path.exists(path):
            try:
                f = ImageFont.truetype(path, key[0])
            except OSError:
                continue
            _FONT_CACHE[key] = f
            return f
    try:
        f = ImageFont.load_default(size=key[0])
    except TypeError:                     # Pillow < 10
        f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


def _encode(png_dir, out_path, fps):
    """PNG-кадры -> mp4 (yuv420p, чтобы открывалось везде)."""
    if not VIDEO_ENABLED:
        raise RuntimeError(tr("сборка видео выключена (gm1anim.VIDEO_ENABLED)"))
    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-framerate", str(fps), "-i", os.path.join(png_dir, "frame_%04d.png"),
           "-c:v", "libx264", "-preset", "medium", "-crf", "18",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", out_path]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError("ffmpeg: %s" % res.stderr.strip()[-600:])
    return out_path


# ---------------------------------------------------------------------------
# 3. CLI
# ---------------------------------------------------------------------------
def main(argv=None):
    select_language(argv)
    ap = argparse.ArgumentParser(
        description=tr("Таймлапс партии по сейвам .GM1/.GM2 (поверх tools/gm1map.py)"))
    add_language(ap)
    ap.add_argument("saves_dir")
    ap.add_argument("--out", help=tr("mp4 (если не указан — только кадры); "
                                    "сейчас выключено — см. VIDEO_ENABLED"))
    ap.add_argument("--fps", type=int, default=6)
    ap.add_argument("--scale", type=int, default=None,
                    help=tr("пикселей на клетку (по умолчанию из --preset)"))
    ap.add_argument("--level", default="both", choices=["0", "1", "both"])
    ap.add_argument("--player", default=None, metavar="all|0..7",
                    help=tr("оставлен для совместимости и ни на что не влияет: "
                         "тумана войны в кадре больше нет"))
    ap.add_argument("--from", dest="from_", type=int, default=None,
                    help=tr("первый сейв по номеру имени (111 = месяц 1, "
                         "неделя 1, день 1)"))
    ap.add_argument("--to", dest="to_", type=int, default=None,
                    help=tr("последний сейв по номеру имени"))
    ap.add_argument("--frames", metavar="DIR", help=tr("сохранить PNG-кадры"))
    ap.add_argument("--frames-per-day", type=int, default=1, metavar="N",
                    help=tr("кадров на день: больше 1 — плавное движение героев "
                         "внутри дня (по умолчанию 1 кадр = итог дня)"))
    ap.add_argument("--speed", type=float, default=gm1timeline.SPEED_DEFAULT,
                    help=tr("клеток в секунду при движении героя (по умолчанию "
                         "%.0f)") % gm1timeline.SPEED_DEFAULT)
    ap.add_argument("--hold", type=float, default=gm1timeline.HOLD_SEC,
                    help=tr("пауза на итоговом кадре дня, секунд"))
    ap.add_argument("--preset", default=None, choices=["1080p", "720p"])
    ap.add_argument("--title", default=None)
    ap.add_argument("--show", default=",".join(LAYERS_DEFAULT),
                    help=tr("слои карты через запятую: obstacles (непроходимые "
                         "клетки), artifacts, monsters (отряды), objects "
                         "(сокровищницы и качалки); none — выключить всё"))
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)
    try:
        layers = parse_layers(args.show)
    except ValueError as exc:
        ap.error(str(exc))

    if args.out and not VIDEO_ENABLED:
        print(tr("сборка видео выключена (VIDEO_ENABLED = False): пока смотрим "
              "«по дням» в окне-плеере (h/l). Кадры PNG собираются через "
              "--frames."), file=sys.stderr)
        return 2

    saves = list_saves(args.saves_dir, args.from_, args.to_)
    if len(saves) < 2:
        print(tr("нужно хотя бы два сейва, найдено %d") % len(saves),
              file=sys.stderr)
        return 2
    days = [extract_day(p) for p in saves]
    days.sort(key=lambda d: d["turn"])
    w = days[0]["map_size"]

    scale = args.scale
    if scale is None:
        target = 1080 if args.preset == "1080p" else (720 if args.preset == "720p" else 0)
        if target:
            scale = max(2, min(8, int((target * 0.78) // w)))
        else:
            scale = max(2, min(6, 720 // w))

    anim = Anim(days, scale=scale, level=args.level,
                fps=args.fps, title=args.title, speed=args.speed,
                hold=args.hold, show=layers)
    # кадров не «по одному на день»: с --frames-per-day на день приходится N
    frames = len(anim.positions(args.frames_per_day))
    seconds = frames / float(args.fps)
    if not args.quiet:
        print(tr("сейвов: %d, карта %dx%d, уровней %d (показаны %s), масштаб %d, "
              "кадр %dx%d, кадров %d → %.1f c при %d fps")
              % (len(days), w, w, days[0]["levels"], anim.shown, scale,
                 anim.width, anim.height, frames, seconds, args.fps))
    anim.render(args.out, args.frames, verbose=not args.quiet,
                frames_per_day=args.frames_per_day)
    if args.out and not args.quiet:
        print(tr("ролик: %s (%.1f c)") % (args.out, seconds))
    return 0


if __name__ == "__main__":
    sys.exit(main())
