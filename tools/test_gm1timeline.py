#!/usr/bin/env python3
"""Проверка `tools/gm1timeline.py` — плана дня и сцены между днями.

Запуск: python3 tools/test_gm1timeline.py     (код 0 — всё PASS)

Проверяется то, ради чего модуль и появился: день раскладывается на шаги,
шаги идут по очереди хода, а значки на карте меняются в тот момент, когда
кружок героя приезжает в точку, а не раньше и не позже:

  1. шаги — это ровно перемещения дня, по очереди хода (0 → 1 → 2 → …);
  2. цепочки шагов одного героя непрерывны, конец дня = данные нового дня,
     начало дня = данные предыдущего;
  3. позиция героя между шагами интерполируется линейно (середина отрезка —
     ровно середина);
  4. смена владельца шахты/жилища/города — на шаге прихода героя-владельца
     в точку объекта (±1 клетка: у объектов якорь не там, где встаёт герой);
  5. побеждённый герой исчезает на шаге прихода победителя, до этого — стоит;
  6. выбывший игрок теряет шахты и жилища не раньше последнего города
     и последней гибели героя;
  7. графики едут линейно: значение на середине дня — середина между днями;
  8. длительности: шаг = путь / скорость, телепорт — почти мгновенный,
     `locate()` покрывает весь день и не врёт на границах шагов.

Корпуса берутся те же, что у остальных тестов (`GM1_SAVES_OLD`,
`GM1_SAVES_NEW`), по умолчанию — примеры в `examples/saves`. На полном
корпусе проверок больше: там есть и выбывание игроков, и гибель героев.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gm1anim                                                       # noqa: E402
import gm1map                                                        # noqa: E402
import gm1timeline as tl                                             # noqa: E402

REPO = os.path.dirname(HERE)
CORPUS = (
    ("old 1.7.3 (180x180, 1 уровень)",
     os.environ.get("GM1_SAVES_OLD")
     or os.path.join(REPO, "examples", "saves", "old")),
    ("new 1.8.1 (108x108, 2 уровня)",
     os.environ.get("GM1_SAVES_NEW")
     or os.path.join(REPO, "examples", "saves", "new")),
)
FAILS = []


def check(name, ok, detail=""):
    print("%-5s %-64s %s" % ("PASS" if ok else "FAIL", name, detail))
    if not ok:
        FAILS.append(name)


def load(folder):
    return [gm1anim.extract_day(p) for p in gm1anim.list_saves(folder, None, None)]


def consecutive(days):
    """Пары соседних дней партии.

    В примерах лежат сейвы через промежутки (111 → 211 → 323), а журнал
    прошлого хода в сейве описывает только один ход. Поэтому строгие проверки
    «шаг за шагом» делаются по соседним дням, а конец перехода сверяется
    на всех парах.
    """
    return [(a, b) for a, b in zip(days, days[1:])
            if b["turn"] - a["turn"] == 1]


def key(obj):
    return (obj["x"], obj["y"], obj["z"])


def frac_before(plan, i):
    """Доля дня в момент, когда шаг `i` ещё не начался."""
    return plan["bounds"][i - 1] if i else 0.0


def frac_after(plan, i):
    """Доля дня в момент, когда шаг `i` уже доигран."""
    return plan["bounds"][i]


def owners(scene, group):
    return {key(o): o["owner"] for o in scene[group]}


# ---------------------------------------------------------------------------
def test_order_and_positions(label, days):
    bad_order, bad_len, gaps = 0, 0, 0
    for prev, cur in consecutive(days):
        plan = tl.day_plan(prev, cur)
        if len(plan["steps"]) != len(cur["moves"]):
            bad_len += 1
        players = [s["player"] for s in plan["steps"]]
        if players != sorted(players):
            bad_order += 1
        # цепочки шагов героя: каждый следующий начинается там, где кончился
        last = {}
        for step in plan["steps"]:
            was = last.get(step["hero"])
            if was is not None and was != step["a"][:2]:
                gaps += 1
            last[step["hero"]] = step["b"][:2]
    check("[%s] все перемещения дня стали шагами" % label, bad_len == 0,
          "дней с расхождением: %d" % bad_len)
    check("[%s] шаги идут по очереди хода (красный → синий → …)" % label,
          bad_order == 0, "дней с нарушением порядка: %d" % bad_order)
    check("[%s] цепочки шагов героя непрерывны" % label, gaps == 0,
          "разрывов: %d" % gaps)


def test_scene_ends(label, days):
    bad_end, bad_start = [], []
    for prev, cur in zip(days, days[1:]):
        plan = tl.day_plan(prev, cur)
        end = tl.scene(prev, cur, plan, 1.0)
        if (sorted((h["hero_id"], h["x"], h["y"], h["z"], h["owner"])
                   for h in end["heroes"]) !=
                sorted((h["hero_id"], h["x"], h["y"], h["z"], h["owner"])
                       for h in cur["heroes"])):
            bad_end.append((cur["stem"], "герои"))
        for group in tl.GROUPS:
            if owners(end, group) != owners(cur, group):
                bad_end.append((cur["stem"], group))
        if cur["turn"] - prev["turn"] != 1:
            continue                     # сейвы через промежуток: шаги не от prev
        start = tl.scene(prev, cur, plan, 0.0)
        if owners(start, "mines") != owners(prev, "mines"):
            bad_start.append(cur["stem"])
        if (sorted((h["hero_id"], h["x"], h["y"]) for h in start["heroes"]) !=
                sorted((h["hero_id"], h["x"], h["y"]) for h in prev["heroes"])):
            bad_start.append(cur["stem"])
    check("[%s] конец перехода = данные нового дня" % label, not bad_end,
          str(bad_end[:3]))
    check("[%s] начало перехода = данные предыдущего дня" % label,
          not bad_start, str(bad_start[:3]))


def test_interpolation(label, days):
    """Середина шага — ровно середина отрезка, и едет именно нужный герой."""
    checked, bad = 0, []
    for prev, cur in zip(days, days[1:]):
        plan = tl.day_plan(prev, cur)
        for i, step in enumerate(plan["steps"]):
            if step["teleport"] or step["a"][:2] == step["b"][:2]:
                continue
            start = tl.scene(prev, cur, plan, frac_before(plan, i))
            if not any(h["hero_id"] == step["hero"] for h in start["heroes"]):
                # герой погиб раньше по ходу дня — его оставшиеся шаги из
                # журнала уже ничего не двигают (и не должны)
                continue
            middle = (frac_before(plan, i) + frac_after(plan, i)) / 2.0
            scene = tl.scene(prev, cur, plan, middle)
            hero = [h for h in scene["heroes"] if h["hero_id"] == step["hero"]]
            if not hero:
                bad.append((cur["stem"], "герой исчез посреди своего шага"))
                continue
            want = ((step["a"][0] + step["b"][0]) / 2.0,
                    (step["a"][1] + step["b"][1]) / 2.0)
            got = (hero[0]["x"], hero[0]["y"])
            checked += 1
            if abs(got[0] - want[0]) > 1e-6 or abs(got[1] - want[1]) > 1e-6:
                bad.append((cur["stem"], step["hero"], want, got))
    check("[%s] герой между точками едет линейно" % label,
          checked > 0 and not bad, "проверено шагов: %d, ошибок: %d"
          % (checked, len(bad)) + ("" if not bad else " " + str(bad[:2])))


def test_owner_changes(label, days):
    """Владелец объекта меняется на шаге прихода героя нового владельца."""
    early, late, tied, total = [], [], 0, 0
    pairs = consecutive(days)
    if not pairs:
        print("      смена владельцев: нет соседних сейвов — проверка шага "
              "исключена")
    for prev, cur in pairs:
        plan = tl.day_plan(prev, cur)
        for group in tl.GROUPS:
            was = {key(o): o["owner"] for o in prev[group]}
            for obj in cur[group]:
                k, new = key(obj), obj["owner"]
                old = was.get(k)
                if old is None or old == new:
                    continue
                total += 1
                # шаг, на котором владелец должен смениться
                step_no = None
                for i, step in enumerate(plan["steps"]):
                    for effect in step["effects"]:
                        if (effect["kind"] == "owner" and effect["group"] == group
                                and effect["key"] == k):
                            step_no = i
                if step_no is None:
                    late.append((cur["stem"], group, k))       # смена в конце дня
                    continue
                tied += 1
                step = plan["steps"][step_no]
                if (abs(step["b"][0] - k[0]) > 1 or abs(step["b"][1] - k[1]) > 1):
                    # не приход героя: так бывает только при выбывании игрока
                    if new != tl.NEUTRAL:
                        early.append((cur["stem"], group, k))
                before = tl.scene(prev, cur, plan, frac_before(plan, step_no))
                after = tl.scene(prev, cur, plan, frac_after(plan, step_no))
                if owners(before, group)[k] != old or owners(after, group)[k] != new:
                    early.append((cur["stem"], group, k))
    if pairs:
        check("[%s] смена владельца привязана к шагу героя" % label,
              total == 0 or tied == total,
              "смен: %d, из них на шаге героя: %d" % (total, tied))
    check("[%s] значок перекрашивается ровно на этом шаге" % label,
          not early, str(early[:3]))


def test_hero_gone(label, days):
    tied, alone, bad = 0, 0, []
    pairs = consecutive(days)
    if not pairs:
        print("      гибель героев: нет соседних сейвов — проверка шага "
              "исключена")
    for prev, cur in pairs:
        plan = tl.day_plan(prev, cur)
        gone = tl._soldiers_gone(prev, cur)
        for hero_id in gone:
            step_no = None
            for i, step in enumerate(plan["steps"]):
                for effect in step["effects"]:
                    if effect["kind"] == "hero_gone" and effect["hero"] == hero_id:
                        step_no = i
            if step_no is None:
                alone += 1                                    # исчез в конце дня
                continue
            tied += 1
            before = {h["hero_id"] for h in
                      tl.scene(prev, cur, plan, frac_before(plan, step_no))["heroes"]}
            after = {h["hero_id"] for h in
                     tl.scene(prev, cur, plan, frac_after(plan, step_no))["heroes"]}
            if hero_id not in before:
                bad.append((cur["stem"], "исчез раньше прихода", hero_id))
            if hero_id in after:
                bad.append((cur["stem"], "не исчез на приходе", hero_id))
    if pairs:
        check("[%s] побеждённый герой исчезает на приходе победителя" % label,
              not bad, "привязано к шагу: %d, только в конце дня: %d%s"
              % (tied, alone, "" if not bad else " " + str(bad[:2])))


def test_elimination(label, days):
    cases, bad = 0, []
    for prev, cur in consecutive(days):
        plan = tl.day_plan(prev, cur)
        for player in tl._eliminated(prev, cur):
            cases += 1
            last_town, neutral = None, []
            for i, step in enumerate(plan["steps"]):
                for effect in step["effects"]:
                    if effect["kind"] != "owner":
                        continue
                    if effect["group"] == "towns" and effect["owner"] != player:
                        last_town = i
                    if effect["owner"] == tl.NEUTRAL:
                        neutral.append(i)
            if not neutral:
                continue
            moment = min(neutral)
            if last_town is not None and moment < last_town:
                bad.append((cur["stem"], "обнулил раньше последнего города"))
            # до обнуления у игрока были шахты/жилища, после — уже нет
            before = tl.scene(prev, cur, plan, frac_before(plan, moment))
            owned = [o for o in before["mines"] + before["dwellings"]
                     if o["owner"] == player]
            if not owned:
                bad.append((cur["stem"], "нечего обнулять"))
            after = tl.scene(prev, cur, plan, frac_after(plan, moment))
            if [o for o in after["mines"] + after["dwellings"]
                    if o["owner"] == player]:
                bad.append((cur["stem"], "не всё обнулил"))
            # и в самом новом дне у игрока действительно ничего нет
            if (any(o["owner"] == player for o in cur["towns"] + cur["mines"]
                    + cur["dwellings"])
                    or any(h["owner"] == player for h in cur["heroes"])):
                bad.append((cur["stem"], "игрок не выбыл"))
    if cases:
        check("[%s] выбывание: шахты и жилища гаснут после последнего города"
              % label, not bad,
              "выбываний: %d%s" % (cases, "" if not bad else " " + str(bad[:3])))
    else:
        print("      выбывания: в этом корпусе никто не выбывает — "
              "проверка пустая")
    return cases


def test_charts(label, days):
    bad = []
    for prev, cur in consecutive(days):
        plan = tl.day_plan(prev, cur)
        for frac in (0.25, 0.5, 0.75):
            scene = tl.scene(prev, cur, plan, frac)
            for field in ("gold_per", "towns_per", "army_per", "power_per"):
                for p in range(gm1map.PLAYER_COUNT):
                    want = prev[field][p] + (cur[field][p] - prev[field][p]) * frac
                    if abs(scene[field][p] - want) > 1e-9:
                        bad.append((cur["stem"], field, p))
    check("[%s] точки на графиках едут линейно" % label, not bad, str(bad[:3]))


def test_timing(label):
    """Длительности шагов: путь/скорость, телепорт мгновенный, locate() честен."""
    def day(moves, towns=()):
        base = {"heroes": [], "towns": list(towns), "mines": [], "dwellings": [],
                "moves": moves, "captures": [], "map_size": 108, "levels": 1,
                "turn": 2, "stem": "112", "date": (1, 1, 2), "fog": b"\0" * 11664,
                "players": [], "gold_per": [0] * 8, "towns_per": [0] * 8,
                "army_per": [0] * 8, "power_per": [0] * 8}
        return base

    prev = day([])
    cur = day([{"player": 0, "hero": 1, "x1": 10, "y1": 10, "x2": 16, "y2": 10,
                "teleport": False},
               {"player": 0, "hero": 1, "x1": 16, "y1": 10, "x2": 17, "y2": 10,
                "teleport": False},
               {"player": 0, "hero": 1, "x1": 17, "y1": 10, "x2": 90, "y2": 90,
                "teleport": True}])
    plan = tl.day_plan(prev, cur, speed=10.0, hold=0.5)
    check("[%s] шаг = путь / скорость" % label,
          abs(plan["seconds"][0] - 0.6) < 1e-9 and abs(plan["seconds"][1] - 0.1) < 1e-9,
          "%s" % [round(x, 3) for x in plan["seconds"]])
    check("[%s] телепорт показывается мгновенно" % label,
          plan["seconds"][2] <= tl.TELEPORT_SEC + 1e-9
          and plan["steps"][2]["teleport"],
          "%.3f с" % plan["seconds"][2])
    long_step = day([{"player": 1, "hero": 2, "x1": 0, "y1": 0, "x2": 0, "y2": 40,
                      "teleport": False}])
    plan2 = tl.day_plan(prev, long_step)
    check("[%s] длинный сегмент считается телепортом" % label,
          plan2["steps"][0]["teleport"], "dist 40")
    check("[%s] пауза в конце дня входит в длительность" % label,
          abs(plan["total"] - (sum(plan["seconds"]) + 0.5)) < 1e-9,
          "%.3f с" % plan["total"])
    # locate: на границе шага отдаёт следующий шаг, на конце — «пауза»
    edges = [tl.locate(plan, b) for b in plan["bounds"]]
    check("[%s] locate() на границе шагов переходит к следующему" % label,
          [i for i, _ in edges] == [1, 2, len(plan["steps"])], str(edges))
    check("[%s] locate(1.0) — пауза на итоговом кадре" % label,
          tl.locate(plan, 1.0)[0] == len(plan["steps"]))
    check("[%s] locate(0.0) — начало первого шага" % label,
          tl.locate(plan, 0.0) == (0, 0.0))
    halves = [tl.locate(plan, (0.0 + plan["bounds"][0]) / 2)]
    check("[%s] середина первого шага — прогресс ≈ 0.5" % label,
          abs(halves[0][1] - 0.5) < 1e-6, str(halves[0]))


# ---------------------------------------------------------------------------
def main():
    test_timing("план")
    for label, folder in CORPUS:
        if not os.path.isdir(folder):
            check("[%s] корпус на месте" % label, False, folder)
            continue
        days = load(folder)
        print("=== %s: %d дней, соседних пар %d"
              % (label, len(days), len(consecutive(days))))
        test_order_and_positions(label, days)
        test_scene_ends(label, days)
        test_interpolation(label, days)
        test_owner_changes(label, days)
        test_hero_gone(label, days)
        test_elimination(label, days)
        test_charts(label, days)
    print()
    if FAILS:
        print("ПРОВАЛЕНО: %d" % len(FAILS))
        for name in FAILS:
            print("  - %s" % name)
        return 1
    print("всё PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
