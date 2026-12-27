#!/usr/bin/env python3
"""Собрать спрайты для карты и окна героя из выгрузки heroes.thelazy.net.

Скрипт одноразовый: он превращает «сырые» страницы вики в компактные файлы
`data/`, которые лежат в репозитории. В тестах и в рантайме он не участвует.

Что откуда берётся (страницы `index.php/Extracted/Sprites/...`):

  ArtifactsInventory/<id>.png     иконки артефактов 40×40  -> data/art_icons/
  <Creature>_portrait.png         портреты существ 58×64   -> data/units_portraits.png
                                  (по файлу на существо, клетка = id из
                                   data/creatures.json; см. build_units_portraits)
  UnitsMap/<замок>/Avw*.png       существа на карте        -> data/units_map.png
                                  (первый кадр как есть)
  units_map_bulwark/Avw*.png    кадры DEF существ Bulwark -> data/units_map.png
                                  (карточных спрайтов у вики нет)
  Spellbon.png                    свиток с заклинанием     -> data/spell_scroll.png
                                  (клетка = id заклинания)
  Portraits/Hpl<idx><class>.png   портреты героев 58×64    -> data/hero_portraits.png
  AdventureHero/Ah<nn>b_.png      герой на карте (всадник) -> data/hero_map.png
  AdventureObjects1/Avc*0.png     города (форт/цитадель/замок) -> data/town_sprites.png
  AdventureObjects2/Avm*.png      шахты по террейнам       -> data/mine_sprites.png
                                  (клетка = ресурс × террейн)
  AdventureFlags/Itgflgsm.png     флаги игроков 13×20      -> data/flags.png
  Heroscr3.png (4/44)             фон окна героя 671×586   -> data/hero_ui/heroqscr.png
  Pskil32.png                     первичные навыки 6×32    -> data/hero_ui/pskill.png
  Secsk32.png                     вторичные навыки 88×32   -> data/hero_ui/secskill.png
  <Basic|Advanced|Expert>_Runes_small.png  32×32             -> data/hero_ui/secskill.png
                                  (три клетки в конце таблицы: у Runes
                                   в Secsk32 своих иконок нет)

Раскладка страниц, с которой всё это снималось, — в `data/README.md`.

Запуск (нужен каталог с сырыми файлами, см. `--raw`):

    python3 tools/gen_sprites.py --raw /path/to/raw [--check]
    python3 tools/gen_sprites.py --raw /path/to/raw --only units_map,hero_map

`--check` только сверяет, что готовые файлы в `data/` совпадают с тем, что
получилось бы из сырья (если сырья нет — проверяет, что файлы на месте).
"""
import argparse
import json
import os
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(HERE), "data")

CELL_PORTRAIT = (58, 64)        # портрет существа/героя, как в игре
CELL_SCROLL = (58, 64)          # свиток с заклинанием (spellbon)
ART_SIZE = (40, 40)             # иконка артефакта в инвентаре
# Портреты существ — по одному файлу на существо (`<Name>_portrait.png`),
# id берётся из `data/creatures.json` (см. `creature_portraits`).
CREATURE_PORTRAIT_DIR = "creature_portraits"
HERO_PORTRAITS = 156            # 144 обычных героя + 12 героев кампаний
# Классы героев, для которых на вики есть спрайт на карте (AdventureHero):
# 0–15 — восемь замков SoD, 16–17 — Conflux, 18–19 — Cove, 20–21 — Factory.
HERO_MAP_CLASSES = 22
# Префиксы имён дефов городов на вики (`Avc<замок><форт>0.png`). Под них не
# попадают `avcran*` (служебные) и `avcneut0` — на вики это не город, а
# заглушка «картинки нет» (цветная сетка).
TOWN_PREFIXES = ("avccas", "avcram", "avctow", "avcinf", "avcnec", "avcdun",
                "avcstr", "avcfor", "avcftr", "avchfo", "avchfc", "avccov",
                "avcfac", "avcbul", "avcblwr")

# --- шахты по террейнам ----------------------------------------------------
# Имена дефов шахт на вики (`AdventureObjects2`) — это игровые имена с
# добавкой террейна: `<шахта><суффикс террейна><номер кадра>`. Суффиксы
# разобраны по внешнему виду спрайта (снег белый, лава красная, пустошь
# песчаная и т. д.):
#   dr — dirt, sd/ds — sand, gr — grass, sn — snow, sw — swamp,
#   rf/ro — rough, sb/su — subterranean, lv/vo — lava, hl — highlands,
#   wl — wasteland, dn — rock.
# У каждой шахты набор свой и неполный: у лесопилки нет снега и болота, у
# серы и кристаллов — только один спрайт на все террейны. Где варианта нет,
# берётся `grass` (см. `fallback` в `mine_sprites.json`), а в рантайме —
# если нет и его — прежний кружок с иконкой ресурса.
MINE_TERRAINS = ("dirt", "sand", "grass", "snow", "swamp", "rough",
                 "subterranean", "lava", "water", "rock", "highlands",
                 "wasteland")
MINE_FILES = {
    "wood": {"dirt": "Avmsawd0", "sand": "Avmsaws0", "grass": "Avmsawg0",
             "rough": "Avmsawr0", "lava": "Avmsawl0",
             "snow": "Avmswsn0"},
    "mercury": {"dirt": "Avmcrdr0", "sand": "Avmcrds0", "grass": "Avmcrgr0",
                "snow": "Avmcrsn0", "swamp": "Avmcrsw0",
                "rough": "Avmcrrf0", "subterranean": "Avmcrsu0",
                "lava": "Avmcrvo0", "rock": "Avmcrdn0",
                "highlands": "Avmcrhl1", "wasteland": "Avmcrwl1"},
    "ore": {"dirt": "Avmordr0", "sand": "Avmords0", "grass": "Avmore0",
            "snow": "Avmorsn0", "swamp": "Avmorsw0", "rough": "Avmorro0",
            "subterranean": "Avmorsb0", "lava": "Avmorlv0",
            "highlands": "Avmorhl1", "wasteland": "Avmorwl1"},
    "sulfur": {"dirt": "Avmsulf0", "sand": "Avmsulf0", "grass": "Avmsulf0",
               "snow": "Avmsulf0", "swamp": "Avmsulf0",
               "rough": "Avmsulf0", "subterranean": "Avmsulf0",
               "lava": "Avmsulf0", "rock": "Avmsulf0",
               "highlands": "Avmsulf0", "wasteland": "Avmsulf0"},
    "crystal": {"dirt": "Avmcrys0", "sand": "Avmcrys0", "grass": "Avmcrys0",
                "snow": "Avmcrys0", "swamp": "Avmcrys0",
                "rough": "Avmcrys0", "subterranean": "Avmcrys0",
                "lava": "Avmcrys0", "rock": "Avmcrys0",
                "highlands": "Avmcrys0", "wasteland": "Avmcrys0"},
    "gem": {"dirt": "Avmgedr0", "sand": "Avmgesd0", "grass": "Avmgems0",
            "snow": "Avmgesn0", "swamp": "Avmgesw0", "rough": "Avmgerf0",
            "subterranean": "Avmgesu0", "lava": "Avmgelv0",
            "highlands": "Avmgehl1", "wasteland": "Avmgewl1"},
    "gold": {"dirt": "Avmgodr0", "sand": "Avmgods0", "grass": "Avmgold0",
             "snow": "Avmgosn0", "swamp": "Avmgosw0", "rough": "Avmgorf0",
             "subterranean": "Avmgosb0", "lava": "Avmgovo0",
             "highlands": "Avmgohl1", "wasteland": "Avmgowl0"},
}
# клетка в таблице флагов (`Itgflgsm.png`): восемь флагов по цветам игроков
FLAG_CELL = (13, 20)
# иконки Runes в конце таблицы Secsk32 — по три на три уровня
RUNES_SKILL = 29
RUNES_LEVELS = ("Basic", "Advanced", "Expert")

