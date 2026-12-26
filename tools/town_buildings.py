#!/usr/bin/env python3
"""town_buildings — постройки города: что построено, чем рисуется, что даёт прирост.

Маска зданий в записи города (`SAVE_FORMAT.md` §9b) — это 44 бита, по биту на
постройку. Окну города нужно из них три вещи: иконка 58×64 (как на экране
города — `data/building_icons.png`), «построено/нет» и вклад в недельный
прирост.

Раскладка по строкам (решение человека 2026-12-07):

  1. экономика — деревня…капитолий, рынок, хранилище ресурсов, особое здание;
  2. прирост — форт…замок, орды, кузница;
  3. магия — гильдия магов, особое здание на бите 22 (Library в Башне,
     Mana Vortex… точнее — Portal of Summoning в Тёмнице, Glyphs of Fear
     в Fortress);
  4. уникальные — остальные особые здания и Грааль;
  5. жилища — 7 (у Factory 8) уровней.

Таверна (бит 5) и верфь (бит 6) в строки не входят — решено 2026-12-08,
клеток для них в карточке нет, хотя иконки в атласе есть у всех городов,
где эти постройки бывают.

Имена файлов иконок — со страницы вики `Extracted/Sprites/BuildingIcons`
(и её подстраницы `/factory`); они же индексы `data/building_icons.png`,
собирает `tools/gen_building_icons.py`. Пары «бит → файл» выписаны по
`campaignBonus` из `config/factions/*.json` VCMI и сверены с отдельными
файлами зданий на страницах городов вики (см. `ICONS`).

Какие биты к чему в игре: `game.json`, `mapobjects.json` H3 и `SAVE_FORMAT.md`
§9b — гильдии 0–4, таверна 5, верфь 6, форт/цитадель/замок 7–9,
деревня/ратуша/городская/капитолий 10–13, рынок 14, хранилище ресурсов 15,
кузница 16,
особые 17 и 21–23, орды 18–19 и 24–25, Грааль 26, жилища 30–36 и 37–43
(у Factory 44–45).

У Cove не подтверждено хранилище ресурсов и нет иконок орд.
"""
import gm1anim

#: Бит-цепочка → имя ключа: «высший построенный» рисуется одной иконкой.
CHAINS = {
    "hall": (10, 11, 12, 13),
    "fort": (7, 8, 9),
    "guild": (0, 1, 2, 3, 4),
}

#: Строки города (без жилищ): (ключ, биты, обязательные биты).
#:
#: Биты «особых» зданий — как в H3/VCMI `BuildingID`: SPECIAL_1 = 17,
#: SPECIAL_2 = 21, SPECIAL_3 = 22, SPECIAL_4 = 23, GRAIL = 26. Раскладка по
#: строкам — по смыслу, а не по номерам битов: `special3` (бит 22) у Башни —
#: Library, у Тёмницы — Portal of Summoning, у Fortress — Glyphs of Fear,
#: поэтому он стоит в «магии», а `special4` (бит 23) — в «уникальных».
#: До 2026-12-08 ключ `special3` означал бит 23, то есть на самом деле
#: SPECIAL_4, и у половины городов иконки не находились.
ROWS = (
    ("economy", (("hall", None), ("market", (14,)), ("silo", (15,)),
                 ("special1", (17,)))),
    ("growth", (("fort", None), ("horde1", (18, 19)), ("horde2", (24, 25)),
                ("smith", (16,)))),
    ("magic", (("guild", None), ("special3", (22,)))),
    ("unique", (("special2", (21,)), ("special4", (23,)), ("grail", (26,)))),
)

