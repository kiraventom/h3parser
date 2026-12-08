#!/usr/bin/env python3
"""town_buildings — постройки города: что построено, чем рисуется, что даёт прирост.

Маска зданий в записи города (`SAVE_FORMAT.md` §9b) — это 44 бита, по биту на
постройку. Окну города нужно из них три вещи: иконка 58×64 (как на экране
города — `data/building_icons.png`), «построено/нет» и вклад в недельный
прирост.

Раскладка по строкам (решение человека 2026-12-07):

  1. экономика — деревня…капитолий, рынок, амбар, особое здание;
  2. прирост — форт…замок, орды, кузница;
  3. магия — гильдия магов, особое магическое (Library в Башне, Mana Vortex
     в Тёмнице);
  4. уникальные — остальные особые здания и Грааль;
  5. жилища — 7 (у Factory 8) уровней.

Имена файлов иконок — со страницы вики `Extracted/Sprites/BuildingIcons`
(и её подстраницы `/factory`); они же индексы `data/building_icons.png`,
собирает `tools/gen_building_icons.py`. Пары «бит → файл» выписаны руками:
в сейве имён нет, а изображение игры выбирает по своему набору.

Какие биты к чему в игре: `game.json`, `mapobjects.json` H3 и `SAVE_FORMAT.md`
§9b — гильдии 0–4, таверна 5, верфь 6, форт/цитадель/замок 7–9,
деревня/ратуша/городская/капитолий 10–13, рынок 14, амбар 15, кузница 16,
особые 17 и 21–23, орды 18–19 и 24–25, Грааль 26, жилища 30–36 и 37–43
(у Factory 44–45).

Что осталось незаполненным: HotA-города (Cove, Factory, Bulwark) — их иконки
на вики в подстранице `/factory` лежат под именами, которые не читаются
однозначно (`cadb`, `cat`, `fnd`, `gnt`, `man`, `ran`, `srp`, `wtc`), поэтому
у них рисуются пустые клетки. Амбар (Silo) и кузница у Rampart, Башни и
Тёмницы тоже пока без иконок.
"""
import gm1anim

#: Бит-цепочка → имя ключа: «высший построенный» рисуется одной иконкой.
CHAINS = {
    "hall": (10, 11, 12, 13),
    "fort": (7, 8, 9),
    "guild": (0, 1, 2, 3, 4),
}

#: Строки города (без жилищ): (ключ, биты, обязательные биты)
ROWS = (
    ("economy", (("hall", None), ("market", (14,)), ("silo", (15,)),
                 ("special1", (17,)))),
    ("growth", (("fort", None), ("horde1", (18, 19)), ("horde2", (24, 25)),
                ("smith", (16,)))),
    ("magic", (("guild", None), ("special_magic", (22,)))),
    ("unique", (("special2", (21,)), ("special3", (23,)), ("grail", (26,)))),
)

