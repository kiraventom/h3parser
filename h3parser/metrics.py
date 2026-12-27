"""Серии метрик по дням, переломные точки и эвристические «флаги» ошибок."""
from ._report_locale import ui
from .events import day_label
from .i18n import tr
from .parse import totals

# Навыки, которые на Jebus Outcast либо вырезаны, либо почти бесполезны:
# ману возвращает город/Таун-портал, потери Ресом не лечатся.
DEAD_SKILLS = {
    "Mysticism", "Eagle Eye", "Learning", "Scholar", "First Aid", "Estates",
    "Intelligence", "Ballistics", "Artillery", "Leadership", "Luck",
}
KEY_SKILLS = {"Armorer", "Tactics", "Wisdom", "Logistics", "Pathfinding", "Air Magic"}


def build_series(days):
    """Развернуть дни в серии по цветам игроков."""
    labels = []
    colors = sorted({c for rec in days for c in rec["players"]})
    series = {c: [] for c in colors}
    for rec in days:
        labels.append(day_label(rec))
        for color in colors:
            player = rec["players"].get(color)
            if player is None:
                series[color].append(None)
            else:
                t = totals(player)
                t["heroes_detail"] = player["heroes"]
                series[color].append(t)
    return labels, colors, series


def _val(series, color, idx, key):
    row = series[color][idx]
    return 0 if row is None else row[key]


def ranges(indices, labels):
    """[3,4,5,9] -> ['1/1/4 – 1/1/6', '1/2/3']"""
    out, start, prev = [], None, None
    for i in indices:
        if start is None:
            start = prev = i
        elif i == prev + 1:
            prev = i
        else:
            out.append((start, prev))
            start = prev = i
    if start is not None:
        out.append((start, prev))
    return [labels[a] if a == b else f"{labels[a]} – {labels[b]}" for a, b in out]


def turning_points(days, self_color=0):
    labels, colors, series = build_series(days)
    others = [c for c in colors if c != self_color]
    info = {
        "labels": labels,
        "colors": colors,
        "series": series,
        "others": others,
        "status": {},
    }

    alive = lambda i: [c for c in others if series[c][i] is not None]
    first_beat_each = first_beat_sum = None
    weaker_than_sum, weaker_than_best = [], []
    for i, label in enumerate(labels):
        live = alive(i)
        if not live:
            continue
        mine = _val(series, self_color, i, "eff")
        best = max(_val(series, c, i, "eff") for c in live)
        total = sum(_val(series, c, i, "eff") for c in live)
        if mine < best:
            weaker_than_best.append(i)
        if len(live) >= 2 and mine > best and first_beat_each is None:
            first_beat_each = label
        if mine < total:
            weaker_than_sum.append(i)
        elif first_beat_sum is None:
            first_beat_sum = label

    jumps = []
    for i in range(1, len(labels)):
        prev = _val(series, self_color, i - 1, "eff")
        cur = _val(series, self_color, i, "eff")
        if prev:
            jumps.append((cur / prev, labels[i], prev, cur))
    jumps.sort(reverse=True)

    drops = []
    for i in range(1, len(labels)):
        prev = _val(series, self_color, i - 1, "eff")
        cur = _val(series, self_color, i, "eff")
        if prev and cur < prev * 0.5:
            drops.append(dict(day=labels[i], before=round(prev), after=round(cur),
                              ratio=round(cur / prev, 2)))

    peaks = {}
    for color in colors:
        best = max(range(len(labels)),
                   key=lambda i: _val(series, color, i, "eff"))
        peaks[color] = dict(day=labels[best], eff=round(_val(series, color, best, "eff")),
                            raw=round(_val(series, color, best, "raw")))

    last_weak_sum = max(weaker_than_sum) if weaker_than_sum else -1
    last_weak_best = max(weaker_than_best) if weaker_than_best else -1
    stable_sum = (labels[last_weak_sum + 1]
                  if 0 <= last_weak_sum + 1 < len(labels) else None)
    stable_best = (labels[last_weak_best + 1]
                   if 0 <= last_weak_best + 1 < len(labels) else None)

    info.update({
        "stable_from_sum": stable_sum,
        "stable_from_best": stable_best,
        "first_beat_each": first_beat_each,
        "first_beat_sum": first_beat_sum,
        "jumps": [(round(r, 2), d, round(a), round(b)) for r, d, a, b in jumps[:5]],
        "drops": drops,
        "peaks": peaks,
        "weaker_than_sum": ranges(weaker_than_sum, labels),
        "weaker_than_best": ranges(weaker_than_best, labels),
    })
    return info


