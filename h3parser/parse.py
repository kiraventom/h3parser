"""Парсинг одного сейва в компактную запись (JSON-сериализуемую)."""
import logging
import os
import re

from .power import CreatureValues, hero_eff

logging.getLogger("h3sed").setLevel(logging.CRITICAL)

TOWN_TYPES = {
    0: "Castle", 1: "Rampart", 2: "Tower", 3: "Inferno", 4: "Necropolis",
    5: "Dungeon", 6: "Stronghold", 7: "Fortress", 8: "Conflux", 9: "Cove",
    10: "Factory", 11: "Bulwark",
}
TOWN_TYPES_RU = {
    0: "Замок", 1: "Оплот", 2: "Башня", 3: "Инферно", 4: "Некрополь",
    5: "Подземелье", 6: "Цитадель", 7: "Крепость", 8: "Сопряжение", 9: "Бухта",
    10: "Фабрика", 11: "Бастион",
}
COLOR_RU = {
    0: "красный", 1: "синий", 2: "коричневый", 3: "зелёный",
    4: "оранжевый", 5: "фиолетовый", 6: "бирюзовый", 7: "розовый",
}

NEUTRAL = 255


def _artifact_name(value):
    if not value:
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        for key in ("name", "id", "ident"):
            if value.get(key):
                return value[key]
        return str(value)
    return str(value)


def _army(army, cv):
    out = []
    for unit in army or []:
        if not unit:
            continue
        unit = dict(unit)
        name, count = unit.get("name"), unit.get("count") or 0
        if not count:
            continue
        out.append({"n": name, "c": count, "ai": count * cv.ai(name)})
    return out


def parse_save(path, cv=None):
    """Сейв -> запись {'file','day','map','players','neutral_towns'}."""
    from h3sed.metadata import Savefile

    cv = cv or CreatureValues()
    sf = Savefile(path)
    name = os.path.basename(path)
    stem = name.rsplit(".", 1)[0]
    mapdata = sf.mapdata or {}

    map_name = (mapdata.get("name") or "").strip()
    # HotA пишет в имя карты префикс "<ник>2025.12.28 08;37", а иногда просто дату.
    map_name = re.sub(r"^\S*?\d{4}\.\d{2}\.\d{2}[\s\d;:]*", "", map_name).strip() or map_name

    rec = {
        "file": stem,
        "day": None,
        "map": {
            "name": map_name,
            "desc": mapdata.get("desc"),
            "game": mapdata.get("game"),
            "version": sf.version,
        },
        "players": {},
        "neutral_towns": 0,
    }

    def slot(color):
        return rec["players"].setdefault(color, {
            "color": color,
            "name": None,
            "gold": None,
            "res": {},
            "towns": [],
            "heroes": [],
        })

    for faction in sf.factions:
        color = faction.faction
        if color == NEUTRAL:
            continue
        player = slot(color)
        player["name"] = faction.name
        res = dict(faction.resources) if faction.resources else {}
        player["res"] = {k: res.get(k) for k in
                         ("gold", "wood", "ore", "mercury", "sulfur", "crystal", "gems")}
        player["gold"] = res.get("gold")

    for town in sf.towns:
        profile = dict(town.profile)
        owner = profile.get("faction")
        if owner == NEUTRAL:
            rec["neutral_towns"] += 1
            continue
        player = slot(owner)
        garrison = _army(town.army, cv)
        player["towns"].append({
            "type": profile.get("type"),
            "type_name": TOWN_TYPES.get(profile.get("type"), str(profile.get("type"))),
            "type_ru": TOWN_TYPES_RU.get(profile.get("type"), str(profile.get("type"))),
            "x": profile.get("x"),
            "y": profile.get("y"),
            "garrison": garrison,
            "garrison_ai": sum(u["ai"] for u in garrison),
        })

    for hero in sf.heroes:
        if not hero.stats:
            continue
        profile = dict(hero.profile)
        color = profile.get("faction")
        if color == NEUTRAL or color is None:
            continue
        stats = dict(hero.stats)
        army = _army(hero.army, cv)
        army_ai = sum(u["ai"] for u in army)
        a, d = stats.get("attack"), stats.get("defense")
        slot(color)["heroes"].append({
            "index": hero.index,
            "level": stats.get("level"),
            "attack": a,
            "defense": d,
            "power": stats.get("power"),
            "knowledge": stats.get("knowledge"),
            "exp": stats.get("exp"),
            "mana": stats.get("mana_left"),
            "spellbook": bool(stats.get("spellbook")),
            "mv_left": stats.get("movement_left"),
            "mv_total": stats.get("movement_total"),
            "on_map": profile.get("on_map"),
            "x": profile.get("x"),
            "y": profile.get("y"),
            "army": army,
            "army_ai": army_ai,
            "eff": hero_eff(army_ai, a, d),
            "skills": {str(s["name"]): str(s["level"]) for s in (hero.skills or [])},
            "equipment": [n for n in (_artifact_name(v) for v in dict(hero.equipment).values()) if n],
            "inventory": [n for n in (_artifact_name(v) for v in (hero.inventory or [])) if n],
            "spells": [str(s) for s in (hero.spells or [])],
        })

    return rec


def totals(player):
    """Сводные числа по игроку за день: армия, гарнизоны, raw и eff."""
    hero_ai = sum(h["army_ai"] for h in player["heroes"])
    garrison_ai = sum(t["garrison_ai"] for t in player["towns"])
    eff = sum(h["eff"] for h in player["heroes"]) + garrison_ai
    return {
        "hero_ai": hero_ai,
        "garrison_ai": garrison_ai,
        "raw": hero_ai + garrison_ai,
        "eff": eff,
        "towns": len(player["towns"]),
        "gold": player.get("gold"),
        "heroes": len(player["heroes"]),
        "level": max((h["level"] or 0) for h in player["heroes"]) if player["heroes"] else 0,
    }