#: Иконки по (город, ключ): строка — иконка; кортеж — варианты по уровню.
#:
#: Пары «бит → файл» сняты не на глаз: это `campaignBonus` из
#: `config/factions/<город>.json` VCMI (в игре именно эта картинка висит на
#: кнопке постройки), а имена файлов — ключи `data/building_icons.json`.
#: Сверка с вики: страницы городов держат каждое здание отдельным файлом
#: (`Fortress_Gnoll_Hut.gif`, `Castle_Lighthouse.gif`), и 58×64-картинки
#: совпадают с клетками атласа попиксельно — так проверены Castle (Lighthouse,
#: Stables, Brotherhood), Stronghold (Escape Tunnel, Hall of Valhalla,
#: Warlords' Monument), Necropolis, Dungeon, Inferno, Tower.
#:
#: Ключи `tavern` (бит 5) и `ship` (бит 6) в ROWS не входят — в попапе для них
#: нет клеток (решение человека 2026-12-08), но пары оставлены: атлас их знает.
ICONS = {
    "Castle": {
        "hall": ("bocshal1", "bocshal2", "bocshal3", "bocshal4"),
        "fort": ("bocscas1", "bocscas2", "bocscas3"),
        "guild": ("bocsmag1", "bocsmag2", "bocsmag3", "bocsmag4"),
        "tavern": "bocstav1", "ship": "bocsdock", "market": "bocsmrk1",
        "silo": "bocsmrk2", "smith": "bocsblak", "grail": "bocsholy",
        # Маяк, Конюшни, Братство Меча
        "special1": "bocslite", "special2": "bocscv2s",
        "special3": "bocstav2",
    },
    "Rampart": {
        "hall": ("borhal1", "borhal2", "borhal3", "borhal4"),
        "fort": ("borcas1", "borcas2", "borcas3"),
        "guild": ("bormag1", "bormag2", "bormag3", "bormag4", "bormag5"),
        "tavern": "bortav", "market": "bormrk1", "silo": "bormrk2",
        "smith": "boraid", "grail": "borholy",
        # Мистический пруд / Фонтан Фортуны / Сокровищница
        "special1": "borgar1", "special2": "borgar2",
        "special3": "bordwf1t",
    },
    "Inferno": {
        "hall": ("boihal1", "boihal2", "boihal3", "boihal4"),
        "fort": ("boicas1", "boicas2", "boicas3"),
        "guild": ("boimag1", "boimag2", "boimag3", "boimag4", "boimag5"),
        "tavern": "boitav", "market": "boimrk1", "silo": "boimrk2",
        "smith": "boiblak", "grail": "boiholy",
        # особого здания на бите 17 у Инферно нет; Врата Замка — бит 21,
        # Серные Тучи — 22, Орден Огня — 23
        "special2": "boicasb", "special3": "boicasg",
        "special4": "boimago",
    },
    "Necropolis": {
        "hall": ("bonhall1", "bonhall2", "bonhall3", "bonhall4"),
        "fort": ("boncast1", "boncast2", "boncast3"),
        "guild": ("bonmage1", "bonmage2", "bonmage3", "bonmage4",
                  "bonmage5"),
        "tavern": "bontav", "ship": "bonship", "market": "bonmark1",
        "silo": "bonmark2", "smith": "bonsmith", "grail": "bonholyg",
        # Покров Тьмы, Усилитель Некромантии, Трансформатор Скелетов
        "special1": "bonshrod", "special2": "bonnecro",
        "special3": "bonskelt",
    },
    "Conflux": {
        "hall": ("boehall1", "boehall2", "boehall3", "boehall4"),
        "fort": ("boecast1", "boecast2", "boecast3"),
        "guild": ("boegld1", "boegld2", "boegld3", "boegld4", "boegld5"),
        "tavern": "boetav", "ship": "boeship", "market": "boemark",
        "silo": "boemarks", "smith": "boeblack", "grail": "boegrail",
        # Торговцы артефактами, Университет Магии
        "special1": "boemarka", "special2": "boeuniv",
    },
    "Tower": {
        "hall": ("bothall1", "bothall2", "bothall3", "bothall4"),
        "fort": ("botcast1", "botcast2", "botcast3"),
        "guild": ("botmag1", "botmag2", "botgld1", "botgld2", "botgld3"),
        "tavern": "bottav", "market": "botmark", "silo": "botmarks",
        "smith": "botblack", "grail": "botgrail",
        # Торговцы артефактами, Крепостная стена, Library, Wall of Knowledge
        "special1": "botmarka", "special2": "botcastw",
        "special3": "botgldl", "special4": "botgldw",
    },
    # Factory: Bank (особое), Artifact Merchants (особое), Mana Generator —
    # магическое особое, как Mana Vortex у Тёмницы; Lightning Rod — Грааль.
    # Биты HotA-городов (Cove, Factory) в VCMI так не расписаны, здесь пары
    # взяты с вики-страниц этих городов.
    "Factory": {
        "hall": ("bofchal1", "bofchal2", "bofchal3", "bofchal4"),
        "fort": ("bofccas1", "bofccas2", "bofccas3"),
        "guild": ("bofcgmg1", "bofcgmg2", "bofcgmg3", "bofcgmg4",
                  "bofcgmg5"),
        "tavern": "bofctav", "ship": "bofcship", "market": "bofcmrk1",
        "silo": "bofcmrk2", "smith": "bofcsmth", "grail": "bofcholy",
        "special1": "bofcbank", "special2": "bofcmrch",
        "special3": "bofcspc2",
    },
    # Cove: Grotto и Thieves' Guild — особые, Roost — особое без эффекта на
    # найм, Lodestar — Грааль (в атласе та же картинка, что `bocvgral`).
    # Ресурсного амбара в атласе нет под однозначным именем — `bocvsmrk`
    # единственный кандидат («silo/market»), но подтвердить нечем.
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
        "tavern": "bodtav", "market": "bodmark1", "silo": "bodmark2",
        "smith": "bodsmith", "grail": "bodholy",
        # Торговцы артефактами, Мана-вихрь, Портал призыва, Академия
        "special1": "bodmarka", "special2": "bodvort",
        "special3": "bodport", "special4": "bodacad",
    },
    # Stronghold: до 2026-12-08 не было в таблице вообще — все постройки
    # рисовались пустыми квадратами. Тоннель Побега (бит 17), Гильдия
    # наёмников (21), Двор баллист (22), Зал Вальгаллы (23), Монумент
    # Полководцев (26).
    "Stronghold": {
        "hall": ("boshall1", "boshall2", "boshall3", "boshall4"),
        "fort": ("boscas1", "boscas2", "boscas3"),
        "guild": ("bosmage1", "bosmage2", "bosmage3"),
        "tavern": "bostav1", "market": "bosmrk1", "silo": "bosmrk2",
        "smith": "bosblak1", "grail": "bosholy",
        "special1": "bosescap", "special2": "bosmrk1c",
        "special3": "bosblak2", "special4": "bosvahal",
    },
    # Fortress: тоже не было в таблице (скриншот 2026-12-08 — «Стиллбог»).
    # Клетка Владык (17), Кровавый обелиск (21), Глифы страха (22),
    # Плотоядное растение — это Грааль (26). Форпост/цитадель/замок —
    # `bofcast1..3`, кузница — `bofapoth` (в игре это аптека с палаткой).
    # «Captain's Quarters» как отдельная постройка в битах не встречается
    # (HotA-арт без своего бита), «Carnivorous Plant» — это Грааль.
    # ВНИМАНИЕ: в SoD спрайты Кровавого обелиска и Глифов страха перепутаны
    # (подтвердил человек, 2026-12-08), VCMI отдаёт их по игре —
    # SPECIAL_2 → BoFcastD, SPECIAL_3 → BoFcastA. Здесь — как на вики:
    # пирамида (`bofcasta`) — Кровавый обелиск, `bofcastd` — Глифы страха.
    "Fortress": {
        "hall": ("bofhall1", "bofhall2", "bofhall3", "bofhall4"),
        "fort": ("bofcast1", "bofcast2", "bofcast3"),
        "guild": ("bofmage1", "bofmage2", "bofmage3"),
        "tavern": "boftav", "ship": "bofship", "market": "bofmark1",
        "silo": "bofmark2", "smith": "bofapoth", "grail": "bofgrail",
        "special1": "bofcage", "special2": "bofcasta",
        "special3": "bofcastd",
    },
    "Bulwark": {
        "hall": ("bulwark_village_hall_large", "bulwark_town_hall_large", "bulwark_city_hall_large", "bulwark_capitol_large"),
        "fort": ("bulwark_fort_large", "bulwark_citadel_large", "bulwark_castle_large"),
        "guild": ("bulwark_mage_guild_level_1_large", "bulwark_mage_guild_level_2_large", "bulwark_mage_guild_level_3_large", "bulwark_mage_guild_level_4_large"),
        "market": "bulwark_marketplace_large",
        "silo": "bulwark_resource_silo_large",
        "smith": "bulwark_blacksmith_large",
        "grail": "bulwark_spirits_of_the_forebears",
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
    "Bulwark": {
        1: ("bulwark_colliery", "bulwark_upg_colliery"),
        2: ("bulwark_frigid_spur", "bulwark_upg_frigid_spur"),
        3: ("bulwark_hall_of_the_bold", "bulwark_upg_hall_of_the_bold"),
        4: ("bulwark_mountain_embassy", "bulwark_upg_mountain_embassy"),
        5: ("bulwark_shaman_fane", "bulwark_upg_shaman_fane"),
        6: ("bulwark_mammoth_stalls", "bulwark_upg_mammoth_stalls"),
        7: ("bulwark_frosthome", "bulwark_upg_frosthome"),
    },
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
    "Bulwark": {18: ("bulwark_hay_bins", "bulwark_hay_bins")},
}

