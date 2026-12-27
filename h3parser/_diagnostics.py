"""Presentation helpers for gm1map and gm1parse. Keep raw fields intact."""
from .i18n import language, tr, ui


def terrain_label(name):
    if language() == "ru" and isinstance(name, str):
        return tr(name.capitalize()).lower()
    return name


# The full section descriptions, including offsets and sizes specific to
# each save, remain in the original language in the JSON document.
_SECTION_NAMES = {
    "header": "H3SVG/H3SVC signature, format and HotA versions, reserved bytes",
    "map_settings": "Map version, dimensions, name, description, players, objectives, flags and scenario settings",
    "tiles": "Terrain, rivers, roads, flags, object references and render order per tile",
    "object_templates": "Object templates with DEF names and properties",
    "objects": "Object coordinates and template indices",
    "object_properties": "Events, rewards, monsters, quests, signs, mines, dwellings, garrisons, boats and obelisks",
    "players": "Heroes, tavern, personality, Grail guesses, towns, resources and visits",
    "towns": "Owners, coordinates, garrisons, names, recruits, buildings and spells",
    "heroes": "Coordinates, owners, stats, armies, names, skills, spells and artifacts",
    "hero_owner": "Owner per hero slot (0x40 = inactive or in tavern)",
    "hero_can_be_hired_by": "Bit mask of players eligible to hire each hero",
    "game_tail": "Grail, cheats, date, artifact market, visits, tents and cartographers",
    "fog_of_war": "Visibility bit mask and adjacent monster flag per tile",
    "portals": "Monolith channels, faction count and 40 transport vectors",
    "universities": "Four skill IDs per university",
    "creature_banks": "Guards, resources, reward creature and artifacts",
    "hota_state": "Previous turn log, coordinates, Pandora boxes, monsters, resources and player state",
    "hd_trailer": "HD+ trailer with HD3 marker, u32 and padding",
}


def section_label(section):
    return ui(section["purpose"], _SECTION_NAMES.get(section["name"], section["purpose"]))