#: Иконки по (город, ключ): строка — иконка; кортеж — варианты по уровню.
ICONS = {
    "Castle": {
        "hall": ("bocshal1", "bocshal2", "bocshal3", "bocshal4"),
        "fort": ("bocscas1", "bocscas2", "bocscas3"),
        "guild": ("bocsmag1", "bocsmag2", "bocsmag3", "bocsmag4"),
        "tavern": "bocstav1", "ship": "bocsdock", "market": "bocsmrk1",
        "silo": "bocsmrk2", "smith": "bocsblak", "grail": "bocsholy",
    },
    "Rampart": {
        "hall": ("borhal1", "borhal2", "borhal3", "borhal4"),
        "fort": ("borcas1", "borcas2", "borcas3"),
        "guild": ("bormag1", "bormag2", "bormag3", "bormag4", "bormag5"),
        "tavern": "bortav", "market": "bormrk1", "grail": "borholy",
    },
    "Inferno": {
        "hall": ("boihal1", "boihal2", "boihal3", "boihal4"),
        "fort": ("boicas1", "boicas2", "boicas3"),
        "guild": ("boimag1", "boimag2", "boimag3", "boimag4", "boimag5"),
        "tavern": "boitav", "market": "boimrk1", "silo": "boimrk2",
        "smith": "boiblak", "grail": "boiholy",
    },
    "Necropolis": {
        "hall": ("bonhall1", "bonhall2", "bonhall3", "bonhall4"),
        "fort": ("boncast1", "boncast2", "boncast3"),
        "guild": ("bonmage1", "bonmage2", "bonmage3", "bonmage4"),
        "tavern": "bontav", "ship": "bonship", "market": "bonmark1",
        "smith": "bonsmith", "grail": "bonholyg",
    },
    "Conflux": {
        "hall": ("boehall1", "boehall2", "boehall3", "boehall4"),
        "fort": ("boecast1", "boecast2", "boecast3"),
        "guild": ("boegld1", "boegld2", "boegld3", "boegld4", "boegld5"),
        "tavern": "boetav", "ship": "boeship", "market": "boemark",
        "smith": "boeblack", "grail": "boegrail",
    },
    "Tower": {
        "hall": ("bothall1", "bothall2", "bothall3", "bothall4"),
        "fort": ("botcast1", "botcast2", "botcast3"),
        "guild": ("botmag1", "botmag2", "botgld1", "botgld2", "botgld3"),
        "tavern": "bottav", "market": "botmark", "smith": "botblack",
        "grail": "botgrail",
        # Special 6 (бит 22) — Library
        "special_magic": "botgldl",
    },
    # Factory: Bank (особое), Artifact Merchants (особое), Mana Generator —
    # магическое особое, как Mana Vortex у Тёмницы; Lightning Rod — Грааль
    "Factory": {
        "hall": ("bofchal1", "bofchal2", "bofchal3", "bofchal4"),
        "fort": ("bofccas1", "bofccas2", "bofccas3"),
        "guild": ("bofcgmg1", "bofcgmg2", "bofcgmg3", "bofcgmg4",
                  "bofcgmg5"),
        "tavern": "bofctav", "ship": "bofcship", "market": "bofcmrk1",
        "silo": "bofcmrk2", "smith": "bofcsmth", "grail": "bofcholy",
        "special1": "bofcbank", "special2": "bofcmrch",
        "special_magic": "bofcspc2",
    },
    # Cove: Grotto и Thieves' Guild — особые, Roost — особое без эффекта на
    # найм, Lodestar — Грааль (в атласе та же картинка, что `bocvgral`)
    "Cove": {
        "hall": ("bocvhal2", "bocvhal3", "bocvhal4"),
        "fort": ("bocvcas1", "bocvcas2", "bocvcas3"),
        "guild": ("bocvgmg1", "bocvgmg2", "bocvgmg3", "bocvgmg4"),
        "tavern": "bocvtave", "ship": "bocvdock", "market": "bocvmark",
        "smith": "bocvsmth", "grail": "bocvgral",
        "special1": "bocvgrot", "special2": "bocvthgd",
        "special3": "bocvas1p",
    },
    "Dungeon": {
        "hall": ("bodhall1", "bodhall2", "bodhall3", "bodhall4"),
        "fort": ("bodcas1", "bodcas2", "bodcas3"),
        "guild": ("bodmage1", "bodmage2", "bodmage3", "bodmage4",
                  "bodmage5"),
        "tavern": "bodtav", "ship": "bodport", "market": "bodmark1",
        "smith": "bodsmith", "grail": "bodholy",
        # особое здание Тёмницы — Mana Vortex (в записи бит 21, ниже)
        "special2": "bodvort",
    },
}

