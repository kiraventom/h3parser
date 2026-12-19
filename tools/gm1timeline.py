#!/usr/bin/env python3
"""gm1timeline — во сколько шагов укладывается переход «день N-1 → день N».

Модуль ничего не парсит сам: он берёт то, что уже достал `gm1anim.extract_day`,
и раскладывает переход между двумя днями на **шаги** — перемещения героев
в порядке ходов (красный, синий, коричневый, зелёный, …). К шагам привязаны
последствия, и это главное, зачем модуль нужен:

  * **смена владельца** шахты, жилища и города происходит в тот момент, когда
    кружок захватившего героя приходит в точку объекта;
  * **побеждённый герой исчезает** только когда кружок его победителя приходит
    в клетку, где он стоит;
  * **выбывание игрока** (все его шахты и жилища становятся нейтральными)
    случается не раньше, чем захвачен его последний город и уничтожены все
    герои, — то есть на шаге, который это сделал последним;
  * всё, что привязать к шагу не удалось (в корпусе таких случаев нет, кроме
    выбывания), применяется в конце дня.

Откуда берётся порядок шагов: журнал прошлого хода (`hota_state.replay_events`)
даёт точную последовательность событий, но игроки в нём идут не по очереди
хода (у последнего в журнале всегда тот, кто ходил перед сохранением), поэтому
шаги сортируются по номеру игрока — красный ходит первым. Внутри игрока
порядок журнала сохраняется. Цепочки шагов героя непрерывны и заканчиваются
ровно в его позиции из следующего дня (проверено на 79 сейвах 1.8.1), так что
позиции героев можно просто интерполировать линейно.

Что модуль отдаёт:

  * `day_plan(prev, cur)` — шаги перехода с длительностями и эффектами;
  * `locate(plan, frac)` — по прогрессу дня (0…1) номер шага и его прогресс;
  * `scene(prev, cur, plan, frac)` — состояние карты «между днями»: позиции
    героев (вещественные), владельцы объектов, проведённые траектории, — всё
    в том же виде, что и дневные данные `extract_day`, поэтому рендер кадра
    один и тот же для статичного дня и для промежуточной сцены;
  * `static_scene(day)` — тот же вид из обычного дня (прогресс = 1).

Длительности: скорость перемещения постоянная (клеток в секунду), поэтому
день с длинными переходами играется дольше. Сегмент длиннее `TELEPORT_CELLS`
считается телепортом и показывается почти мгновенно — как и события
`teleport` (0x02) в журнале.
"""

import gm1map

GROUPS = ("towns", "mines", "dwellings")
NEUTRAL = 255                 # владелец «нейтрально» в сейве

TELEPORT_CELLS = 10           # длиннее — это уже не ходьба, а прыжок
TELEPORT_SEC = 0.03           # телепорт показываем мгновенно
MIN_SEC = 0.06                # даже шаг в одну клетку должен быть заметен
SPEED_DEFAULT = 12.0          # клеток в секунду
HOLD_SEC = 0.30               # пауза на итоговом кадре дня


# ---------------------------------------------------------------------------
# 1. Служебное: ключи объектов и позиции героев
# ---------------------------------------------------------------------------
def obj_key(obj):
    """Ключ объекта карты — его клетка с уровнем (позиция не меняется никогда)."""
    return (obj["x"], obj["y"], obj["z"])


def _heroes_by_id(day):
    return {h["hero_id"]: h for h in day["heroes"]}


def _owners(day, group):
    return {obj_key(o): o["owner"] for o in day[group]}


def _hero_z(prev, cur, hero_id):
    """Уровень героя: из дня, в который играем, иначе из предыдущего."""
    h = _heroes_by_id(cur).get(hero_id) or _heroes_by_id(prev).get(hero_id)
    return h["z"] if h else 0


