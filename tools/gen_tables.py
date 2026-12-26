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


def build_artifact_effects(artifacts):
    stats = metadata.Store.get("artifact_stats", version=hota.NAME)
    granted = metadata.Store.get("artifact_spells", version=hota.NAME)
    effects = {}
    for aid, name in artifacts.items():
        effect = {}
        modifiers = stats.get(name)
        if modifiers and any(modifiers):
            effect["primary"] = list(modifiers)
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