# --- жилища и важные объекты ------------------------------------------------
# Клетка таблицы — имя дефа из сейва (`avgpike0`, `avxbnk60`), как у городов:
# в записи объекта лежит ровно тот .def, который нарисовала игра, поэтому
# подставлять что-то по типу объекта не нужно.
DWELLING_DIR = "dwellings"
OBJECT_DIR = "objects"
# Какие объекты считаются важными: сокровищницы с охраной (дефы avxbnk10…90),
# утопия драконов, «качалки» и городские врата. Английские имена помогают
# найти объект на вики, русские используются в подсказках плеера.
OBJECT_NAMES = {
    "avxbnk10": ("Cyclops Stockpile", "склады циклопов"),
    "avxbnk20": ("Dwarven Treasury", "сокровищница гномов"),
    "avxbnk30": ("Griffin Conservatory", "заповедник грифонов"),
    "avxbnk40": ("Imp Cache", "тайник импов"),
    "avxbnk50": ("Medusa Stores", "кладовые медуз"),
    "avxbnk60": ("Naga Bank", "нага-банк"),
    "avxbnk70": ("Dragon Fly Hive", "улей змеиных мух"),
    "avxbnk80": ("Wolf Raider Picket", "волчий пикет"),
    "avxbnk90": ("Experimental Shop", "экспериментальная мастерская"),
    "avxtwngt": ("Town Gate", "Городские врата"),
    "avsutop0": ("Dragon Utopia", "утопия драконов"),
    "avsutopw": ("Dragon Utopia (snow)", "утопия драконов (снег)"),
    "avslibr0": ("Library of Enlightenment", "библиотека Просвещения"),
    "avslibs0": ("Library of Enlightenment (snow)",
                 "библиотека Просвещения (снег)"),
    "avsaxis0": ("Star Axis", "звёздная ось"),
    "avsuniv0": ("University", "университет"),
    "avsgrdn0": ("Garden of Revelation", "сад Откровения"),
    "avswar20": ("School of War", "школа войны"),
    "avsschm0": ("School of Magic", "школа магии"),
    "avsschm1": ("School of Magic (2)", "школа магии (вариант 2)"),
    "avsarna0": ("Arena", "арена"),
    "avsmerc0": ("Mercenary Camp", "лагерь наёмников"),
    "avsmarl": ("Marletto Tower", "башня Марлетто"),
    "avxtrek0": ("Tree of Knowledge", "древо знаний"),
    "avsclvd0": ("Colosseum of the Magi", "колизей магов"),
    # HotA 1.8 рисует колизей другим дефом (`avsmgarn`, тип объекта 144) —
    # в сейвах он встречается в десятки раз чаще, чем старый `avsclvd0`,
    # и без этой строки колизей на карте не рисовался вообще.
    "avsmgarn": ("Colosseum of the Magi (HotA)", "колизей магов"),
    "avsclvg0": ("Colosseum of the Magi (grass)",
                 "колизей магов (трава)"),
    "avsclvs0": ("Colosseum of the Magi (snow)",
                 "колизей магов (снег)"),
}
# На листах входов в монолиты кадры шириной 32 или 64 px идут вплотную.
MONOLITH_COLORS = "bgrtvwy"
MONOLITH_ENTRANCE_WIDTHS = {
    **{f"avxmn1{color}0": 32 for color in MONOLITH_COLORS},
    "avxmn4i0": 32,
    **{f"avxmn{variant}i0": 64 for variant in range(5, 9)},
}
MONOLITH_EXITS = (
    *(f"avxmx1{color}0" for color in MONOLITH_COLORS),
    *(f"avxmn{variant}o0" for variant in range(4, 9)),
)
TWO_WAY_MONOLITHS = (
    "avxmn2b0", "avxmn2bl", "avxmn2g0", "avxmn2o0", "avxmn2p0",
    "avxmn2pink0", "avxmn2rd", "avxmn2t0", "avxmn2y0",
    *(f"avxmn{variant}b0" for variant in range(4, 10)),
    "avxmn9bw", "avxmn10b", "avxmn11b", "avxmn12b", "avxmn19p", "avxmn20b",
)
SUBTERRANEAN_GATES = ("avtcave", "avtcave2")
PORTAL_DEFS = {
    **dict.fromkeys(MONOLITH_ENTRANCE_WIDTHS,
                    ("One-way Monolith Entrance", "Вход в односторонний монолит")),
    **dict.fromkeys(MONOLITH_EXITS,
                    ("One-way Monolith Exit", "Выход из одностороннего монолита")),
    **dict.fromkeys(TWO_WAY_MONOLITHS,
                    ("Two-way Monolith", "Двусторонний монолит")),
    **dict.fromkeys(SUBTERRANEAN_GATES,
                    ("Subterranean Gate", "Врата подземного мира")),
}
OBJECT_NAMES.update(PORTAL_DEFS)
# Категории объектов для подсказок.
BANK_DEFS = ("avxbnk10", "avxbnk20", "avxbnk30", "avxbnk40", "avxbnk50",
             "avxbnk60", "avxbnk70", "avxbnk80", "avxbnk90")
UTOPIA_DEFS = ("avsutop0", "avsutopw")


def object_kind(stem):
    if stem in BANK_DEFS:
        return "bank"
    if stem in UTOPIA_DEFS:
        return "utopia"
    if stem == "avxtwngt":
        return "town_gate"
    if stem in PORTAL_DEFS:
        return "portal"
    return "booster"


# --- иконки «просмотра мира» (VwSymbol.def) --------------------------------
# На вики есть страница `Misc resources`, где иконки «просмотра мира» лежат
# **по файлу на пару (шахта, цвет)**: `VwSymbol.VwSym<тип><цвет>.H3sprite.png`.
# Это надёжнее общей полосы `Vwsymbol.png`: та склеена с разным шагом (у
# первого набора 22 px на иконку, у остальных 219/9), и нарезка по среднему
# шагу сдвигала каждый следующий цвет на пол-иконки.
# Раньше в таблице были ещё «город» и «герой» из этой полосы, но полоса
# оказалась сдвинутой, а сами иконки ничем не лучше рисуемых значков: на
# мелком масштабе город и герой теперь рисуются квадратом и кружком в цвете
# владельца (`gm1anim._paint_town`, `_paint_hero`).
VWSYMBOL_DIR = "vw"
VWSYMBOL_PREFIX = "VwSymbol"
# буква файла -> ресурс; сверено с иконками без рамки (`VwSymWoo`, `VwSymGol`…)
VWSYMBOL_LETTERS = {"wood": "L", "mercury": "M", "ore": "O", "sulfur": "S",
                    "crystal": "C", "gem": "J", "gold": "G"}
# суффикс файла по цвету игрока: 0 красный … 7 розовый, 8 — нейтральный
VWSYMBOL_COLORS = ("0L", "1G", "2R", "3D", "4B", "5P", "6W", "7K", "8N")
VWSYMBOL_ICONS = ("mine_wood", "mine_mercury", "mine_ore", "mine_sulfur",
                  "mine_crystal", "mine_gem", "mine_gold")
VWSYMBOL_PER_PLAYER = len(VWSYMBOL_ICONS)
VWSYMBOL_PLAYERS = len(VWSYMBOL_COLORS)
VWSYMBOL_CELL = 16              # размер клетки в готовой таблице

# --- значки «просмотра мира»: флаг города, щит героя, звезда артефакта ------
# Полоса `Vwsymbol.png` с вики — склейка кадров VwSymbol.def: у каждого цвета
# свой набор «флаг + щит + семь иконок шахт». Склеена она неровно, и шаг
# приходится выписывать: у красного набора флаг стоит в самом начале полосы
# (позиция 0), у синего — с 385, а с жёлтого и дальше шаг ровный, 219 px на
# весь набор. Отсюда таблица позиций флагов (`VWMARKS_FLAGS`): считать их
# формулой по среднему шагу нельзя — каждый следующий цвет съезжает.
# Щит идёт сразу за флагом теми же 15 px, звезда артефакта одна на всю полосу
# (она вне цветовых наборов, голубая).
VWMARKS_DIR = "vwmarks"
VWMARKS_FILE = "Vwsymbol.png"
VWMARKS_FLAGS = (0, 385, 604, 823, 1042, 1261, 1480, 1699, 1918)
VWMARKS_ICON = (15, 16)        # флаг и щит: 15×16
VWMARKS_STAR = (30, 50)        # звезда артефакта: 20×16 в полосе
# Полоса склеена парами «флаг, щит» на каждый цвет, звезда — в самом конце:
# клетка = цвет × 2 + (0 — флаг, 1 — щит), 18 — звезда. В `vwmarks.json` это
# `per_color: 2`; раньше там стояло «девять флагов, потом девять щитов», и
# значки всех цветов кроме красного брались не те (у синего города — красный
# щит, у нейтрального — оранжевый флаг).
VWMARKS_KINDS = ("flag", "shield", "star")
VWMARKS_PER_COLOR = 2          # клеток на цвет: флаг и щит
VWMARKS_CELL = (20, 16)        # клетка готовой таблицы (по звезде)


# --- существа на карте ------------------------------------------------------
# id существа из сейва -> имя файла на вики (без префикса Avw и расширения).
# Имена файлов в игре сокращены (`pike` — Pikeman, `hcrs` — Archer, `dfir` —
# Serpent Fly), поэтому соответствие выписано явно: по одним именам его не
# восстановить. Сверено глазами по монтажу спрайтов каждого замка.
UNITS_MAP = {
    # Castle
    0: "pike", 1: "pikx0", 2: "hcrs", 3: "lcrs", 4: "grif", 5: "grix0",
    6: "swrd0", 7: "swrx0", 8: "monk", 9: "monx0", 10: "cvlr0", 11: "cvlx0",
    12: "angl", 13: "arch",
    # Rampart
    14: "cent0", 15: "cenx0", 16: "dwrf0", 17: "dwrx0", 18: "elfw0",
    19: "elfx0", 20: "pega0", 21: "pegx0", 22: "tree0", 23: "trex0",
    24: "unic0", 25: "unix0", 26: "drag0", 27: "drax0",
    # Tower
    28: "grem0", 29: "grex0", 30: "garg0", 31: "garx0", 32: "golm0",
    33: "golx0", 34: "mage0", 35: "magx0", 36: "geni0", 37: "genx0",
    38: "naga0", 39: "nagx0", 40: "titn0", 41: "titx0",
    # Inferno
    42: "imp0", 43: "impx0", 44: "gog0", 45: "gogx0", 46: "houn0",
    47: "houx0", 48: "demn0", 49: "demx0", 50: "pitf0", 51: "pitx0",
    52: "efre0", 53: "efrx0", 54: "devl0", 55: "devx0",
    # Necropolis
    56: "skel0", 57: "skex0", 58: "zomb0", 59: "zomx0", 60: "wigh",
    61: "wigx0", 62: "vamp0", 63: "vamx0", 64: "lich0", 65: "licx0",
    66: "bkni0", 67: "bknx0", 68: "bone0", 69: "bonx0",
    # Dungeon
    70: "trog0", 71: "infr", 72: "harp0", 73: "harx0", 74: "behl0",
    75: "behx0", 76: "meds", 77: "medx0", 78: "mino", 79: "minx0",
    80: "mant0", 81: "manx0", 82: "rdrg", 83: "ddrx0",
    # Stronghold
    84: "gobl0", 85: "gobx0", 86: "wolf0", 87: "wolx0", 88: "orc0",
    89: "orcx0", 90: "ogre0", 91: "ogrx0", 92: "roc0", 93: "rocx0",
    94: "cycl0", 95: "cycx0", 96: "bhmt0", 97: "bhmx0",
    # Fortress
    98: "gnll0", 99: "gnlx0", 100: "lizr", 101: "lizx0", 102: "gorg",
    103: "gorx0", 104: "dfir", 105: "dfly", 106: "basl", 107: "gbas",
    108: "wyvr", 109: "wyvx0", 110: "hydr", 111: "hydx0",
    # Conflux
    112: "elma0", 113: "elme0", 114: "elmf0", 115: "elmw0", 118: "pixie",
    119: "sprit", 120: "psye", 121: "magel", 123: "icee", 125: "stone",
    127: "storm", 129: "nrg", 130: "fbird", 131: "phx",
    # нейтралы
    116: "glmd0", 117: "glmg0", 132: "azure", 133: "cdrg", 134: "fdrg",
    135: "rust", 136: "ench", 137: "sharp", 138: "half", 139: "peas",
    140: "boar", 141: "mumy", 142: "nomd", 143: "rog", 144: "trll",
    167: "satyr", 168: "fngrm", 169: "lepr", 170: "slgl0",
    # Cove
    151: "seadg", 153: "nimph", 154: "ocean", 155: "swash", 156: "pr3up",
    157: "pirat", 158: "corsa", 159: "assid", 160: "assup", 161: "pries",
    162: "sorcs", 163: "nix", 164: "nixup", 165: "serpe", 166: "haspi",
    # Factory. У Couatl (182) на странице UnitsMap/factory своего файла нет —
    # он взят с его собственной страницы вики (`Couatl (adventure map).webp`,
    # первый кадр) и лежит в raw как Avwcoatl.png.
    171: "hbom", 172: "mech", 173: "engn", 174: "almb", 175: "almd",
    176: "auto", 177: "auth", 178: "worm", 179: "olgo", 180: "guns",
    181: "bhun", 182: "coatl", 183: "radc", 184: "dred", 185: "jugg",
    # Bulwark (Кронверк, HotA 1.8): имена DEF из VCMI Horn of the Abyss.
    186: "kobol", 187: "fkobl", 188: "mtram", 189: "argal",
    190: "snelf", 191: "stelf", 192: "yeti", 193: "msprt",
    194: "shamn", 195: "gshmn", 196: "mamth", 197: "wmamt",
    198: "jotun", 199: "jotnw",
}