# ---------------------------------------------------------------------------
# 2. План дня: шаги по очереди хода
# ---------------------------------------------------------------------------
def _steps(prev, cur):
    """Перемещения дня как шаги, отсортированные по очереди хода."""
    steps = []
    for order, mv in enumerate(cur["moves"]):
        hero_id = mv.get("hero")
        z = _hero_z(prev, cur, hero_id)
        dx = abs(mv["x2"] - mv["x1"])
        dy = abs(mv["y2"] - mv["y1"])
        step = {
            "order": order,                     # номер в журнале прошлого хода
            "player": mv["player"],
            "hero": hero_id,
            "a": (mv["x1"], mv["y1"], z),       # откуда
            "b": (mv["x2"], mv["y2"], z),       # куда
            "dist": max(dx, dy),
            "effects": [],
        }
        # телепорт: либо так помечено событие, либо сегмент не по-пешеходному длинный
        step["teleport"] = bool(mv.get("teleport")) or step["dist"] > TELEPORT_CELLS
        steps.append(step)
    # по очереди хода: красный, синий, коричневый, зелёный, …; внутри игрока —
    # как в журнале (stable sort)
    steps.sort(key=lambda s: (s["player"], s["order"]))
    return steps


def _arrives(step, cell, tol=1):
    """Шаг заканчивается в этой клетке (допуск ±1 — якоря объектов)."""
    return (abs(step["b"][0] - cell[0]) <= tol
            and abs(step["b"][1] - cell[1]) <= tol)


def _find_arrival(steps, player, cell, tol=1, skip_player=None):
    """Последний шаг игрока `player`, который заканчивается в клетке `cell`.

    Допуск ±1 клетка нужен из-за якорей объектов: у жилища 2×2 и у города 3×3
    в сейве стоит одна клетка, а герой встаёт на «вход» рядом с ней. Сначала
    ищем шаги на том же уровне, что и объект, и только потом — на любом
    (уровень героя по журналу восстанавливается приблизительно).
    `player=None` — любой игрок, `skip_player` — ни в коем случае не этот.
    Возвращает номер шага в плане или None.
    """
    fallback = None
    for i, step in enumerate(steps):
        if player is not None and step["player"] != player:
            continue
        if skip_player is not None and step["player"] == skip_player:
            continue
        if not _arrives(step, cell, tol):
            continue
        if step["b"][2] == cell[2]:
            fallback = i                        # точное попадание — берём его
        elif fallback is None:
            fallback = i
    return fallback


def _soldiers_gone(prev, cur):
    """Герои, которые были на карте в предыдущем дне и пропали в этом."""
    now = set(_heroes_by_id(cur))
    return {hid: h for hid, h in _heroes_by_id(prev).items() if hid not in now}


def _eliminated(prev, cur):
    """Игроки, которые потеряли и города, и героев именно в этом переходе."""
    out = []
    for p in range(gm1map.PLAYER_COUNT):
        had = (any(o["owner"] == p for o in prev["towns"])
               or any(h["owner"] == p for h in prev["heroes"]))
        has = (any(o["owner"] == p for o in cur["towns"])
               or any(h["owner"] == p for h in cur["heroes"]))
        if had and not has:
            out.append(p)
    return out