#: Иконки жилищ по уровням: {город: {уровень: (вариант 0, улучшенный, [второй
#: апгрейд])}}. Имена файлов взяты с вики страницей зданий своего города
#: (`Cove_Frigate.gif`, `Factory_Halfling_Adobe.gif` и т.п.) и сверены с
#: атласом один в один — скриптом по пикселям, поэтому пары не на глаз.
#: У Cove третий уровень улучшается дважды (Corsair — `Frigate`, Sea Dog —
#: `Gunpowder Warehouse`, бит 46), у Factory восемь уровней (Gantry).
DWELLINGS = {
    "Castle": {1: ("bocspik1", "bocspik2"), 2: ("bocscrs1", "bocscrs2"),
               3: ("bocsgr1", "bocsgr2"), 4: ("bocsswd2", "bocsswd2"),
               5: ("bocsmon1", "bocsmon2"), 6: ("bocscv1", "bocscv2"),
               7: ("bocsang1", "bocsang2")},
    "Rampart": {1: ("borcen1", "borcen2"), 2: ("bordwf1", "bordwf2"),
                3: ("borelf1", "borelf2"), 4: ("borpeg1", "borpeg2"),
                5: ("bortre1", "bortre2"), 6: ("boruni1", "boruni2"),
                7: ("bordra1", "bordra2")},
    "Tower": {1: ("botgrem1", "botgrem2"), 2: ("botgar1", "botgar2"),
              3: ("botgolm1", "botgolm2"), 4: ("botmag1", "botmag2"),
              5: ("botgen1", "botgen2"), 6: ("botnaga1", "botnaga2"),
              7: ("bottit1", "bottit2")},
    "Inferno": {1: ("boiimp1", "boiimp2"), 2: ("boigog1", "boigog2"),
                3: ("boihnd1", "boihnd2"), 4: ("boidmn1", "boidmn2"),
                5: ("boipit1", "boipit2"), 6: ("boiefr1", "boiefr2"),
                7: ("boidvl1", "boidvl2")},
    "Necropolis": {1: ("bonskel1", "bonskel2"), 2: ("bonzomb1", "bonzomb2"),
                   3: ("bonwigh1", "bonwigh2"), 4: ("bonvamp1", "bonvamp2"),
                   5: ("bonlich1", "bonlich2"), 6: ("bonbkni1", "bonbkni2"),
                   7: ("bonbone1", "bonbone2")},
    "Dungeon": {1: ("bodtrog1", "bodtrog2"), 2: ("bodharp1", "bodharp2"),
                3: ("bodbeh1", "bodbeh2"), 4: ("bodmedu1", "bodmedu2"),
                5: ("bodmino1", "bodmino2"), 6: ("bodmant1", "bodmant2"),
                7: ("boddrag1", "boddrag2")},
    "Stronghold": {1: ("bosgob1", "bosgob2"), 2: ("boswolf1", "boswolf2"),
                   3: ("bosorc1", "bosorc2"), 4: ("bosogre1", "bosogre2"),
                   5: ("bosroc1", "bosroc2"), 6: ("boscyc1", "boscyc2"),
                   7: ("bosbeh1", "bosbeh2")},
    "Fortress": {1: ("bofgnol1", "bofgnol2"), 2: ("boflizr1", "boflizr2"),
                 3: ("boffly1", "boffly2"), 4: ("bofbas1", "bofbas2"),
                 5: ("bofgorg1", "bofgorg2"), 6: ("bofwyvr1", "bofwyvr2"),
                 7: ("bofhydr1", "bofhydr2")},
    "Conflux": {1: ("boedn_0", "boeup_0"), 2: ("boedn_1", "boeup_1"),
                3: ("boedn_2", "boeup_2"), 4: ("boedn_3", "boeup_3"),
                5: ("boedn_4", "boeup_4"), 6: ("boedn_5", "boeup_5"),
                7: ("boedn_6", "boeup_6")},
    # Cove: Nymph Waterfall, Shack, Frigate (+ Gunpowder Warehouse — второй
    # апгрейд третьего уровня), Nest, Tower of the Seas, Nix Fort, Maelstrom
    "Cove": {1: ("bocvnmp1", "bocvnmp2"),
             2: ("bocvsay1", "bocvsay2"),
             3: ("bocvpir1", "bocvpir2", "bocvpgr3"),
             4: ("bocvass1", "bocvass2"),
             5: ("bocvsor1", "bocvsor2"),
             6: ("bocvnix1", "bocvnix2"),
             7: ("bocvwhr1", "bocvwhr2")},
    # Factory: Adobe (Halfling), Manufactory (Mechanic), Ranch (Armadillo),
    # Foundry (Automaton), Serpentarium (Sandworm), Watchtower (Gunslinger),
    # Catacombs (Couatl), Gantry (Dreadnought — восьмой уровень HotA)
    "Factory": {1: ("bofcadb1", "bofcadb2"), 2: ("bofcman1", "bofcman2"),
                3: ("bofcran1", "bofcran2"), 4: ("bofcfnd1", "bofcfnd2"),
                5: ("bofcsrp1", "bofcsrp2"), 6: ("bofcwtc1", "bofcwtc2"),
                7: ("bofccat1", "bofccat2"), 8: ("bofcgnt1", "bofcgnt2")},
}

#: Второй апгрейд уровня (у Cove третий уровень улучшается дважды):
#: {город: {уровень: (бит, id существа)}}.
EXTRA_UPGRADE = {"Cove": {3: (46, 151)}}