# файл на вики -> каталог страницы UnitsMap
UNITS_MAP_DIRS = ("castle", "rampart", "tower", "inferno", "necropolis",
                  "dungeon", "stronghold", "fortress", "conflux", "cove",
                  "factory", "neutral", "bulwark")

# --- герои ------------------------------------------------------------------
# hero_id = 8 * номер_класса + номер_в_классе. Классы базовой игры и Conflux
# пронумерованы подряд, и имена файлов портретов это подтверждают: в примерах
# id 0 — Оррин (рыцарь), 8 — Рион (клирик), 16 — Мефала (рейнджер), 48 — Фиона
# (дьяволистка), 128 — Пасис (планоходец), 136 — Луна (элементалистка).
#
# ВНИМАНИЕ: у вики своя нумерация в имени файла, и для двух пар классов она
# не совпадает с именем класса: `Hpl048hr.png` — это Фиона, то есть демониак,
# а `Hpl056dm.png` — Айден, то есть еретик. Номер героя в имени файла верный,
# поэтому таблица ниже — «id героя -> имя файла», а не «класс -> суффикс».
# У Conflux (128–143) файлы вообще нумерованы заново, 000–007.
HERO_CLASSES = (
    "Knight", "Cleric", "Ranger", "Druid", "Alchemist", "Wizard",
    "Demoniac", "Heretic", "Death Knight", "Necromancer", "Overlord",
    "Warlock", "Barbarian", "Battle Mage", "Beastmaster", "Witch",
    "Planeswalker", "Elementalist",
)
# суффикс файла для блоков 0–15 (id 0–127); у двух блоков суффикс вики
# не совпадает с названием класса, см. выше
HERO_PORTRAIT_SUFFIX = ("kn", "cl", "rn", "dr", "al", "wz", "hr", "dm",
                        "dk", "nc", "ov", "wl", "br", "bm", "bs", "wh")


CAMPAIGN_PORTRAIT_START = 144
CAMPAIGN_PORTRAITS = (
    "Hpl002sh.png",   # Sir Mullich
    "Hpl007sh.png",   # Adrienne
    "Hpl128qc.png",   # Catherine
    "Hpl003sh.png",   # Dracon
    "Hpl004sh.png",   # Gelu
    "Hpl005sh.png",   # Kilgor
    "Hpl006sh.png",   # Haart Lich
    "Hpl000sh.png",   # Mutare
    "Hpl130kn.png",   # Roland
    "Hpl008sh.png",   # Mutare Drake
    "Hpl001sh.png",   # Boragus
    "Hpl131dm.png",   # Xeron
)