#: Подписи построек для попапа города. Общие слова — из ключа строки и
#: номера ступени цепочки (`CHAIN_WORDS`); всё, у чего имя своё у каждой
#: фракции (особые здания, орды, Грааль), лежит в `NAMES`.
#:
#: Ключи — те же, что в `ICONS`/`HORDE_ICONS`, то есть биты H3/VCMI:
#: special1 = 17, special2 = 21, special3 = 22, special4 = 23, grail = 26,
#: horde1 = 18, horde2 = 24. Что стоит за битом, взято из
#: `config/factions/<город>.json` VCMI (у каждого `specialN` там написано,
#: что здание даёт: `castleGate`, `library`, `treasury`, бонус к статам…), а
#: имя — со страницы города вики (раздел Unique Buildings).
#:
#: Внимание: у Инферно `special2` — это Серные Тучи (+2 к силе магии),
#: `special3` — Врата Замка (телепорт между городами), `special4` — Орден
#: Огня; в комментарии к `ICONS` до 2026-12-08 было наоборот.
CHAIN_WORDS = {
    "hall": ("деревня", "ратуша", "городская ратуша", "капитолий"),
    "fort": ("форт", "цитадель", "замок"),
    "guild": ("гильдия магов 1", "гильдия магов 2", "гильдия магов 3",
              "гильдия магов 4", "гильдия магов 5"),
}

