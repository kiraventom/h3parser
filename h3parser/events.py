"""События между соседними днями: города, герои, артефакты, навыки, заклинания."""

SKILL_ORDER = ["Basic", "Advanced", "Expert"]


def _town_keys(player):
    return {(t["x"], t["y"]): t for t in player["towns"]}


def _hero_index(player):
    return {h["index"]: h for h in player["heroes"]}


def _effects(hero):
    return set(hero["equipment"]) | set(hero["inventory"])


def day_label(rec):
    m, w, d = rec["day"]
    return f"{m}/{w}/{d}"


def diff(prev, cur):
    """Список событий между двумя записями (prev может быть None)."""
    events = []
    if prev is None:
        return events
    label = day_label(cur)
    prev_players, cur_players = prev["players"], cur["players"]

    for color, player in cur_players.items():
        before = prev_players.get(color)
        if before is None:
            events.append(dict(day=label, color=color, kind="player_seen",
                               text="игрок впервые появился в сейвах"))
            continue

        # города
        old_towns, new_towns = _town_keys(before), _town_keys(player)
        gained = new_towns.keys() - old_towns.keys()
        lost = old_towns.keys() - new_towns.keys()
        for key in sorted(gained):
            t = new_towns[key]
            events.append(dict(day=label, color=color, kind="town_gained",
                               text=f"взят город {t.get('type_ru') or t['type_name']} ({key[0]},{key[1]})"))
        for key in sorted(lost):
            t = old_towns[key]
            events.append(dict(day=label, color=color, kind="town_lost",
                               text=f"потерян город {t.get('type_ru') or t['type_name']} ({key[0]},{key[1]})"))

        # герои
        old_heroes, new_heroes = _hero_index(before), _hero_index(player)
        for idx in old_heroes.keys() - new_heroes.keys():
            h = old_heroes[idx]
            events.append(dict(day=label, color=color, kind="hero_lost",
                               text=f"герой исчез (был {h['level']} ур., армия {h['army_ai']})"))
        for idx in new_heroes.keys() - old_heroes.keys():
            h = new_heroes[idx]
            events.append(dict(day=label, color=color, kind="hero_new",
                               text=f"новый герой {h['level']} ур."))

        # уровни, навыки, заклинания, артефакты (по общему списку героев)
        for idx, hero in new_heroes.items():
            old = old_heroes.get(idx)
            if old is None:
                continue
            if (hero["level"] or 0) > (old["level"] or 0):
                events.append(dict(day=label, color=color, kind="level_up",
                                   text=f"уровень {old['level']} → {hero['level']}"))
            for skill, lvl in hero["skills"].items():
                was = old["skills"].get(skill)
                if was != lvl:
                    if was is None:
                        events.append(dict(day=label, color=color, kind="skill_new",
                                           text=f"навык {skill} = {lvl}"))
                    else:
                        events.append(dict(day=label, color=color, kind="skill_up",
                                           text=f"навык {skill}: {was} → {lvl}"))
            for spell in set(hero["spells"]) - set(old["spells"]):
                events.append(dict(day=label, color=color, kind="spell_new",
                                   text=f"заклинание {spell}"))
            gained_art = _effects(hero) - _effects(old)
            lost_art = _effects(old) - _effects(hero)
            if gained_art:
                events.append(dict(day=label, color=color, kind="artifact_gained",
                                   text="получено: " + ", ".join(sorted(gained_art))))
            if lost_art:
                events.append(dict(day=label, color=color, kind="artifact_lost",
                                   text="убрано: " + ", ".join(sorted(lost_art))))

    for color in prev_players.keys() - cur_players.keys():
        events.append(dict(day=label, color=color, kind="player_gone",
                           text="игрок выбыл (нет в сейве)"))

    return events


def all_events(days):
    events = []
    prev = None
    for rec in days:
        events += diff(prev, rec)
        prev = rec
    return events