def hero_portrait_file(hid):
    """Имя файла портрета по id героя из базовой игры и кампаний."""
    if 0 <= hid < 128:
        return "Hpl%03d%s.png" % (hid, HERO_PORTRAIT_SUFFIX[hid // 8])
    if 128 <= hid < 136:
        return "Hpl%03dpl.png" % (hid - 128)
    if 136 <= hid < CAMPAIGN_PORTRAIT_START:
        return "Hpl%03del.png" % (hid - 136)
    if CAMPAIGN_PORTRAIT_START <= hid < HERO_PORTRAITS:
        return CAMPAIGN_PORTRAITS[hid - CAMPAIGN_PORTRAIT_START]
    return None


# ---------------------------------------------------------------------------
# вспомогательное
# ---------------------------------------------------------------------------
SHADOW_LEVEL = 45               # пиксель темнее этого — тень, а не контур


def _array(im):
    """Пиксели RGBA как массив (numpy нужен только нарезке полос кадров).

    Импорт внутри: `--check` (и вообще всё, кроме сборки) должен работать
    без numpy — в requirements его нет, как и у остальных разовых скриптов.
    """
    import numpy as np
    return np.asarray(im.convert("RGBA")).astype(np.int16)


def column_groups(im, merge=3, shadow_level=SHADOW_LEVEL):
    """Группы колонок с «плотным» содержимым — кандидаты в границы кадров.

    Кадры полосы на вики разделены прозрачными колонками, но у больших существ
    (Titan, Arch Devil, Centaur Captain) тень одного кадра смыкается с телом
    соседнего: прозрачной колонки между ними нет, и наивное «резать по
    прозрачности» склеивало два кадра в один (или отрезало от кадра одну
    колонку — так Titan попадал в таблицу чёрным квадратом). Поэтому тень
    (почти чёрные пиксели) считается пустотой, а группы, разделённые парой
    пикселей, склеиваются: контур существа бывает разорван бликом.
    """
    a = _array(im)
    solid = (a[:, :, 3] > 0) & (a[:, :, :3].max(axis=2) >= shadow_level)
    counts = solid.sum(axis=0)
    groups, start = [], None
    for x, cnt in enumerate(counts):
        if cnt and start is None:
            start = x
        elif not cnt and start is not None:
            groups.append([start, x])
            start = None
    if start is not None:
        groups.append([start, im.width])
    merged = []
    for g in groups:
        if merged and g[0] - merged[-1][1] <= merge:
            merged[-1][1] = g[1]
        else:
            merged.append(g)
    return merged


def first_frame(path):
    """Первый кадр анимации из горизонтальной полосы.

    Существа на карте лежат на вики полосой кадров; нам нужен только первый,
    без самой анимации. Границу кадра даёт первая группа колонок (см.
    `column_groups`), после чего обрезаются прозрачные поля.
    """
    im = Image.open(path).convert("RGBA")
    groups = column_groups(im)
    if not groups:
        return None
    start, end = groups[0]
    frame = im.crop((start, 0, end, im.height))
    bbox = frame.split()[3].getbbox()
    return frame.crop(bbox) if bbox else None


def fit(img, box, anchor="bottom"):
    """Вписать картинку в box, сохранив пропорции (уменьшаем, не растягиваем)."""
    bw, bh = box
    scale = min(bw / float(img.width), bh / float(img.height))
    size = (max(1, int(round(img.width * scale))),
            max(1, int(round(img.height * scale))))
    return img.resize(size, Image.LANCZOS)


def paste_fit(canvas, img, box, anchor="bottom"):
    """Вставить img в прямоугольник box холста, прижав по anchor."""
    x0, y0, x1, y1 = box
    small = fit(img, (x1 - x0, y1 - y0))
    x = x0 + ((x1 - x0) - small.width) // 2
    y = (y1 - small.height) if anchor == "bottom" else y0 + ((y1 - y0) - small.height) // 2
    canvas.paste(small, (x, y), small)


def save(img, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path, optimize=True)
    return path


def sprite_frame(path, frame_width=None):
    """Первый кадр спрайта объекта, обрезанный по альфе.

    На вики объекты лежат по-разному: одни одним кадром, другие — полосой
    анимации (флаг машет, дым идёт). Границу первого кадра даёт первая
    полностью прозрачная колонка; если прозрачных колонок нет (тень соседних
    кадров смыкается), шаг берётся из ширины файла — она делится нацело на
    ширину кадра (96, 128, 160, 192, 224, 256). Если известна точная
    ширина кадра, используем её напрямую.
    """
    im = Image.open(path).convert("RGBA")
    w, h = im.size
    pitch = frame_width
    if pitch is None:
        px = im.getchannel("A").load()
        pitch = w
        for x in range(w):
            if all(px[x, y] == 0 for y in range(h)):
                pitch = x + 1
                break
        else:
            for size in (96, 128, 160, 192, 224, 256, 320):
                if w % size == 0:
                    pitch = size
                    break
    frame = im.crop((0, 0, min(pitch, w), h))
    bbox = frame.getchannel("A").getbbox()
    return frame.crop(bbox) if bbox else None


def flag_anchor(frame):
    """Верх пустого древка на спрайте героя: `(dx, dy)` от левого верхнего угла.

    У героя над головой нарисовано пустое древко — тонкий вертикальный
    выступ сверху, и флаг в игре висит на нём (у городов, жилищ и шахт
    полотно нарисовано на самом спрайте, и якорей им не нужно — см.
    `tools/gen_flag_masks.py`). Ищем самую верхнюю узкую (≤ 4 px) полоску
    содержимого и берём её центр; если сверху сразу широкая шапка — берём
    центр верхней строки спрайта.
    """
    alpha = frame.split()[3]
    bbox = alpha.getbbox()
    if not bbox:
        return None
    x0, y0, x1, y1 = bbox
    px = alpha.load()
    limit = y0 + max(4, int((y1 - y0) * 0.35))
    top_run = None
    for y in range(y0, limit):
        runs, start = [], None
        for x in range(x0, x1):
            if px[x, y] and start is None:
                start = x
            elif not px[x, y] and start is not None:
                runs.append((start, x - 1))
                start = None
        if start is not None:
            runs.append((start, x1 - 1))
        if not runs:
            continue
        if top_run is None:
            top_run = (runs[0], y)       # верхняя строка спрайта
        thin = [r for r in runs if r[1] - r[0] <= 3]
        if thin:
            best = thin[0]
            return ((best[0] + best[1]) // 2 - x0, y - y0)
    if top_run is None:
        return ((x1 - x0) // 2, 2)
    runs, y = top_run
    return ((runs[0] + runs[1]) // 2 - x0, y - y0)


# ---------------------------------------------------------------------------
# сборка
# ---------------------------------------------------------------------------
def build_art_icons(raw):
    """Иконки артефактов: имя файла на вики = id артефакта."""
    src = os.path.join(raw, "artifacts_inventory")
    dst = os.path.join(DATA, "art_icons")
    n = 0
    for name in sorted(os.listdir(src)):
        base = name[len("ArtifactsInventory"):-len(".png")]
        if name == "ArtifactsInventoryLock.png":
            base = "lock"
        elif not base.isdigit():
            continue
        im = Image.open(os.path.join(src, name)).convert("RGBA")
        save(im, os.path.join(dst, "%s.png" % base))
        n += 1
    return "%d иконок артефактов" % n


def creature_portraits():
    """id существа из сейва -> имя для файла `<Name>_portrait.png`.

    id берём из `data/creatures.json` — того же файла, по которому работает
    `gm1anim` (`tools/gen_creatures.py` собирает его из `vendor/h3sed`). Если
    его нет — сказать об этом прямо, а не собирать половину таблицы.
    """
    path = os.path.join(DATA, "creatures.json")
    try:
        with open(path, encoding="utf-8") as fh:
            table = json.load(fh)
    except (OSError, ValueError) as exc:
        raise SystemExit("нужен %s (%s): python3 tools/gen_creatures.py"
                         % (os.path.relpath(path, os.path.dirname(HERE)), exc))
    return {int(cid): row["name"] for cid, row in table.items()}


def build_units_portraits(raw):
    """Портреты существ 58×64 в одну строку: клетка = id существа.

    Каждый портрет берётся **по имени** (`<Name>_portrait.png`, пробелы —
    подчёркивания) и кладётся в клетку своего id из `data/creatures.json`.

    Раньше вся таблица резалась из общего листа `Sod-sprites-portraitsLarge.png`
    по смещению `id + 2`, но лист идёт не в том порядке, что id в сейве: в нём
    нет четырёх пустых id (122, 124, 126, 128), и начиная с Магмы всё съехало.
    Storm Elemental (127) получал портрет Firebird (130), Energy Elemental
    (129) — Azure Dragon (132). С именами такой сдвиг невозможен, и заодно
    появились портреты у существ, которых в листе SoD нет вообще (Cove,
    Factory, Bulwark, 167+): раньше им доставался мелкий спрайт с карты.
    """
    ids = creature_portraits()
    cw, ch = CELL_PORTRAIT
    max_id = max(ids) + 1
    out = Image.new("RGBA", (cw * max_id, ch), (0, 0, 0, 0))
    missing, resized = [], []
    for cid, name in sorted(ids.items()):
        icon = None
        # у существ, которые есть только в HotA (Bulwark), вики держит файл
        # с пометкой версии: `Yeti_(HotA)_portrait.png`
        for stem in (name.replace(" ", "_") + "_portrait.png",
                     name.replace(" ", "_") + "_(HotA)_portrait.png"):
            path = os.path.join(raw, CREATURE_PORTRAIT_DIR, stem)
            try:
                icon = Image.open(path).convert("RGBA")
                break
            except OSError:
                continue
        if icon is None:
            missing.append((cid, name))
            continue
        if icon.size != (cw, ch):
            resized.append((cid, name, icon.size))
            icon = icon.resize((cw, ch), Image.LANCZOS)
        out.paste(icon, (cid * cw, 0))
    save(out, os.path.join(DATA, "units_portraits.png"))
    if resized:
        print("не 58×64 (вписаны): %s" % resized)
    if missing:
        print("нет портретов: %s" % missing)
    return "портреты существ: %d из %d клеток" % (len(ids) - len(missing), max_id)


def build_units_map(raw):
    """Существа на карте: первый кадр спрайта как есть, индекс = id.

    Кадры НЕ уменьшаются: в игре спрайт существа на карте нарисован пиксель
    в пиксель (Pikeman — 46×60 при клетке 32×32, Titan — 38×48), и вписывание
    в квадрат 32×32 съедало больше половины деталей: на зуме вместо спрайта
    было видно мыло. Клетка таблицы — максимальный кадр, кадр лежит в ней
    **внизу по центру**: существо стоит на клетке, как в игре.
    """
    max_id = max(UNITS_MAP) + 1
    frames, missing = {}, []
    for cid, stem in sorted(UNITS_MAP.items()):
        path = None
        for d in UNITS_MAP_DIRS:
            candidate = os.path.join(raw, "units_map_" + d, "Avw%s.png" % stem)
            if os.path.exists(candidate):
                path = candidate
                break
        if path is not None and d == "bulwark":
            with Image.open(path) as image:
                frame = image.convert("RGBA")
                bbox = frame.getbbox()
                frame = frame.crop(bbox) if bbox else None
        else:
            frame = first_frame(path) if path is not None else None
        if frame is None:
            missing.append((cid, stem))
            continue
        frames[cid] = frame
    if missing:
        print("нет спрайтов на карте: %s" % missing)
    cell_w = max(f.width for f in frames.values())
    cell_h = max(f.height for f in frames.values())
    out = Image.new("RGBA", (cell_w * max_id, cell_h), (0, 0, 0, 0))
    for cid, frame in frames.items():
        out.paste(frame, (cid * cell_w + (cell_w - frame.width) // 2,
                          cell_h - frame.height), frame if cid < 186 else None)
    save(out, os.path.join(DATA, "units_map.png"))
    with open(os.path.join(DATA, "units_map.json"), "w", encoding="utf-8") as fh:
        json.dump({"cell_width": cell_w, "cell_height": cell_h,
                   "count": max_id,
                   "anchor": "bottom-center",
                   "index": "id существа из сейва",
                   "source": "heroes.thelazy.net Extracted/Sprites/UnitsMap/*; "
                             "vcmi-mods/horn-of-the-abyss (Bulwark)",
                   "files": {str(k): "Avw%s.png" % v
                             for k, v in sorted(UNITS_MAP.items())}},
                  fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write("\n")
    return "спрайты на карте: %d существ, клетка %d×%d" % (
        len(frames), cell_w, cell_h)


def hero_sheet(hid, raw):
    """Файл-лист спрайтов героя искомого класса (`AdventureHero`).

    На вики это `Ah<nn>b_.png` (второй вариант того же класса) и
    `Ah<nn>_.png` (первый); у `Ah21` есть только `Ah21.png`. Направление не
    важно — берётся один и тот же кадр (см. `build_hero_map`).
    """
    for name in ("Ah%02db_.png" % hid, "Ah%02d_.png" % hid,
                 "Ah%02d.png" % hid):
        path = os.path.join(raw, "hero_map", name)
        if os.path.exists(path):
            return path
    return None


def hero_map_frame(path):
    """Кадр «герой едет вбок» из листа анимаций.

    Лист — раскладка .def в 10 строк по равному шагу; нужный кадр в третьей
    строке: единственный в строке, герой сидит на коне боком. Остальные
    строки — кадры движения по восьми направлениям и вид спереди; они не
    нужны (на карте таймлапса герой не поворачивается).
    """
    im = Image.open(path).convert("RGBA")
    step = max(1, int(round(im.height / 10.0)))
    frame = im.crop((0, 2 * step, im.width, 3 * step))
    bbox = frame.split()[3].getbbox()
    return frame.crop(bbox) if bbox else None


def build_hero_map(raw):
    """Спрайты героев на карте: клетка = `hero_class` (0..21).

    В игре герой одного класса на карте выглядит одинаково, а класс — это
    байт `hero_class` из записи героя. Нумерация вики совпадает с ним:
    0–15 — восемь замков SoD по два класса, 16–17 — Conflux (Planeswalker и
    Elementalist), 18–19 — Cove, 20–21 — Factory. Классов Bulwark (22–23) на
    вики нет — у таких героев в кадре остаётся прежний кружок.
    """
    frames, missing = {}, []
    for hid in range(HERO_MAP_CLASSES):
        path = hero_sheet(hid, raw)
        frame = hero_map_frame(path) if path else None
        if frame is None:
            missing.append(hid)
            continue
        frames[hid] = frame
    if missing:
        print("нет спрайтов героев: классы %s" % missing)
    if not frames:
        # листов `AdventureHero` нет в сырье — берём уже собранную таблицу
        # `data/hero_map.png` и пересчитываем только якоря флагов
        return _hero_map_anchors_from_png()
    cell_w = max(f.width for f in frames.values())
    cell_h = max(f.height for f in frames.values())
    out = Image.new("RGBA", (cell_w * HERO_MAP_CLASSES, cell_h), (0, 0, 0, 0))
    anchors = {}
    for hid, frame in frames.items():
        out.paste(frame, (hid * cell_w + (cell_w - frame.width) // 2,
                          cell_h - frame.height), frame)
        # герой рисуется целой клеткой — якорь тоже в координатах клетки
        anchor = flag_anchor(frame)
        if anchor:
            anchors[hid] = [anchor[0] + (cell_w - frame.width) // 2,
                            anchor[1] + cell_h - frame.height]
    save(out, os.path.join(DATA, "hero_map.png"))
    with open(os.path.join(DATA, "hero_map.json"), "w", encoding="utf-8") as fh:
        json.dump({"cell_width": cell_w, "cell_height": cell_h,
                   "count": HERO_MAP_CLASSES,
                   "anchor": "bottom-center",
                   "index": "hero_class (байт из записи героя)",
                   "source": "heroes.thelazy.net Extracted/Sprites/AdventureHero"
                             " и .../AdventureHero/factory",
                   "files": {str(k): os.path.basename(hero_sheet(k, raw) or "")
                             for k in sorted(frames)},
                   "flag_anchors": anchors,
                   "flag_anchor_note": "класс -> [dx, dy]: над головой героя, "
                                       "где в игре висит его флаг",
                   "note": "кадр — третий в листе (герой на коне боком); "
                           "направление и вариант (b/без b) не важны"},
                  fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write("\n")
    return "спрайты героев: %d классов, клетка %d×%d" % (
        len(frames), cell_w, cell_h)


def _hero_map_anchors_from_png():
    """Пересчитать якоря флагов героев по готовой таблице `hero_map.png`.

    Нужно, когда листов `AdventureHero` в сырье нет (их скачивание — самый
    тяжёлый шаг выгрузки): таблица уже лежит в `data/`, и якоря считаются
    прямо по её клеткам.
    """
    png = os.path.join(DATA, "hero_map.png")
    meta_path = os.path.join(DATA, "hero_map.json")
    try:
        sheet = Image.open(png).convert("RGBA")
        with open(meta_path, encoding="utf-8") as fh:
            meta = json.load(fh)
    except (OSError, ValueError):
        print("нет таблицы героев (data/hero_map.png) — якоря не считаны")
        return "спрайты героев: без изменений"
    cell_w = int(meta.get("cell_width") or sheet.height)
    cell_h = int(meta.get("cell_height") or sheet.height)
    anchors = {}
    for cls in range(sheet.width // cell_w):
        cell = sheet.crop((cls * cell_w, 0, (cls + 1) * cell_w, cell_h))
        bbox = cell.split()[3].getbbox()
        if not bbox:
            continue
        anchor = flag_anchor(cell.crop(bbox))
        if anchor:
            anchors[cls] = [anchor[0] + bbox[0], anchor[1] + bbox[1]]
    meta["flag_anchors"] = anchors
    meta["flag_anchor_note"] = ("класс -> [dx, dy]: над головой героя, где "
                                "в игре висит его флаг (считано по готовой "
                                "таблице — листов AdventureHero в сырье не было)")
    with open(meta_path, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write("\n")
    return "спрайты героев: якоря флагов %d классов" % len(anchors)


def town_frame(path):
    """Первый кадр спрайта города.

    Часть файлов на вики — полоса кадров анимации (у Inferno 9 кадров по
    192 px, у Fortress 7 по 160): кадры равной ширины, между ними прозрачная
    колонка. Ширина кадра — конец первой группы прозрачных колонок; если
    прозрачных колонок нет, файл и есть один кадр (так у большинства).

    Возвращается кадр целиком по ширине (не обрезанный по альфе): спрайт
    города привязан к клетке низом и центром кадра, а не центром картинки —
    флаг и трубы смещают альфа-bbox в сторону.
    """
    im = Image.open(path).convert("RGBA")
    alpha = im.split()[3]
    px = alpha.load()
    w, h = im.size
    pitch = w
    run_end = None
    for x in range(w):
        empty = True
        for y in range(h):
            if px[x, y]:
                empty = False
                break
        if empty:
            run_end = x
        elif run_end is not None:
            pitch = run_end + 1
            break
    frame = im.crop((0, 0, pitch, h))
    bbox = frame.split()[3].getbbox()
    if not bbox:
        return None
    return frame.crop((0, 0, pitch, bbox[3]))


def build_town_sprites(raw):
    """Спрайты городов на карте: клетка = имя дефа города из сейва.

    В сейве у объекта города лежит ровно тот .def, который нарисовала игра —
    он уже учитывает, построен ли форт, цитадель или замок (AVCcasf0 — форт,
    AVCdunc0 — цитадель, AVCcasx0 — замок). Поэтому в таблице индексируется
    имя дефа, а не пара (замок, уровень форта): подставлять ничего не нужно.

    У Castle, Cove и Factory нашими буквами кончаются только частые варианты —
    есть и такие, которых на вики нет (например, цитадель Dungeon). У таких
    городов в кадре остаётся прежний квадрат цвета владельца.
    """
    src = os.path.join(raw, "town")
    frames = {}
    if os.path.isdir(src):
        for name in sorted(os.listdir(src)):
            if not name.lower().endswith(".png"):
                continue
            stem = os.path.splitext(name)[0].lower()
            if not stem.startswith(TOWN_PREFIXES):
                continue        # avcran*/avcneut* — не города (заглушки вики)
            path = os.path.join(src, name)
            if stem.startswith(("avcbul", "avcblwr")):
                # Один полный кадр из DEF, с исходной опорной точкой.
                with Image.open(path) as image:
                    frame = image.convert("RGBA")
            else:
                frame = town_frame(path)
            if frame is not None:
                frames[stem] = frame
    if not frames:
        print("нет спрайтов городов (raw/town/)")
        return "спрайты городов: 0"
    cell_w = max(f.width for f in frames.values())
    cell_h = max(f.height for f in frames.values())
    out = Image.new("RGBA", (cell_w * len(frames), cell_h), (0, 0, 0, 0))
    index = {}
    for i, (stem, frame) in enumerate(sorted(frames.items())):
        oy = cell_h - frame.height
        mask = None if stem.startswith(("avcbul", "avcblwr")) else frame
        out.paste(frame, (i * cell_w + (cell_w - frame.width) // 2, oy), mask)
        index[stem] = i
    save(out, os.path.join(DATA, "town_sprites.png"))
    with open(os.path.join(DATA, "town_sprites.json"), "w",
              encoding="utf-8") as fh:
        json.dump({"cell_width": cell_w, "cell_height": cell_h,
                   "count": len(index),
                   "anchor": "bottom-center",
                   "index": "имя дефа города из сейва (нижний регистр, без .def)",
                   "source": "heroes.thelazy.net Extracted/Sprites/"
                             "AdventureObjects1 и Extracted/Unknown (Factory); "
                             "файлы Avc<замок><форт>0.png; VCMI (Bulwark)",
                   "towns": index}, fh, ensure_ascii=False, indent=1,
                  sort_keys=True)
        fh.write("\n")
    return "спрайты городов: %d, клетка %d×%d" % (len(index), cell_w, cell_h)


def mine_frame(path):
    """Первый кадр спрайта шахты.

    Файлы на вики — полосы кадров анимации (мигание самоцветов, дым и т. п.):
    у меркурия 8 кадров по 128 px, у самоцветов 8 по 96. Кадры стоят с
    постоянным шагом, между ними прозрачная колонка; у части файлов (gold,
    forest) тень соседних кадров смыкается и прозрачных колонок нет вообще —
    тогда шаг берётся из ширины файла (96/128 делят её нацело).

    Кадр возвращается обрезанным по альфе: спрайт привязан к клетке низом
    и центром содержимого, а пустые поля ячейки в полосе не нужны.
    """
    im = Image.open(path).convert("RGBA")
    w, h = im.size
    alpha = im.split()[3]
    px = alpha.load()
    pitch = w
    for x in range(w):
        if all(px[x, y] == 0 for y in range(h)):
            pitch = x + 1
            break
    else:                       # прозрачных колонок нет — шаг из ширины
        pitch = 96 if w % 96 == 0 else (128 if w % 128 == 0 else w)
    frame = im.crop((0, 0, min(pitch, w), h))
    bbox = frame.split()[3].getbbox()
    if not bbox:
        return None
    return frame.crop(bbox)


def build_mines(raw):
    """Шахты на карте: клетка = (ресурс, террейн).

    В игре шахта нарисована по-разному на разных террейнах (снег на крыше,
    пальмы у лесопилки в песках и т. д.), а в сейве от шахты остаётся только
    тип ресурса — поэтому террейн берётся из клетки, на которой она стоит
    (см. `gm1anim.mine_map_sprite`). Раскладка — полоса 7×12 клеток в один
    ряд: индекс = `ресурс × 12 + номер террейна`, пустые клетки — «варианта
    нет».
    """
    src = os.path.join(raw, "mines")
    if not os.path.isdir(src):
        print("нет спрайтов шахт (raw/mines/)")
        return "шахты: 0"
    frames = {}
    for res, by_terrain in MINE_FILES.items():
        for terrain, name in by_terrain.items():
            path = os.path.join(src, name + ".png")
            if not os.path.exists(path):
                print("нет файла шахты: %s" % path)
                continue
            frame = mine_frame(path)
            if frame is not None:
                frames[(res, terrain)] = frame
    if not frames:
        return "шахты: 0"
    cell_w = max(f.width for f in frames.values())
    cell_h = max(f.height for f in frames.values())
    total = len(MINE_FILES) * len(MINE_TERRAINS)
    out = Image.new("RGBA", (cell_w * total, cell_h), (0, 0, 0, 0))
    index = {}
    for row, res in enumerate(MINE_FILES):
        index[res] = {}
        for col, terrain in enumerate(MINE_TERRAINS):
            frame = frames.get((res, terrain))
            if frame is None:
                continue
            cell = row * len(MINE_TERRAINS) + col
            x = cell * cell_w + (cell_w - frame.width) // 2
            out.paste(frame, (x, cell_h - frame.height), frame)
            index[res][terrain] = cell
    save(out, os.path.join(DATA, "mine_sprites.png"))
    with open(os.path.join(DATA, "mine_sprites.json"), "w",
              encoding="utf-8") as fh:
        json.dump({"cell_width": cell_w, "cell_height": cell_h,
                   "columns": len(MINE_TERRAINS),
                   "terrains": list(MINE_TERRAINS),
                   "anchor": "bottom-center",
                   "index": "ресурс × columns + номер террейна",
                   "fallback": "grass (если варианта для террейна нет)",
                   "source": "heroes.thelazy.net Extracted/Sprites/"
                             "AdventureObjects2 (файлы Avm*.png)",
                   "mines": index}, fh, ensure_ascii=False, indent=1,
                  sort_keys=True)
        fh.write("\n")
    return "шахты: %d вариантов, клетка %d×%d" % (len(frames), cell_w, cell_h)


def build_flags(raw):
    """Флаги игроков: клетка = номер цвета (0 — красный … 7 — розовый).

    Источник — `Itgflgsm.png` с `Extracted/Sprites/AdventureFlags`: восемь
    полотнищ по 13×20 с древком в порядке цветов игроков. В игре флаг
    рисуется на городах, шахтах и жилищах, поэтому в таймлапсе он заменяет
    прежнюю цветную полоску под объектом.
    """
    path = os.path.join(raw, "flags", "Itgflgsm.png")
    if not os.path.exists(path):
        print("нет флагов (raw/flags/Itgflgsm.png)")
        return "флаги: 0"
    im = Image.open(path).convert("RGBA")
    cw, ch = FLAG_CELL
    count = im.width // cw
    out = Image.new("RGBA", (cw * count, ch), (0, 0, 0, 0))
    for i in range(count):
        out.paste(im.crop((i * cw, 0, (i + 1) * cw, ch)), (i * cw, 0))
    save(out, os.path.join(DATA, "flags.png"))
    with open(os.path.join(DATA, "flags.json"), "w",
              encoding="utf-8") as fh:
        json.dump({"cell_width": cw, "cell_height": ch, "count": count,
                   "anchor": "bottom-center",
                   "index": "номер цвета игрока (0 красный … 7 розовый)",
                   "source": "heroes.thelazy.net Extracted/Sprites/"
                             "AdventureFlags (Itgflgsm.png)"}, fh,
                  ensure_ascii=False, indent=1, sort_keys=True)
        fh.write("\n")
    return "флаги: %d по %d×%d" % (count, cw, ch)


def build_dwellings(raw):
    """Жилища на карте: клетка = имя дефа из сейва (`avgpike0`, …).

    Как и у городов, в сейве лежит ровно тот .def, который нарисовала игра,
    поэтому таблица индексируется именем дефа, а не парой (замок, уровень).
    Файлы берутся со страниц AdventureObjects1/3 вики — по файлу на деф
    (у HotA-жилищ, которых на вики нет — Couatl, Dreadnought, Gunslinger, —
    снимки жилищ с Extracted/Unknown лежат в raw под именем дефа).
    """
    src = os.path.join(raw, DWELLING_DIR)
    if not os.path.isdir(src):
        print("нет спрайтов жилищ (raw/%s/)" % DWELLING_DIR)
        return "жилища: 0"
    frames = {}
    for name in sorted(os.listdir(src)):
        if not name.lower().endswith(".png"):
            continue
        stem = os.path.splitext(name)[0].lower()
        frame = sprite_frame(os.path.join(src, name))
        if frame is not None:
            frames[stem] = frame
    if not frames:
        return "жилища: 0"
    cell_w = max(f.width for f in frames.values())
    cell_h = max(f.height for f in frames.values())
    out = Image.new("RGBA", (cell_w * len(frames), cell_h), (0, 0, 0, 0))
    index = {}
    for i, (stem, frame) in enumerate(sorted(frames.items())):
        oy = cell_h - frame.height
        out.paste(frame, (i * cell_w + (cell_w - frame.width) // 2, oy), frame)
        index[stem] = i
    save(out, os.path.join(DATA, "dwelling_sprites.png"))
    with open(os.path.join(DATA, "dwelling_sprites.json"), "w",
              encoding="utf-8") as fh:
        json.dump({"cell_width": cell_w, "cell_height": cell_h,
                   "count": len(index),
                   "anchor": "bottom-center",
                   "index": "имя дефа жилища из сейва (нижний регистр, без .def)",
                   "source": "heroes.thelazy.net Extracted/Sprites/"
                             "AdventureObjects1 и AdventureObjects3, плюс "
                             "Extracted/Unknown (HotA-жилища без спрайта)",
                   "dwellings": index}, fh, ensure_ascii=False, indent=1,
                  sort_keys=True)
        fh.write("\n")
    return "жилища: %d, клетка %d×%d" % (len(index), cell_w, cell_h)


def build_objects(raw):
    """Важные объекты карты: сокровищницы, утопия, «качалки» и врата.

    Клетка — имя дефа из сейва (`avxbnk60`, `avsmarl`, …). Источники
    кадров с вики указаны в data/README.md. Флаг не нужен: у этих
    объектов нет владельца.
    """
    src = os.path.join(raw, OBJECT_DIR)
    if not os.path.isdir(src):
        print("нет спрайтов объектов (raw/%s/)" % OBJECT_DIR)
        return "объекты: 0"
    frames = {}
    for name in sorted(os.listdir(src)):
        if not name.lower().endswith(".png"):
            continue
        stem = os.path.splitext(name)[0].lower()
        if stem not in OBJECT_NAMES:
            continue            # не «важный объект» — не рисуем
        frame = sprite_frame(os.path.join(src, name),
                             MONOLITH_ENTRANCE_WIDTHS.get(stem))
        if frame is not None:
            frames[stem] = frame
    if not frames:
        return "объекты: 0"
    cell_w = max(f.width for f in frames.values())
    cell_h = max(f.height for f in frames.values())
    out = Image.new("RGBA", (cell_w * len(frames), cell_h), (0, 0, 0, 0))
    index, names, kinds = {}, {}, {}
    for i, (stem, frame) in enumerate(sorted(frames.items())):
        out.paste(frame, (i * cell_w + (cell_w - frame.width) // 2,
                          cell_h - frame.height), frame)
        index[stem] = i
        en, ru = OBJECT_NAMES[stem]
        names[stem] = {"en": en, "ru": ru}
        kinds[stem] = object_kind(stem)
    save(out, os.path.join(DATA, "object_sprites.png"))
    with open(os.path.join(DATA, "object_sprites.json"), "w",
              encoding="utf-8") as fh:
        json.dump({"cell_width": cell_w, "cell_height": cell_h,
                   "count": len(index),
                   "anchor": "bottom-center",
                   "index": "имя дефа объекта из сейва (нижний регистр, без .def)",
                   "source": "heroes.thelazy.net Extracted/Sprites/"
                             "AdventureObjects3 (HotA)",
                   "kinds": kinds,
                   "names": names,
                   "objects": index}, fh, ensure_ascii=False, indent=1,
                  sort_keys=True)
        fh.write("\n")
    return "важные объекты: %d, клетка %d×%d" % (len(index), cell_w, cell_h)


def append_frames(raw, kind):
    """Дописать в конец готовой таблицы клетки, которых в ней ещё нет.

    Пересобрать таблицу целиком нельзя: полной выгрузки вики в репозитории
    нет (68 жилищ, 26 объектов), а добавлять приходится по одной-две иконки
    (например, жилища Башни, которых раньше не было в таблице). Поэтому
    старые клетки остаются на своих местах — индексы в json не меняются, —
    а новые дописываются в конец.

    `kind` — `dwellings` или `objects`: для жилищ считается якорь флага, для
    объектов берутся имя и категория из `OBJECT_NAMES`.
    """
    if kind == "dwellings":
        png, meta_path = (os.path.join(DATA, "dwelling_sprites.png"),
                          os.path.join(DATA, "dwelling_sprites.json"))
        src = os.path.join(raw, DWELLING_DIR)
    elif kind == "objects":
        png, meta_path = (os.path.join(DATA, "object_sprites.png"),
                          os.path.join(DATA, "object_sprites.json"))
        src = os.path.join(raw, OBJECT_DIR)
    else:
        raise ValueError("append не умеет %r" % kind)
    if not os.path.isdir(src):
        print("нет спрайтов (raw/%s/)" % kind)
        return "%s: 0" % kind
    with open(meta_path, encoding="utf-8") as fh:
        meta = json.load(fh)
    key = "dwellings" if kind == "dwellings" else "objects"
    index = dict(meta.get(key) or {})
    cell_w = int(meta["cell_width"])
    cell_h = int(meta["cell_height"])
    frames = {}
    for name in sorted(os.listdir(src)):
        if not name.lower().endswith(".png"):
            continue
        stem = os.path.splitext(name)[0].lower()
        if stem in index:
            continue
        if kind == "objects" and stem not in OBJECT_NAMES:
            continue
        frame = sprite_frame(os.path.join(src, name),
                             MONOLITH_ENTRANCE_WIDTHS.get(stem))
        if frame is None:
            continue
        if frame.width > cell_w or frame.height > cell_h:
            print("%s: не влезает в клетку %d×%d" % (stem, cell_w, cell_h))
            continue
        frames[stem] = frame
    if not frames:
        return "%s: новых нет" % kind
    atlas = Image.open(png).convert("RGBA")
    count = len(index)
    out = Image.new("RGBA", (cell_w * (count + len(frames)), cell_h),
                    (0, 0, 0, 0))
    out.paste(atlas.crop((0, 0, cell_w * count, cell_h)), (0, 0))
    names = dict(meta.get("names") or {})
    kinds = dict(meta.get("kinds") or {})
    for stem, frame in sorted(frames.items()):
        i = count + list(sorted(frames)).index(stem)
        ox = cell_w - frame.width
        oy = cell_h - frame.height
        out.paste(frame, (i * cell_w + ox // 2, oy), frame)
        index[stem] = i
        if kind != "dwellings":
            en, ru = OBJECT_NAMES[stem]
            names[stem] = {"en": en, "ru": ru}
            kinds[stem] = object_kind(stem)
    save(out, png)
    meta["count"] = len(index)
    meta[key] = index
    if kind != "dwellings":
        meta["names"] = names
        meta["kinds"] = kinds
    with open(meta_path, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write("\n")
    return "%s: +%d (%d)" % (kind, len(frames), len(index))


def build_vwsymbol(raw):
    """Иконки «просмотра мира» (VwSymbol.def) для мелкого масштаба.

    В игре на каждого игрока приходится свой набор иконок шахт: на вики они
    лежат **отдельным файлом на пару (шахта, цвет)** —
    `VwSymbol.VwSym<тип><цвет>.H3sprite.png` на странице `Misc resources`.
    Брать их оттуда, а не резать общую полосу `Vwsymbol.png`, пришлось после
    того, как выяснилось, что полоса склеена с разным шагом: у первого
    набора иконки через 22 px, у остальных — через 219/9, и нарезка по
    среднему шагу съезжала на пол-иконки у каждого следующего цвета (город
    попадал на флаг, шахта — на соседнюю шахту).

    В файле иконка 27×16 с прозрачными полями; обрезаем по альфе и ставим
    в клетку 16×16 низом (в игре иконка стоит на клетке).

    Цвета идут в порядке игроков: 0 красный, 1 синий, 2 жёлтый, 3 зелёный,
    4 оранжевый, 5 фиолетовый, 6 бирюзовый, 7 розовый, 8 — нейтральный
    (ничейная шахта).
    """
    src = os.path.join(raw, VWSYMBOL_DIR)
    if not os.path.isdir(src):
        print("нет иконок просмотра мира (raw/%s/)" % VWSYMBOL_DIR)
        return "иконки просмотра мира: 0"
    icons = {}
    for color, suffix in enumerate(VWSYMBOL_COLORS):
        for resource in VWSYMBOL_ICONS:
            letter = VWSYMBOL_LETTERS[resource.replace("mine_", "")]
            name = "%s.VwSym%s%s.H3sprite.png" % (VWSYMBOL_PREFIX, letter,
                                                  suffix)
            path = os.path.join(src, name)
            if not os.path.exists(path):
                print("нет иконки %s" % name)
                continue
            icon = Image.open(path).convert("RGBA")
            bbox = icon.split()[3].getbbox()
            if bbox:
                icon = icon.crop(bbox)
            icons[(color, resource)] = icon
    if not icons:
        return "иконки просмотра мира: 0"
    # Клетка — по самой большой иконке: у вики они не квадратные (щит с
    # тенью — 22×15), и вписывать их в 16×16 значило бы сжать вдвое.
    cell_w = max(i.width for i in icons.values())
    cell_h = max(i.height for i in icons.values())
    count = VWSYMBOL_PER_PLAYER * VWSYMBOL_PLAYERS
    out = Image.new("RGBA", (count * cell_w, cell_h), (0, 0, 0, 0))
    for (color, resource), icon in icons.items():
        i = VWSYMBOL_ICONS.index(resource)
        out.paste(icon, (color * VWSYMBOL_PER_PLAYER * cell_w + i * cell_w
                         + (cell_w - icon.width) // 2,
                         cell_h - icon.height), icon)
    save(out, os.path.join(DATA, "vwsymbol.png"))
    with open(os.path.join(DATA, "vwsymbol.json"), "w",
              encoding="utf-8") as fh:
        json.dump({"cell_width": cell_w, "cell_height": cell_h,
                   "count": count,
                   "per_player": VWSYMBOL_PER_PLAYER,
                   "players": VWSYMBOL_PLAYERS,
                   "icons": [name for name in VWSYMBOL_ICONS],
                   "index": "цвет игрока × per_player + номер иконки; "
                            "последний набор (players - 1) — нейтральный",
                   "anchor": "bottom-center",
                   "source": "heroes.thelazy.net «Misc resources» "
                             "(VwSymbol.VwSym*.H3sprite.png)"},
                  fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write("\n")
    return "иконки просмотра мира: %d по %d×%d" % (len(icons), cell_w, cell_h)


def build_vwmarks(raw):
    """Значки «просмотра мира» для мелкого масштаба: флаг, щит, звезда.

    В игре на мелком масштабе города — флажки, герои — щиты, артефакты —
    звёздочки (кадры `VwSymbol.def`). На вики они лежат одной полосой
    `Vwsymbol.png`, отдельными файлами только иконки шахт (см.
    `build_vwsymbol`). Полосу режем по таблице позиций: у первых наборов шаг
    неровный (см. `VWMARKS_FLAGS`), и нарезка по среднему шагу давала сдвиг.

    Готовая таблица: 20×16 клетка, флаг и щит в девяти цветах (8 игроков +
    нейтральный, как у иконок шахт), звезда одна. В клетке значок стоит
    низом по центру: в игре он тоже стоит на клетке. Порядок — парами:
    клетка = цвет × 2 + (0 — флаг, 1 — щит), звезда — последняя (`18`).
    """
    path = os.path.join(raw, VWMARKS_DIR, VWMARKS_FILE)
    if not os.path.exists(path):
        print("нет полосы значков (raw/%s/%s)" % (VWMARKS_DIR, VWMARKS_FILE))
        return "значки просмотра мира: 0"
    strip = Image.open(path).convert("RGBA")
    w, h = VWMARKS_ICON
    icons = []
    for x in VWMARKS_FLAGS:
        icons.append(strip.crop((x, 0, x + w, h)))              # флаг
        icons.append(strip.crop((x + w, 0, x + 2 * w, h)))      # щит
    icons.append(strip.crop((VWMARKS_STAR[0], 0, VWMARKS_STAR[1], h)))
    cell_w, cell_h = VWMARKS_CELL
    out = Image.new("RGBA", (len(icons) * cell_w, cell_h), (0, 0, 0, 0))
    for i, icon in enumerate(icons):
        bbox = icon.split()[3].getbbox()
        if bbox:
            icon = icon.crop(bbox)
        out.paste(icon, (i * cell_w + (cell_w - icon.width) // 2,
                         cell_h - icon.height), icon)
    save(out, os.path.join(DATA, "vwmarks.png"))
    with open(os.path.join(DATA, "vwmarks.json"), "w",
              encoding="utf-8") as fh:
        json.dump({"cell_width": cell_w, "cell_height": cell_h,
                   "count": len(icons),
                   "kinds": [name for name in VWMARKS_KINDS],
                   "per_color": VWMARKS_PER_COLOR,
                   "players": len(VWMARKS_FLAGS),
                   "index": "цвет × per_color + (0 — флаг, 1 — щит); "
                            "цвет 0…7 — игроки, последний — нейтральный; "
                            "звезда — последняя клетка",
                   "anchor": "bottom-center",
                   "source": "heroes.thelazy.net Vwsymbol.png "
                             "(кадры VwSymbol.def)"},
                  fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write("\n")
    return "значки просмотра мира: %d клеток %d×%d" % (len(icons), cell_w,
                                                       cell_h)


def build_spell_scroll(raw):
    """Свиток с заклинанием: клетка = id заклинания, которое лежит в свитке.

    В игре на иконке свитка нарисовано его заклинание, но отдельной выгрузки
    «свиток с заклинанием N» на вики нет. Берём её из того же спрайтпака —
    `Spellbon.png` (SoD): полоса 58×64, клетка `i` — заклинание с id `i`.
    Сверено по именам из `data/spells.json`: 16 — Ice Bolt, 24 — Death Ripple,
    27 — Shield, 64 — Remove Obstacle, 65 — Clone и т.д.
    """
    sheet = Image.open(os.path.join(raw, "Spellbon.png")).convert("RGBA")
    cw, ch = CELL_SCROLL
    count = sheet.width // cw
    save(sheet, os.path.join(DATA, "spell_scroll.png"))
    with open(os.path.join(DATA, "spell_scroll.json"), "w",
              encoding="utf-8") as fh:
        json.dump({"cell_width": cw, "cell_height": ch,
                   "count": count,
                   "index": "id заклинания в свитке (`sub` артефакта 1)",
                   "source": "heroes.thelazy.net Extracted/Sprites/Spellbon.png",
                   "note": "у SoD 70 заклинаний (id 0..69) — ровно столько клеток"},
                  fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write("\n")
    return "свитки с заклинанием: %d клеток" % count


def build_hero_portraits(raw):
    """Портреты героев 58×64: клетка = hero_id."""
    cw, ch = CELL_PORTRAIT
    out = Image.new("RGBA", (cw * HERO_PORTRAITS, ch), (0, 0, 0, 0))
    missing = []
    for cid in range(HERO_PORTRAITS):
        name = hero_portrait_file(cid)
        path = os.path.join(raw, "portraits", name or "")
        if not name or not os.path.exists(path):
            missing.append(name)
            continue
        out.paste(Image.open(path).convert("RGBA"), (cid * cw, 0))
    save(out, os.path.join(DATA, "hero_portraits.png"))
    if missing:
        print("нет портретов героев: %s" % missing)
    with open(os.path.join(DATA, "heroes.json"), "w", encoding="utf-8") as fh:
        json.dump({
            "cell_width": cw, "cell_height": ch,
            "count": HERO_PORTRAITS,
            "per_class": 8,
            "classes": list(HERO_CLASSES),
            "index": "hero_id",
            "source": "heroes.thelazy.net Extracted/Sprites/Portraits",
            "note": "портреты героев кампаний: id 144–155",
        }, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    return "портреты героев: %d" % HERO_PORTRAITS


def build_hero_ui(raw):
    """Фон окна героя и таблицы иконок первичных/вторичных навыков.

    В таблицу `Secsk32` добавляются три клетки в конец — иконки навыка Runes
    (HotA, id 29) по уровням Basic/Advanced/Expert. В самой выгрузке
    `Secsk32.png` их нет (она кончается на Interference), и без них в окне
    героя слот Runes оставался пустым. Иконки 32×32 берутся с вики
    (`<уровень>_Runes_small.png`) и кладутся ровно туда, где их ждёт формула
    `1 + 3 * id + уровень`, то есть клетки 88, 89, 90.
    """
    dst = os.path.join(DATA, "hero_ui")
    save(Image.open(os.path.join(raw, "heroscr3_full.png")).convert("RGB"),
         os.path.join(dst, "heroqscr.png"))
    save(Image.open(os.path.join(raw, "Pskil32.png")).convert("RGBA"),
         os.path.join(dst, "pskill.png"))
    secskill = Image.open(os.path.join(raw, "Secsk32.png")).convert("RGBA")
    runes = [os.path.join(raw, "runes", "%s_Runes_small.png" % level)
             for level in RUNES_LEVELS]
    if all(os.path.exists(p) for p in runes):
        first = RUNES_SKILL * 3 + 1
        cells = len(RUNES_LEVELS)
        sheet = Image.new("RGBA", ((first + cells) * 32, 32), (0, 0, 0, 0))
        sheet.paste(secskill, (0, 0))
        for i, path in enumerate(runes):
            icon = Image.open(path).convert("RGBA")
            sheet.paste(icon, ((first + i) * 32, 0))
        secskill = sheet
    else:
        print("нет иконок Runes (raw/runes/*_Runes_small.png)")
    save(secskill, os.path.join(dst, "secskill.png"))
    return "окно героя: фон и иконки навыков"


POPUP_UI_CORNER = 20
POPUP_UI_BORDER = 14
POPUP_UI_TINT = 0.72


def build_popup_ui(raw):
    """Подложка попапов: рамка 9-slice и кожаная текстура внутри.

    Обе картинки — с вики, страница `Extracted/UI/Back` (в
    `Extracted/Sprites` рамок нет вообще). `Recq320.png` (320×320) — игровая
    рамка диалога: угол с золотым орнаментом на синей полосе 20×20, сама
    полоса 14 px, края однородные (их можно тянуть и тайлить).
    `Diboxbck.png` (256×256) — кожа из диалогового окна, бесшовная: разрыв
    на стыке 7.0 при среднем шаге текстуры 6.9, так что тайлинг не даёт
    видимого шва. Центр при отрисовке затемняется до тона рамки
    (`popup_canvas.fill_image`), а не здесь: файл — исходная текстура.
    """
    dst = os.path.join(DATA, "popup_ui")
    frame_path = os.path.join(raw, "Recq320.png")
    fill_path = os.path.join(raw, "Diboxbck.png")
    for path in (frame_path, fill_path):
        if not os.path.exists(path):
            raise SystemExit("нет файла подложки: %s" % path)
    frame = Image.open(frame_path).convert("RGBA")
    fill = Image.open(fill_path).convert("RGBA")
    save(frame, os.path.join(dst, "frame.png"))
    save(fill, os.path.join(dst, "fill.png"))
    with open(os.path.join(dst, "popup_ui.json"), "w",
              encoding="utf-8") as fh:
        json.dump({
            "corner": POPUP_UI_CORNER,
            "border": POPUP_UI_BORDER,
            "tint": POPUP_UI_TINT,
            "frame": "frame.png",
            "fill": "fill.png",
            "index": "9-slice: угол corner×corner, полоса border; центр — тайлинг fill",
            "tint_index": "яркость центра относительно исходной текстуры",
            "source": "heroes.thelazy.net Extracted/UI/Back: Recq320.png, Diboxbck.png",
        }, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    return "подложка попапа: рамка %d×%d, кожа %d×%d" % (
        frame.width, frame.height, fill.width, fill.height)


HERO_MODES = {
    "backpack.png": "Bkpack.png",
    "spellbook.png": "Spelbk2.png",
    "spells.png": "Spells.png",
}


def build_hero_modes(raw):
    """Второй и третий режимы попапа героя: рюкзак и книга заклинаний.

    Всё — с вики (страницы `Extracted/Unknown` и `Extracted/UI`), имена
    файлов в сырье — как на вики, в `data/hero_modes/` — по смыслу:

      * `Bkpack.png` (369×369) — подложка рюкзака: ровно 8×8 слотов по 46 px;
      * `Spelbk2.png` (800×600) — разворот книги заклинаний: две страницы и
        четыре закладки школ внизу;
      * `Spells.png` (4645×59) — полоса иконок заклинаний, 70 клеток с шагом
        4645/70 = 66.36 px (нецелый: в json пишется `spell_cells`/`pitch`,
        а не режется по целому).

Рамки школ (`SplevA/F/E/W`) не берутся: по решению человека 2026-12-08
они из книги убраны совсем.

    Попап книги собирается из страниц: `book_box` — границы книги в спрайте
    (обложка, мраморная рамка окна и каменный стол обрезаются), `book_scale`
    — увеличение всего попапа (1.5), `page_pad` — поля внутри страницы под
    записи, `pages`/`gap` — геометрия сетки в координатах спрайта.

    Сетка записей — 5 столбцов, медальон сверху, текст под ним (просьба
    2026-12-09): `columns` — сколько столбцов в сетке, `scales` — насколько
    ужимать запись длинному списку, `name_char_px`/`name_min`/`name_max` —
    шрифт названия от ширины колонки, `rows` — сколько строк должно влезать
    в страницу (выше этого ячейка не растёт), `gap` — промежутки сетки в
    координатах спрайта (по вертикали вдвое меньше, чем по горизонтали).
    """
    book_box = (68, 44, 737, 452)
    book_scale = 1.5
    dst = os.path.join(DATA, "hero_modes")
    for name, source in HERO_MODES.items():
        path = os.path.join(raw, source)
        if not os.path.exists(path):
            raise SystemExit("нет файла режима героя: %s" % path)
        save(Image.open(path).convert("RGBA"), os.path.join(dst, name))
    spells = Image.open(os.path.join(raw, "Spells.png"))
    pack = Image.open(os.path.join(raw, "Bkpack.png"))
    with open(os.path.join(dst, "hero_modes.json"), "w",
              encoding="utf-8") as fh:
        json.dump({
            "backpack_cells": 8,
            "backpack_cell": round(pack.width / 8.0, 2),
            "spell_cells": 70,
            "spell_pitch": round(spells.width / 70.0, 3),
            "spell_height": spells.height,
            "columns": [5, 6],
            "name_char_px": 7.7,
            "name_min": 9,
            "name_max": 18,
            "scales": [1.0, 0.95, 0.9, 0.85, 0.8, 0.75, 0.7, 0.65, 0.6],
            "rows": 7,
            "gap": [6, 3],
            "icon_cells": 70,
            "icon_seam_window": 8,
            "icon_aspect": 1.38,
            "book_box": list(book_box),
            "book_scale": book_scale,
            "page_pad": [20, 12],
            "pages": [[70, 46, 392, 450], [402, 46, 735, 450]],
            "index": "spells.png — полоса 70 иконок; клетка режется по «швам» "
                     "(минимум непрозрачных пикселей у round(i * pitch))",
            "source": "heroes.thelazy.net: Bkpack.png, Spelbk2.png, Spells.png",
        }, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    return "режимы героя: рюкзак %d×%d, книга %d×%d (страницы ×%s)" % (
        pack.width, pack.height,
        round((book_box[2] - book_box[0]) * book_scale),
        round((book_box[3] - book_box[1]) * book_scale), book_scale)


STEPS = (("popup_ui", build_popup_ui),
         ("hero_modes", build_hero_modes),
         ("artifacts", build_art_icons),
         ("units_portraits", build_units_portraits),
         ("units_map", build_units_map),
         ("hero_portraits", build_hero_portraits),
         ("spell_scroll", build_spell_scroll),
         ("hero_ui", build_hero_ui),
         ("hero_map", build_hero_map),
         ("town_sprites", build_town_sprites),
         ("dwellings", build_dwellings),
         ("objects", build_objects),
         ("mines", build_mines),
         ("flags", build_flags),
         ("vwsymbol", build_vwsymbol),
         ("vwmarks", build_vwmarks))
STEP_TITLES = {"popup_ui": "подложка попапа",
               "hero_modes": "режимы героя (рюкзак/книга)",
               "artifacts": "артефакты", "units_portraits": "портреты существ",
               "units_map": "существа на карте",
               "hero_portraits": "портреты героев",
               "spell_scroll": "свитки с заклинанием",
               "hero_ui": "окно героя",
               "hero_map": "герои на карте",
               "town_sprites": "города на карте",
               "dwellings": "жилища на карте",
               "objects": "важные объекты",
               "mines": "шахты на карте",
               "flags": "флаги игроков",
               "vwsymbol": "иконки просмотра мира",
               "vwmarks": "значки городов/героев/артефактов"}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raw", default=os.environ.get("H3_SPRITES_RAW"),
                    help="каталог с сырыми файлами вики (raw/)")
    ap.add_argument("--check", action="store_true",
                    help="только проверить, что готовые файлы на месте")
    ap.add_argument("--only", default=None,
                    help="собрать только эти шаги (через запятую: %s) — "
                         "удобно, когда скачана лишь часть выгрузки"
                         % ", ".join(name for name, _ in STEPS))
    ap.add_argument("--append", default=None,
                    help="дописать в конец готовой таблицы только новые "
                         "клетки (dwellings, objects) — когда надо добавить "
                         "пару иконок, а полной выгрузки вики под рукой нет")
    args = ap.parse_args(argv)
    if args.check:
        need = [os.path.join(DATA, "popup_ui", "frame.png"),
                os.path.join(DATA, "popup_ui", "fill.png"),
                os.path.join(DATA, "popup_ui", "popup_ui.json"),
                os.path.join(DATA, "hero_modes", "backpack.png"),
                os.path.join(DATA, "hero_modes", "spellbook.png"),
                os.path.join(DATA, "hero_modes", "spells.png"),
                os.path.join(DATA, "hero_modes", "hero_modes.json"),
                os.path.join(DATA, "spells_meta.json"),
                os.path.join(DATA, "art_icons", "lock.png"),
                os.path.join(DATA, "units_portraits.png"),
                os.path.join(DATA, "units_map.png"),
                os.path.join(DATA, "units_map.json"),
                os.path.join(DATA, "hero_portraits.png"),
                os.path.join(DATA, "spell_scroll.png"),
                os.path.join(DATA, "spell_scroll.json"),
                os.path.join(DATA, "heroes.json"),
                os.path.join(DATA, "hero_map.png"),
                os.path.join(DATA, "hero_map.json"),
                os.path.join(DATA, "town_sprites.png"),
                os.path.join(DATA, "town_sprites.json"),
                os.path.join(DATA, "mine_sprites.png"),
                os.path.join(DATA, "mine_sprites.json"),
                os.path.join(DATA, "dwelling_sprites.png"),
                os.path.join(DATA, "dwelling_sprites.json"),
                os.path.join(DATA, "object_sprites.png"),
                os.path.join(DATA, "object_sprites.json"),
                os.path.join(DATA, "flags.png"),
                os.path.join(DATA, "flags.json"),
                os.path.join(DATA, "flag_masks.json"),
                os.path.join(DATA, "vwsymbol.png"),
                os.path.join(DATA, "vwsymbol.json"),
                os.path.join(DATA, "vwmarks.png"),
                os.path.join(DATA, "vwmarks.json"),
                os.path.join(DATA, "hero_ui", "heroqscr.png"),
                os.path.join(DATA, "hero_ui", "pskill.png"),
                os.path.join(DATA, "hero_ui", "secskill.png")]
        bad = [p for p in need if not os.path.exists(p)]
        for p in bad:
            print("нет файла: %s" % p)
        return 1 if bad else 0
    if not args.raw or not os.path.isdir(args.raw):
        print("нужен каталог с сырьём: --raw /path/to/raw", file=sys.stderr)
        return 2
    if args.append:
        for kind in [s.strip() for s in args.append.split(",") if s.strip()]:
            print("%-20s %s" % (STEP_TITLES.get(kind, kind),
                                 append_frames(args.raw, kind)))
        return 0
    steps = STEPS
    if args.only:
        wanted = {s.strip() for s in args.only.split(",") if s.strip()}
        unknown = wanted - {name for name, _ in STEPS}
        if unknown:
            print("неизвестный шаг: %s" % ", ".join(sorted(unknown)),
                  file=sys.stderr)
            return 2
        steps = [(name, fn) for name, fn in STEPS if name in wanted]
    for name, fn in steps:
        print("%-20s %s" % (STEP_TITLES[name], fn(args.raw)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