def day_plan(prev, cur, speed=SPEED_DEFAULT, hold=HOLD_SEC):
    """План перехода `prev` → `cur`: шаги по очереди хода, эффекты, длительности."""
    steps = _steps(prev, cur)
    gone = _soldiers_gone(prev, cur)

    # --- 1. побеждённые герои: исчезают на приходе победителя --------------
    gone_at = {}
    for hero_id, hero in gone.items():
        cell = (hero["x"], hero["y"], hero["z"])
        # ищем шаг любого другого игрока, который заканчивается в клетке гибели
        idx = _find_arrival(steps, None, cell, skip_player=hero["owner"])
        if idx is not None:
            steps[idx]["effects"].append({"kind": "hero_gone", "hero": hero_id})
            gone_at[hero_id] = idx

    # --- 2. смена владельцев: на приходе нового владельца ------------------
    changes = []
    for group in GROUPS:
        was = _owners(prev, group)
        for obj in cur[group]:
            key = obj_key(obj)
            old = was.get(key)
            new = obj["owner"]
            if old is None or old == new:
                continue
            idx = None
            if 0 <= new < gm1map.PLAYER_COUNT:
                idx = _find_arrival(steps, new, key)
            change = {"group": group, "key": key, "old": old, "new": new,
                      "step": idx}
            if idx is not None:
                steps[idx]["effects"].append({"kind": "owner", "group": group,
                                              "key": key, "owner": new})
            changes.append(change)

    # --- 3. выбывание игрока: после последнего города и последнего героя --
    for p in _eliminated(prev, cur):
        trigger = None
        for ch in changes:                       # последний отобранный город
            if ch["group"] == "towns" and ch["old"] == p and ch["step"] is not None:
                trigger = ch["step"] if trigger is None else max(trigger, ch["step"])
        for hero_id, idx in gone_at.items():     # последний погибший герой
            if gone[hero_id]["owner"] == p:
                trigger = idx if trigger is None else max(trigger, idx)
        if trigger is None:
            continue                             # привязать не к чему — конец дня
        for ch in changes:                       # его шахты и жилища — нейтральные
            if ch["old"] == p and ch["new"] == NEUTRAL:
                ch["step"] = trigger
                steps[trigger]["effects"].append({"kind": "owner",
                                                  "group": ch["group"],
                                                  "key": ch["key"],
                                                  "owner": NEUTRAL})

    # --- 4. вспышки захвата города ----------------------------------------
    closed = []
    for new_owner, town_idx, _old in cur["captures"]:
        if not 0 <= town_idx < len(cur["towns"]):
            continue
        town = cur["towns"][town_idx]
        key = obj_key(town)
        idx = None
        for ch in changes:
            if ch["group"] == "towns" and ch["key"] == key:
                idx = ch["step"]
        if idx is None:
            idx = _find_arrival(steps, new_owner, key)
        if idx is None:
            closed.append(key)                   # не привязали — вспыхнет в конце дня
        else:
            steps[idx]["effects"].append({"kind": "capture", "key": key})

    # --- 5. длительности: постоянная скорость, телепорт — мгновенно -------
    seconds = []
    for step in steps:
        if step["teleport"]:
            seconds.append(TELEPORT_SEC)
        else:
            seconds.append(max(MIN_SEC, step["dist"] / float(speed or 1.0)))
    total = sum(seconds) + max(0.0, hold)
    # границы шагов в долях дня: по ним locate ищет шаг без пересчёта
    # «секунды → доли» (иначе на стыке шагов получается local = 0.9999999)
    bounds, acc = [], 0.0
    for sec in seconds:
        acc += sec
        bounds.append(acc / total if total else 1.0)
    return {"steps": steps, "seconds": seconds, "hold": max(0.0, hold),
            "total": total, "speed": speed, "late": closed,
            "bounds": bounds}


def locate(plan, frac):
    """Прогресс дня (0…1) → (номер шага, прогресс шага 0…1).

    За последним шагом начинается пауза на итоговом кадре: возвращается
    `(len(steps), 1.0)`.
    """
    if not plan or not plan["steps"]:
        return 0, 1.0
    frac = max(0.0, min(1.0, float(frac)))
    start = 0.0
    for i, end in enumerate(plan["bounds"]):
        if frac < end:
            local = (frac - start) / (end - start) if end > start else 1.0
            return i, max(0.0, min(1.0, local))
        start = end
    return len(plan["steps"]), 1.0


# ---------------------------------------------------------------------------
# 3. Сцена: состояние карты между двумя днями
# ---------------------------------------------------------------------------
def _advance(heroes, step, local, cur_heroes):
    """Подвинуть героя шага на прогресс `local` (линейная интерполяция)."""
    hero_id = step["hero"]
    hero = heroes.get(hero_id)
    if hero is None:                     # героя наняли по ходу дня — встаёт на старт
        base = cur_heroes.get(hero_id)
        if base is None:
            return
        hero = dict(base)
        hero["x"], hero["y"], hero["z"] = step["a"]
        heroes[hero_id] = hero
    ax, ay, az = step["a"]
    bx, by, bz = step["b"]
    if step["teleport"]:
        # телепорт не размазываем по карте: стоит на месте и появляется в точке
        hero["x"], hero["y"], hero["z"] = (bx, by, bz) if local >= 1.0 else (ax, ay, az)
        return
    hero["x"] = ax + (bx - ax) * local
    hero["y"] = ay + (by - ay) * local
    hero["z"] = bz if local >= 1.0 else az