#: Иконки «орды»: (город) → {бит: (иконка обычная, иконка улучшенной)}.
HORDE_ICONS = {
    "Castle": {18: ("bocsgr1h", "bocsgr2h")},
    "Rampart": {18: ("bordwf1h", "bordwf2h"), 24: ("bortre1h", "bortre2h")},
    "Inferno": {18: ("boiimph", "boiimp2h"), 24: ("boihndh", "boihnd2h")},
    "Necropolis": {18: ("bonskelh", "bonskelh")},
    "Conflux": {18: ("boehrd1", "boehrd1"), 24: ("boehrd2", "boehrd2")},
    "Tower": {18: ("botga1h", "botga2h")},
    "Dungeon": {18: ("bodtrogh", "bodtrogh")},
    "Stronghold": {18: ("bosgob1h", "bosgob2h")},
    "Fortress": {18: ("bofgno1h", "bofgno2h")},
    "Factory": {18: ("bofcrn1h", "bofcrn2h")},
}

#: Жилища, которые усиливает орда: {город: {бит: (уровень, сколько в неделю)}}.
#: Источник — строки «Horde Building» на страницах городов вики, 2026-12-07.
HORDE_GROWTH = {
    "Castle": {18: (3, 3)},
    "Rampart": {18: (2, 4), 24: (5, 2)},
    "Tower": {18: (2, 4)},
    "Inferno": {18: (1, 8), 24: (3, 3)},
    "Necropolis": {18: (1, 6)},
    "Dungeon": {18: (1, 7)},
    "Stronghold": {18: (1, 8)},
    "Fortress": {18: (1, 6)},
    "Conflux": {18: (1, 10), 24: (7, 1)},
    "Cove": {18: (2, 4), 24: (4, 3)},
    "Factory": {18: (3, 3)},
    "Bulwark": {18: (6, 1)},
}


def icon(stem, size=None):
    """Иконка постройки из атласа `data/building_icons.png` (None — нет файла)."""
    if not stem:
        return None
    table = gm1anim.building_icons()
    index = table.get(stem.lower())
    if index is None:
        return None
    sprite = gm1anim.building_icon_cell(index)
    if sprite is None:
        return None
    if size and sprite.width > size:
        sprite = sprite.resize((size, int(sprite.height * size
                                           / float(sprite.width))),
                               gm1anim.Image.LANCZOS)
    return sprite


def horde_growth(town_type_name, buildings):
    """Сколько существ в неделю добавляют «орды» города: {уровень: +N}."""
    result = {}
    built = set(buildings or ())
    for bit, (level, amount) in (HORDE_GROWTH.get(town_type_name) or {}).items():
        # бит орды или его улучшенный вариант — иконка одна
        if bit in built or bit + 1 in built:
            result[level] = result.get(level, 0) + amount
    return result


def _pick(total, bits, built):
    """Индекс «высшей построенной» ступени цепочки (None — ничего не построено)."""
    chosen = None
    for i, bit in enumerate(bits):
        if bit in built:
            chosen = i
    return chosen


def rows(town):
    """Строки построек города для окна (без жилищ).

    Возвращает список строк, строка — список клеток:
    `{"icon": PIL|None, "built": bool, "level": int|None, "bit": int|None}`.
    Пустая клетка — место под постройку, которую в этом городе ещё не сделали.
    """
    faction = gm1anim.town_faction(town.get("type"))
    built = set(town.get("buildings") or ())
    icons = ICONS.get(faction) or {}
    hordes = HORDE_ICONS.get(faction) or {}
    out = []
    for _, slots in ROWS:
        row = []
        for key, bits in slots:
            if key in CHAINS:
                chain = CHAINS[key]
                index = _pick(None, chain, built)
                options = icons.get(key)
                stem = None
                if index is not None and options:
                    stem = options[min(index, len(options) - 1)]
                row.append({"icon": icon(stem), "built": index is not None,
                            "level": (index + 1) if index is not None else None,
                            "bit": chain[index] if index is not None else None})
                continue
            if key.startswith("horde"):
                number = 18 if key == "horde1" else 24
                pair = hordes.get(number) or (None, None)
                # у орды два бита: сама и улучшенная — рисуется одна иконка
                has = number in built
                upgraded = number + 1 in built
                stem = pair[1] if upgraded else pair[0]
                row.append({"icon": icon(stem) if (has or upgraded) else None,
                            "built": has or upgraded,
                            "level": None,
                            "bit": (number + 1) if upgraded else (
                                number if has else None)})
                continue
            stem = icons.get(key)
            is_built = bool(bits and set(bits) & built)
            row.append({"icon": icon(stem) if is_built else None,
                        "built": is_built,
                        "level": None,
                        "bit": next((b for b in (bits or ()) if b in built),
                                    None)})
        out.append(row)
    return out
