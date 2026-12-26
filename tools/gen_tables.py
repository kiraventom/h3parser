#!/usr/bin/env python3
"""Собирает имена артефактов, заклинаний и навыков, а также известные
эффекты артефактов из метаданных вендорного h3sed.

Зачем: в сейве лежат только числовые id — артефакт в слоте героя, свиток
(`artifact 1` + id заклинания в поле `sub`), заклинание в книге, вторичный
навык. Чтобы подсказка окна называла их именами, нужна таблица «id → имя».
Готовая таблица уже есть в `vendor/h3sed` (MIT, `version/hota.py`: `IDS`,
`ARTIFACTS`, `SPECIAL_ARTIFACTS`, `SPELLS` + базовые списки из `sod.py`),
поэтому мы её не выдумываем, а один раз выгружаем в JSON — как
`data/creatures.json` (см. `tools/gen_creatures.py`).

Тонкости:
  * `IDS` — общий словарь на все категории, поэтому «Spell Scroll: Berserk»
    имеет не id артефакта, а упакованное значение (1 | spell << 32). Такие
    имена в `artifacts.json` не попадают: свиток в сейве — это `artifact 1`
    и id заклинания в `sub`;
  * id заклинания — это НЕ значение из `IDS`, а индекс байта в книге
    заклинаний героя; h3sed читает книгу именно по `IDS[имя]`, так что
    таблица «id → имя» совпадает с `IDS` (проверено на 1884 героях);
  * `skills.json` — 30 навыков: 28 базовых + HotA `Interference`, `Runes`;
    id — позиция в списке `metadata.Store.get("skills")`, уровень в сейве
    1..3 (Basic/Advanced/Expert).

Запуск: python3 tools/gen_tables.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "vendor", "stub"))
sys.path.insert(0, os.path.join(ROOT, "vendor", "h3sed", "src"))

from h3sed import metadata                                      # noqa: E402
from h3sed.version import hota                                  # noqa: E402

DATA = os.path.join(ROOT, "data")
MAX_ARTIFACT_ID = 1000          # выше — упакованные «Spell Scroll: …» из IDS


def _id_of(ids, name):
    value = ids.get(name)
    return value if isinstance(value, int) else None


def build_simple(names):
    """Список имён -> {id: имя} по IDS; id вне разумного диапазона отброшены."""
    ids = metadata.Store.get("ids", version=hota.NAME)
    table = {}
    for name in names:
        cid = _id_of(ids, name)
        if cid is None:
            continue
        table[int(cid)] = name
    return dict(sorted(table.items()))


def build_artifacts():
    ids = metadata.Store.get("ids", version=hota.NAME)
    names = list(metadata.Store.get("artifacts", version=hota.NAME))
    names += list(metadata.Store.get("special_artifacts", version=hota.NAME))
    table = {}
    for name in names:
        if name.startswith("Spell Scroll"):
            continue
        cid = _id_of(ids, name)
        if cid is None or not 0 <= cid < MAX_ARTIFACT_ID:
            continue
        table[int(cid)] = name
    # сам свиток в списке ARTIFACTS не лежит — его имя живёт в IDS
    table[int(ids["Spell Scroll"])] = "Spell Scroll"
    return dict(sorted(table.items()))


# HotA effects beyond the primary stats and spell lists supplied by h3sed.
# https://heroes.thelazy.net/index.php/List_of_artifacts (вариант HotA)
EXTRA_ARTIFACT_EFFECTS = {
    0: {"text": ["Позволяет изучать и применять заклинания"]},
    3: {"text": ["Разрушает укрепления при осаде города"]},
    4: {"text": ["Стреляет по вражеским отрядам"]},
    5: {"text": ["Даёт стрелкам неограниченный запас выстрелов"]},
    6: {"text": ["Лечит раненых существ в бою"]},
    45: {"luck": 1, "morale": 1},
    46: {"luck": 1},
    47: {"luck": 1},
    48: {"luck": 1},
    49: {"morale": 1},
    50: {"morale": 1},
    51: {"morale": 1},
    52: {"text": ["Радиус обзора +1 клетка"]},
    53: {"text": ["Радиус обзора +1 клетка"]},
    54: {"skills": {"Necromancy": 2.5}},
    55: {"skills": {"Necromancy": 5}},
    56: {"skills": {"Necromancy": 7.5}},
    57: {"skills": {"Resistance": 5}},
    58: {"skills": {"Resistance": 10}},
    59: {"skills": {"Resistance": 15}},
    60: {"skills": {"Archery": 5}},
    61: {"skills": {"Archery": 10}},
    62: {"skills": {"Archery": 15}},
    63: {"skills": {"Eagle Eye": 5}},
    64: {"skills": {"Eagle Eye": 10}},
    65: {"skills": {"Eagle Eye": 15}},
    66: {"text": ["Стоимость капитуляции −10%"]},
    67: {"text": ["Стоимость капитуляции −10%"]},
    68: {"text": ["Стоимость капитуляции −10%"]},
    69: {"text": ["Скорость существ +1"]},
    70: {"text": ["Запас хода на суше +200"]},
    71: {"text": ["Запас хода на море +1000"]},
    72: {"text": ["Герой может перелетать через препятствия"]},
    73: {"text": ["Восстановление маны +1 в день"]},
    74: {"text": ["Восстановление маны +2 в день"]},
    75: {"text": ["Восстановление маны +3 в день"]},
    76: {"text": ["Длительность заклинаний +1 раунд"]},
    77: {"text": ["Длительность заклинаний +2 раунда"]},
    78: {"text": ["Длительность заклинаний +3 раунда"]},
    79: {"text": ["Урон заклинаний воздуха +50%"]},
    80: {"text": ["Урон заклинаний земли +50%"]},
    81: {"text": ["Урон заклинаний огня +50%"]},
    82: {"text": ["Урон заклинаний воды +50%"]},
    83: {"text": ["Оба героя не могут применять заклинания 3–5-го уровней"]},
    84: {"text": ["Отменяет положительную мораль обеих армий"]},
    85: {"text": ["Отменяет положительную удачу обеих армий"]},
    90: {"text": ["Позволяет герою ходить по воде"]},
    91: {"text": ["Стрельба без штрафов за расстояние и препятствия"]},
    92: {"immunity": ["Dispel"]},
    93: {"text": ["Снимает врождённый иммунитет существ к магии"]},
    94: {"text": ["Здоровье существ +1"]},
    95: {"text": ["Здоровье существ +1"]},
    96: {"text": ["Здоровье существ +2"]},
    97: {"text": ["Скорость существ +1"]},
    98: {"text": ["Запас хода на суше +400"]},
    99: {"text": ["Скорость существ +2"]},
    100: {"immunity": ["Berserk"]},
    101: {"immunity": ["Blind"]},
    102: {"immunity": ["Curse"]},
    103: {"immunity": ["Death Ripple"]},
    104: {"immunity": ["Destroy Undead"]},
    105: {"immunity": ["Hypnotize"]},
    106: {"immunity": ["Lightning Bolt", "Chain Lightning"]},
    107: {"immunity": ["Forgetfulness"]},
    108: {"luck": 3, "morale": 3},
    109: {"resources": {"crystal": 1}},
    110: {"resources": {"gem": 1}},
    111: {"resources": {"mercury": 1}},
    112: {"resources": {"ore": 1}},
    113: {"resources": {"sulfur": 1}},
    114: {"resources": {"wood": 1}},
    115: {"resources": {"gold": 1000}},
    116: {"resources": {"gold": 750}},
    117: {"resources": {"gold": 500}},
    123: {"spells": ["Summon Boat", "Scuttle Boat"],
          "text": ["Запас хода на море +500", "Защищает от потерь в водоворотах"]},
    125: {"text": ["Обе стороны не могут отступить или сдаться"]},
    126: {"text": ["Оба героя не могут применять заклинания в бою"]},
    127: {"text": ["Атака и защита своих драконов +5"]},
    128: {"immunity": ["Armageddon"],
          "text": ["Армагеддон экспертного уровня"]},
    129: {"text": ["В начале боя даёт армии экспертную Молитву на 10 раундов",
                   "Добрые и нейтральные города (кроме Сопряжения) совместимы без потери морали"]},
    130: {"skills": {"Necromancy": 15},
          "text": ["Воскрешает скелетов, ходячих мертвецов, привидений или личей в зависимости от уровня некромантии"]},
    131: {"text": ["Здоровье существ +4 и +25%", "Даёт существам регенерацию"]},
    132: {"text": ["В начале боя на 50 раундов накладывает на врагов экспертные заклинания",
                   "Проклятие, Замедление, Слабость и Неудача"]},
    133: {"text": ["Прирост существ во всех городах: +50%",
                   "В городе героя дополнительно действуют все части статуи"]},
    134: {"luck": 1, "morale": 1, "text": ["Иммунитет к заклинаниям 1–4-го уровней"]},
    135: {"text": ["Даёт герою книгу заклинаний навсегда"]},
    136: {"spells": ["Summon Boat", "Scuttle Boat"],
          "text": ["Запас хода на море +1500", "Защищает от потерь в водоворотах",
                   "Посадка на корабль и высадка без штрафа к запасу хода"]},
    137: {"skills": {"Archery": 30},
          "text": ["Стрельба без штрафов за расстояние и препятствия, даже в ближнем бою"]},
    138: {"text": ["Каждый день полностью восстанавливает ману"]},
    139: {"text": ["Длительность заклинаний +56 раундов"]},
    140: {"resources": {"mercury": 5, "sulfur": 5, "crystal": 5, "gem": 5}},
    141: {"text": ["Стоимость капитуляции −30%",
                   "При защите города и в бою с нейтралами можно отступить или сдаться",
                   "Для дипломатии сила армии утраивается"]},
    142: {"skills": {"Resistance": 50}},
    143: {"text": ["В начале боя на 50 раундов даёт армии экспертные заклинания",
                   "Жажда крови, Ускорение, Огненный щит и Ответный удар"]},
    146: {"text": ["Стреляет по отрядам противника и городским укреплениям"]},
    151: {"text": ["Убирает штраф к передвижению по трудной местности"]},
    152: {"enemy_luck": -1},
    153: {"enemy_luck": -1},
    154: {"enemy_luck": -2},
    155: {"enemy_morale": -1},
    156: {"enemy_morale": -1},
    157: {"enemy_morale": -2},
    158: {"text": ["Потери обеих армий в бою необратимы"]},
    159: {"text": ["Оба героя не могут применять заклинания 1–2-го уровней"]},
    160: {"resources": {"gold": 7000}},
    161: {"text": ["На месте погибших отрядов живых существ призывает Fangarm"]},
    162: {"text": ["Сила магии противника −10%"]},
    163: {"text": ["Сила магии противника −10%"]},
    164: {"text": ["Сила магии противника −25%"]},
    165: {"text": ["Иммунитет к заклинаниям разума"]},
}

for aid in range(118, 123):
    EXTRA_ARTIFACT_EFFECTS[aid] = {
        "text": ["Прирост существ %d-го уровня в городе: +%d в неделю"
                 % (aid - 116, 123 - aid)],
    }


# Base gold costs of combination components from the HotA artifact list above.
COMPONENT_COSTS = {
    aid: cost
    for cost, ids in (
        (500, (73, 76)),
        (1000, (74, 77)),
        (1500, (75, 78)),
        (2000, (37, 41, 45, 54, 57, 60)),
        (3000, (8, 14, 20, 26)),
        (4000, (31, 38, 42, 55, 58, 61)),
        (5000, (10, 16, 22, 28, 66, 67, 68, 94, 95, 109, 110, 111, 113, 117, 118, 119, 120, 121, 122)),
        (6000, (39, 43, 56, 59, 62)),
        (7500, (116,)),
        (8000, (32, 40, 44)),
        (10000, (12, 18, 24, 30, 71, 96, 115)),
        (12000, (33,)),
        (15000, (123,)),
        (16000, (34,)),
        (20000, (35,)),
        (24000, (36,)),
    )
    for aid in ids
}


def build_artifact_effects(artifacts):
    stats = metadata.Store.get("artifact_stats", version=hota.NAME)
    granted = metadata.Store.get("artifact_spells", version=hota.NAME)
    combinations = metadata.Store.get("combination_artifacts", version=hota.NAME)
    by_name = {name: aid for aid, name in artifacts.items()}
    effects = {}
    for aid, name in artifacts.items():
        effect = dict(EXTRA_ARTIFACT_EFFECTS.get(aid, {}))
        modifiers = stats.get(name)
        if modifiers and any(modifiers):
            effect["primary"] = list(modifiers)
        if name in combinations:
            effect["components"] = sorted(
                (by_name[part] for part in combinations[name]), key=COMPONENT_COSTS.__getitem__)
        if name in granted:
            effect["spells"] = granted[name]
        if effect:
            effects[aid] = effect
    return effects


def write(name, table):
    path = os.path.join(DATA, name)
    lines = ["{"]
    items = list(table.items())
    for i, (cid, label) in enumerate(items):
        comma = "," if i + 1 < len(items) else ""
        lines.append('  "%s": %s%s' % (cid, json.dumps(label, ensure_ascii=False), comma))
    lines.append("}")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return path, len(table)


def main():
    artifacts = build_artifacts()
    spells = build_simple(metadata.Store.get("spells", version=hota.NAME))
    skills = build_simple(metadata.Store.get("skills", version=hota.NAME))
    effects = build_artifact_effects(artifacts)
    for name, table in (("artifacts.json", artifacts),
                        ("artifact_effects.json", effects),
                        ("spells.json", spells),
                        ("skills.json", skills)):
        path, count = write(name, table)
        print("записано %d в %s" % (count, os.path.relpath(path, ROOT)))
    # проверки, на которых держится разбор
    # 69 заклинаний на 70 позиций книги: id 57 в списке HotA отсутствует
    # (это не книжное заклинание), поэтому проверяем диапазон, а не 0..N.
    assert 0 <= min(spells) and max(spells) < 70, "id заклинаний вне книги"
    assert sorted(skills) == list(range(len(skills))), "id навыков не 0..N"
    assert artifacts.get(1) == "Spell Scroll", "id 1 должен быть свитком"
    missing = [n for n in ("Berserk", "Town Portal") if n not in spells.values()]
    assert not missing, missing
    return 0


if __name__ == "__main__":
    sys.exit(main())