def _apply(owners, heroes, flashes, step):
    """Применить последствия доигранного шага."""
    for effect in step["effects"]:
        kind = effect["kind"]
        if kind == "owner":
            owners[effect["group"]][effect["key"]] = effect["owner"]
        elif kind == "hero_gone":
            heroes.pop(effect["hero"], None)
        elif kind == "capture":
            flashes.append(effect["key"])


def scene(prev, cur, plan, frac=1.0):
    """Состояние карты на прогрессе `frac` перехода `prev` → `cur`.

    Возвращает словарь той же формы, что и день из `extract_day`: по нему
    рисуется кадр, поэтому отдельной ветки рендера для анимации нет.
    """
    frac = max(0.0, min(1.0, float(frac)))
    cur_heroes = _heroes_by_id(cur)
    heroes = {h["hero_id"]: dict(h) for h in prev["heroes"]}
    owners = {group: _owners(prev, group) for group in GROUPS}
    flashes = []
    trails = []

    step_no, local = locate(plan, frac)
    for i, step in enumerate(plan["steps"]):
        if i > step_no:
            break
        _advance(heroes, step, 1.0 if i < step_no else local, cur_heroes)
        if i < step_no:
            trails.append((step["a"], step["b"]))
        else:
            # текущий шаг рисуется «хвостом» до места, где кружок уже прошёл
            here = heroes.get(step["hero"])
            if here is not None:
                trails.append((step["a"], (here["x"], here["y"], step["a"][2])))
        if i < step_no or local >= 1.0:
            _apply(owners, heroes, flashes, step)

    out = dict(cur)                       # дата, ход, имя файла и пр.
    if frac >= 1.0:                       # к концу дня — ровно данные нового дня
        out["heroes"] = [dict(h) for h in cur["heroes"]]
        for group in GROUPS:
            out[group] = [dict(o) for o in cur[group]]
        out["trails"] = [(step["a"], step["b"]) for step in plan["steps"]]
        out["flashes"] = [obj_key(cur["towns"][idx])
                          for _n, idx, _o in cur["captures"]
                          if 0 <= idx < len(cur["towns"])]
    else:
        out["heroes"] = list(heroes.values())
        for group in GROUPS:
            own = owners[group]
            out[group] = [dict(o, owner=own.get(obj_key(o), o["owner"]))
                          for o in cur[group]]
        out["trails"] = trails
        out["flashes"] = flashes + list(plan.get("late") or ())
    out["frac"] = frac
    # графики: точки едут линейно к значениям нового дня
    for field in ("gold_per", "towns_per", "army_per", "power_per"):
        if field in prev and field in cur:
            out[field] = [prev[field][p] + (cur[field][p] - prev[field][p]) * frac
                          for p in range(len(cur[field]))]
    # ресурсы в панели — так же: к концу дня в точности то, что в сейве
    if "res_per" in prev and "res_per" in cur:
        out["res_per"] = [
            [prev["res_per"][p][i]
             + (cur["res_per"][p][i] - prev["res_per"][p][i]) * frac
             for i in range(len(cur["res_per"][p]))]
            for p in range(len(cur["res_per"]))]
    return out


def static_scene(day):
    """День как сцена с прогрессом 1: те же траектории и вспышки, что в кадре."""
    out = dict(day)
    # z берётся из самой записи хода (`gm1anim.extract_day` кладёт уровень
    # героя): по нему кадр решает, на каком уровне рисовать стрелку
    out["trails"] = [((mv["x1"], mv["y1"], mv.get("z") or 0),
                      (mv["x2"], mv["y2"], mv.get("z") or 0))
                     for mv in day["moves"]]
    out["flashes"] = [obj_key(day["towns"][idx])
                      for _n, idx, _o in day["captures"]
                      if 0 <= idx < len(day["towns"])]
    out["frac"] = 1.0
    return out