def flags(days, self_color=0, gold_hoard_threshold=100_000, expansion_gap=10):
    """Эвристики «что похоже на ошибку». Это сигналы, а не приговоры."""
    labels, colors, series = build_series(days)
    out = {k: [] for k in ("dead_skills", "no_spellbook", "gold_hoard",
                           "expansion_gap", "army_wipes", "missing_key_skills",
                           "garrisonless", "notes")}

    first_spellbook = None
    seen_skills = {}
    for i, rec in enumerate(days):
        player = rec["players"].get(self_color)
        if not player:
            continue
        heroes = player["heroes"]
        if first_spellbook is None and any(h["spellbook"] for h in heroes):
            first_spellbook = labels[i]
        for hero in heroes:
            for skill, lvl in hero["skills"].items():
                if skill in DEAD_SKILLS and seen_skills.get(skill) != lvl:
                    out["dead_skills"].append(dict(day=labels[i], skill=skill, level=lvl))
                seen_skills[skill] = lvl

    out["no_spellbook"] = {
        "first_day_with_spellbook": first_spellbook,
        "days_without": (labels.index(first_spellbook) if first_spellbook else len(labels)),
    }

    # золото лежит, армия не растёт (только пока есть живые противники)
    others = [c for c in colors if c != self_color]
    for i in range(1, len(labels)):
        prev = series[self_color][i - 1]
        cur = series[self_color][i]
        if not prev or not cur or cur["gold"] is None:
            continue
        if not any(series[c][i] is not None for c in others):
            continue
        flat = abs(cur["eff"] - prev["eff"]) <= max(1, 0.05 * prev["eff"])
        if cur["gold"] >= gold_hoard_threshold and flat:
            out["gold_hoard"].append(dict(day=labels[i], gold=cur["gold"],
                                          eff=round(cur["eff"]),
                                          towns=cur["towns"]))

    # долгие паузы без новых городов
    last_town_day, last_towns = None, None
    for i, rec in enumerate(days):
        player = rec["players"].get(self_color)
        if not player:
            continue
        towns = totals(player)["towns"]
        if last_towns is None or towns > last_towns:
            if last_towns is not None and last_town_day is not None:
                gap = i - last_town_day
                if gap >= expansion_gap:
                    out["expansion_gap"].append(dict(start=labels[last_town_day],
                                                     end=labels[i - 1], days=gap,
                                                     towns=last_towns))
            last_town_day, last_towns = i, towns

    # обвалы армии
    info = turning_points(days, self_color)
    out["army_wipes"] = info["drops"]

    # ключевые навыки, которых нет к концу партии
    last = None
    for rec in days:
        if self_color in rec["players"]:
            last = rec["players"][self_color]
    if last and last["heroes"]:
        skills = set(last["heroes"][0]["skills"])
        out["missing_key_skills"] = sorted(KEY_SKILLS - skills)
        if "Armorer" not in skills:
            out["notes"].append(
                ui("{armorer} не взят: на JO потери армий не лечатся (нет {resurrection}/{cure}), "
                   "поэтому −15 % физического урона стоят дороже обычного.",
                   "The hero lacks {armorer}. JO has no {resurrection} or {cure}, so reducing "
                   "physical damage by 15% is more valuable than usual.")
                .format(armorer=tr("Armorer"), resurrection=tr("Resurrection"), cure=tr("Cure")))

    # города без гарнизонов при большом числе городов
    risky = 0
    total = 0
    for rec in days:
        player = rec["players"].get(self_color)
        if not player:
            continue
        t = totals(player)
        if t["towns"] >= 6:
            total += 1
            if t["garrison_ai"] == 0:
                risky += 1
    if total:
        out["garrisonless"] = {"days": risky, "of": total,
                               "share": round(100 * risky / total)}

    return out