#: Обычные постройки: ключ строки -> подпись. `silo` (бит 15) — склад
#: ресурсов: по решению человека 2026-12-08 он называется «хранилище ресурсов»,
#: а не «амбар».
PLAIN_WORDS = {"market": "рынок", "silo": "хранилище ресурсов",
               "smith": "кузница"}

NAMES = {
    "Castle": {"special1": "Маяк", "special2": "Конюшни",
               "special3": "Братство меча", "horde1": "Грифоний бастион",
               "grail": "Колосс"},
    "Rampart": {"special1": "Мистический пруд",
                "special2": "Фонтан Фортуны", "special3": "Сокровищница",
                "horde1": "Гильдия шахтёров",
                "horde2": "Саженцы дендроидов",
                "grail": "Дух-хранитель"},
    "Tower": {"special1": "Торговцы артефактами",
              "special2": "Смотровая башня", "special3": "Библиотека",
              "special4": "Стена знаний",
              "horde1": "Крылья скульптора", "grail": "Небесный корабль"},
    "Inferno": {"special2": "Серные тучи", "special3": "Врата замка",
                "special4": "Орден огня", "horde1": "Родильный пруд",
                "horde2": "Клетки", "grail": "Божество огня"},
    "Necropolis": {"special1": "Покров тьмы",
                   "special2": "Усилитель некромантии",
                   "special3": "Трансформатор скелетов",
                   "horde1": "Разрытые могилы", "grail": "Тюрьма душ"},
    "Dungeon": {"special1": "Торговцы артефактами", "special2": "Вихрь маны",
                "special3": "Портал призыва",
                "special4": "Академия боевых магов",
                "horde1": "Грибные кольца", "grail": "Страж земли"},
    "Stronghold": {"special1": "Тоннель побега",
                   "special2": "Гильдия наёмников", "special3": "Двор баллист",
                   "special4": "Зал Вальгаллы", "horde1": "Столовая",
                   "grail": "Монумент полководцев"},
    "Fortress": {"special1": "Клетка владык", "special2": "Кровавый обелиск",
                 "special3": "Глифы страха",
                 "horde1": "Капитанская каюта",
                 "grail": "Плотоядное растение"},
    "Conflux": {"special1": "Торговцы артефактами",
                "special2": "Университет магии", "horde1": "Сад жизни",
                "horde2": "Хранилище праха", "grail": "Северное сияние"},
    "Factory": {"special1": "Банк", "special2": "Торговцы артефактами",
                "special3": "Генератор маны", "horde1": "Загон",
                "grail": "Громоотвод"},
    "Cove": {"special1": "Грот", "special2": "Гильдия воров",
             "special3": "Паб", "horde1": "Насест",
             "grail": "Путеводная звезда"},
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


def slot_name(faction, key, level=None):
    """Подпись постройки: своё имя у фракции или общее слово по ключу.

    `level` — ступень цепочки (1 — деревня/форт/гильдия магов 1, …); у
    остальных ключей он не нужен. None — имени нет (такого ключа мы не знаем).
    """
    if key in NAMES.get(faction, {}):
        return NAMES[faction][key]
    if key in CHAIN_WORDS:
        words = CHAIN_WORDS[key]
        if level:
            return words[min(max(int(level), 1), len(words)) - 1]
        return words[0]
    return PLAIN_WORDS.get(key)


def rows(town):
    """Строки построек города для окна (без жилищ).

    Возвращает список строк, строка — список клеток:
    `{"icon": PIL|None, "built": bool, "level": int|None, "bit": int|None,
    "name": str|None}`. Пустая клетка — место под постройку, которую в этом
    городе ещё не сделали; подпись есть только у построенных.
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
                level = (index + 1) if index is not None else None
                row.append({"icon": icon(stem), "built": index is not None,
                            "level": level, "key": key,
                            "name": (slot_name(faction, key, level)
                                     if level else None),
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
                            "level": None, "key": key,
                            "name": (slot_name(faction, key)
                                     if (has or upgraded) else None),
                            "bit": (number + 1) if upgraded else (
                                number if has else None)})
                continue
            stem = icons.get(key)
            is_built = bool(bits and set(bits) & built)
            row.append({"icon": icon(stem) if is_built else None,
                        "built": is_built,
                        "level": None, "key": key,
                        "name": (slot_name(faction, key)
                                 if is_built else None),
                        "bit": next((b for b in (bits or ()) if b in built),
                                    None)})
        out.append(row)
    return out
