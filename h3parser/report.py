"""Сборка артефактов отчёта: CSV, SVG-графики и markdown-сводка."""
import csv
import os

from ._report_locale import color_name, town_name, ui
from .events import all_events
from .i18n import language, tr
from .metrics import build_series, turning_points, flags
from .parse import totals
from .svgchart import line_chart

PALETTE = ["#c0392b", "#2c6fa8", "#d35400", "#7d3c98",
           "#16a085", "#8e44ad", "#2c3e50", "#c2185b"]


def _stats_str(heroes):
    if not heroes:
        return "-"
    return "; ".join(f"{h['attack']}/{h['defense']}/{h['power']}/{h['knowledge']}"
                     for h in heroes)


def write_csv(path, labels, colors, series, self_color):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        header = ["day", "month", "week", "daynum"]
        for color in colors:
            prefix = "self" if color == self_color else f"c{color}"
            header += [f"{prefix}_towns", f"{prefix}_gold", f"{prefix}_level",
                       f"{prefix}_stats", f"{prefix}_hero_ai", f"{prefix}_garrison",
                       f"{prefix}_raw", f"{prefix}_eff"]
        header += ["bots_raw", "bots_eff"]
        writer.writerow(header)
        for i, label in enumerate(labels):
            m, w, d = label.split("/")
            row = [label, m, w, d]
            for color in colors:
                data = series[color][i]
                if data is None:
                    row += ["", "", "", "", "", "", "", ""]
                else:
                    row += [data["towns"], data["gold"], data["level"],
                            _stats_str(data["heroes_detail"]), round(data["hero_ai"]),
                            round(data["garrison_ai"]), round(data["raw"]), round(data["eff"])]
            bots_raw = sum(series[c][i]["raw"] for c in colors
                           if c != self_color and series[c][i] is not None) or 0
            bots_eff = sum(series[c][i]["eff"] for c in colors
                           if c != self_color and series[c][i] is not None) or 0
            row += [round(bots_raw), round(bots_eff)]
            writer.writerow(row)
    return path


def _player_label(color, series, first_record):
    player = first_record["players"].get(color, {})
    towns = player.get("towns") or []
    kind = town_name(towns[0]) if towns else "?"
    name = color_name(color)
    return f"{name} ({kind})"


def write_charts(outdir, labels, colors, series, self_color, days, events):
    charts = {}
    town_markers, kill_markers, aa_markers = [], [], []
    for event in events:
        kind, color = event["kind"], event["color"]
        try:
            idx = labels.index(event["day"])
        except ValueError:
            continue
        if kind == "town_gained" and color == self_color:
            town_markers.append({"index": idx, "label": "+" + event["town"]})
        elif kind == "player_gone":
            kill_markers.append({"index": idx, "label": ui("−игрок ", "−player ") + color_name(color)})
        elif kind == "artifact_gained" and "Angelic Alliance" in event["artifacts"]:
            name = tr("Angelic Alliance") if language() else "Ангельский союз"
            aa_markers.append({"index": idx, "label": name})

    markers = town_markers + kill_markers
    markers.sort(key=lambda m: m["index"])

    kind_map = {}
    for color in colors:
        towns = (days[0]["players"].get(color) or {}).get("towns") or []
        if towns:
            kind_map[color] = town_name(towns[0])

    def build(name, title, y_label, key, with_raw=False):
        items = []
        for pos, color in enumerate(colors):
            values = [None if row is None else round(row[key]) for row in series[color]]
            items.append({
                "name": _legend(color, self_color, colors, kind_map),
                "values": values,
                "color": PALETTE[pos % len(PALETTE)],
                "width": 2.4 if color == self_color else 1.6,
                "fill": color == self_color,
                "dash": None if color == self_color else "5 3",
            })
        if with_raw and self_color in series:
            items.append({
                "name": ui("свой: без статов", "selected player: no stats"),
                "values": [None if row is None else round(row["raw"]) for row in series[self_color]],
                "color": PALETTE[0],
                "width": 1.2,
                "dash": "2 2",
            })
        path = os.path.join(outdir, name)
        line_chart(path, labels, items, title=title, y_label=y_label,
                   markers=markers + aa_markers, bands=_bands(series, colors, self_color))
        charts[key] = path

    power_label = ui("сила, AI value", "power, AI value")
    build("power_eff.svg",
          ui("Эффективная сила: армия + гарнизоны × статы героя",
             "Effective power: hero armies adjusted for stats, plus garrisons"),
          power_label, "eff", with_raw=True)
    build("power_raw.svg",
          ui("Сила без статов героя (только AI value армий и гарнизонов)",
             "Power without hero stats (army and garrison AI value)"),
          power_label, "raw")
    build("towns.svg", ui("Города по дням", "Towns by day"), ui("городов", "towns"), "towns")
    return charts


def _legend(color, self_color, colors, kind_map=None):
    if color == self_color:
        return ui("свой", "selected player")
    kind = (kind_map or {}).get(color)
    return f"{color_name(color)} ({kind})" if kind else color_name(color)


def _bands(series, colors, self_color):
    """Светлая подсветка периода, когда «свой» сильнее суммы остальных."""
    others = [c for c in colors if c != self_color]
    bands, start = [], None
    for i, row in enumerate(series[self_color]):
        live = [series[c][i] for c in others if series[c][i] is not None]
        ahead = bool(live) and row is not None and row["eff"] > sum(r["eff"] for r in live)
        if ahead and start is None:
            start = i
        elif not ahead and start is not None:
            if i - start >= 2:
                bands.append((start, i - 1))
            start = None
    if start is not None:
        bands.append((start, len(series[self_color]) - 1))
    return bands


def _table(header, rows):
    out = ["| " + " | ".join(header) + " |",
           "|" + "|".join(["---"] * len(header)) + "|"]
    for row in rows:
        out.append("| " + " | ".join(str(x) for x in row) + " |")
    return "\n".join(out)


def write_markdown(path, ctx):
    days = ctx["days"]
    labels = ctx["labels"]
    colors = ctx["colors"]
    series = ctx["series"]
    self_color = ctx["self_color"]
    info = ctx["turning"]
    flag = ctx["flags"]
    events = ctx["events"]
    meta = days[0]["map"]

    first = days[0]
    last = days[-1]
    lines = []
    add = lines.append

    add(ui("# Разбор серии сейвов Heroes III", "# Heroes III save series analysis"))
    add("")
    add(ui("## Что на входе", "## Input"))
    add("")
    add(ui("- Карта: ", "- Map: ") + f"**{meta.get('name')}**")
    add(ui("- Шаблон/описание: ", "- Template/description: ") + str(meta.get("desc")))
    add(ui("- Игра: {game} (версия сейва: {version})", "- Game: {game} (save version: {version})")
        .format(game=meta.get("game"), version=meta.get("version")))
    add(ui("- Сейвов разобрано: **{count}**, диапазон `{first}` – `{last}` (формат имени: месяц/неделя/день)",
           "- Saves analyzed: **{count}**, range `{first}` – `{last}` (filename format: month/week/day)")
        .format(count=len(days), first=labels[0], last=labels[-1]))
    if ctx["skipped"]:
        add(ui("- Пропущено файлов без читаемой даты: ", "- Files skipped without a readable date: ")
            + str(len(ctx["skipped"])))
    add(ui("- Разбираемый игрок: **{player}** (цвет {color}); остальные считаются противниками",
           "- Selected player: **{player}** (color {color}). All other players count as opponents.")
        .format(player=_player_label(self_color, series, first), color=self_color))
    add(ui("- Модель силы: AI value армии × множители атаки и защиты героя (эталон {ref}/{ref}), "
           "гарнизоны городов — без множителя",
           "- Power model: army AI value × hero attack and defense multipliers (reference {ref}/{ref}). "
           "Town garrisons use unmodified AI value.").format(ref=ctx["ref"]))
    add("")

    add(ui("## Итог по игрокам", "## Player summaries"))
    add("")
    rows = []
    for color in colors:
        player = last["players"].get(color)
        if player is None:
            rows.append([_player_label(color, series, first), 0, "-", "-", "-", "-", "-", ui("выбыл", "eliminated")])
            continue
        t = totals(player)
        peak = info["peaks"].get(color, {})
        rows.append([_player_label(color, series, first), t["towns"], t["gold"], t["level"],
                     _stats_str(player["heroes"]), round(t["raw"]), round(t["eff"]),
                     f"{peak.get('eff', 0)} ({peak.get('day', '-')})"])
    add(_table(ui(["игрок", "города", "золото", "уровень", "статы", "raw", "eff", "пик eff (день)"],
                  ["player", "towns", "gold", "level", "stats", "raw", "eff", "peak eff (day)"]), rows))
    add("")

    add(ui("## Переломные точки", "## Turning points"))
    add("")
    add(ui("- Первый день, когда «свой» сильнее **каждого** отдельного противника: "
           "**{first}**; без отставаний после — **{stable}**",
           "- First day stronger than **each** opponent individually: **{first}**. "
           "Consistently ahead from: **{stable}**.")
        .format(first=info["first_beat_each"] or ui("не было", "never"),
                stable=info["stable_from_best"] or ui("не наступил", "never")))
    add(ui("- Первый день, когда «свой» сильнее **суммы** живых противников: "
           "**{first}**; без отставаний после — **{stable}**",
           "- First day stronger than surviving opponents **combined**: **{first}**. "
           "Consistently ahead from: **{stable}**.")
        .format(first=info["first_beat_sum"] or ui("не было", "never"),
                stable=info["stable_from_sum"] or ui("не наступил", "never")))
    if info["jumps"]:
        add(ui("- Самые большие суточные скачки (eff, раз): ", "- Largest daily changes (effective power multiplier): ") +
            ", ".join(f"{d} ×{r}" for r, d, _a, _b in info["jumps"][:4]))
    if info["drops"]:
        add(ui("- Обвалы армии (>50 % за день): ", "- Army losses (>50% in a day): ") +
            "; ".join(f"{d['day']} {d['before']} → {d['after']}" for d in info["drops"]))
    if info["weaker_than_sum"]:
        add(ui("- Периоды, когда «свой» слабее суммы противников: ",
               "- Periods weaker than opponents combined: ") + ", ".join(info["weaker_than_sum"]))
    if info["weaker_than_best"]:
        add(ui("- Периоды, когда «свой» слабее сильнейшего противника: ",
               "- Periods weaker than the strongest opponent: ") + ", ".join(info["weaker_than_best"]))
    add("")

    add(ui("## Хронология ключевых событий", "## Timeline of key events"))
    add("")
    rows = []
    for event in events:
        kind, is_self = event["kind"], event["color"] == self_color
        if kind in ("town_gained", "town_lost", "player_gone", "hero_lost", "hero_new"):
            pass
        elif (kind == "artifact_gained" and is_self
              and not any("Spell Scroll" in artifact for artifact in event["artifacts"])):
            pass
        elif kind == "skill_new" and is_self:
            pass
        else:
            continue
        who = ui("свой", "selected player") if is_self else _player_label(event["color"], series, first)
        rows.append([event["day"], who, event["text"]])
    add(_table(ui(["день", "игрок", "событие"], ["day", "player", "event"]), rows))
    add("")

    add(ui("## Сигналы «похоже на ошибку» (эвристики, не приговоры)", "## Potential mistakes (heuristics)"))
    add("")
    dead = flag["dead_skills"]
    if dead:
        add(ui("- Сомнительные навыки: ", "- Questionable skills: ") + "; ".join(f"{d['day']} {tr(d['skill'])}={tr(d['level'])}" for d in dead))
    else:
        add(ui("- Сомнительных навыков не найдено", "- No questionable skills found"))
    ns = flag["no_spellbook"]
    add(ui("- Книга магии: первые заклинания — {day} ({days} дней без магии)",
           "- Spellbook: first spells on {day} ({days} days without spells)")
        .format(day=ns["first_day_with_spellbook"] or ui("так и не появились", "no recorded day"),
                days=ns["days_without"]))
    if flag["gold_hoard"]:
        days_hoard = [x["day"] for x in flag["gold_hoard"]]
        top = max(flag["gold_hoard"], key=lambda x: x["gold"])
        add(ui("- Золото лежало без дела (армия не росла при живых противниках): "
               "{days} дн., максимум в казне {gold} ({day})",
               "- Gold sat unused while opponents survived and the army stayed the same size: "
               "{days} days, peak treasury {gold} ({day})")
            .format(days=len(days_hoard), gold=top["gold"], day=top["day"]))
    if flag["expansion_gap"]:
        add(ui("- Паузы без новых городов: ", "- Gaps without capturing towns: ") +
            "; ".join(ui("{start} – {end} ({days} дн.)", "{start} – {end} ({days} days)").format(**g) for g in flag["expansion_gap"]))
    if flag["army_wipes"]:
        add(ui("- Обвалы армии: ", "- Army losses: ") +
            "; ".join(f"{d['day']} ({d['before']} → {d['after']})" for d in flag["army_wipes"]))
    if flag["missing_key_skills"]:
        add(ui("- К концу партии нет: ", "- Skills missing at the end of the game: ") + ", ".join(map(tr, flag["missing_key_skills"])))
    if flag["garrisonless"]:
        g = flag["garrisonless"]
        add(ui("- Города без гарнизонов: {days} из {of} дней с 6+ городами "
               "({share} %) — для JO это норма, но это же и окно для контрудара",
               "- Undefended towns: {days} of {of} days with 6+ towns ({share}%). "
               "Common on JO, and an opening for a counterattack.").format(**g))
    for note in flag["notes"]:
        add(f"- {note}")
    add("")

    add(ui("## Файлы", "## Files"))
    add("")
    for key, file in ctx["charts"].items():
        add(f"- `{os.path.basename(file)}` — " + ui("график", "chart") + f" ({key})")
    add(ui("- `days.csv` — таблица по дням (города, золото, статы, raw и eff по каждому игроку)", "- `days.csv` — daily towns, gold, stats, raw and effective power for each player"))
    add(ui("- `days.json` — полный разбор сейвов (герои, армии, навыки, артефакты)", "- `days.json` — complete parsed save data (heroes, armies, skills, artifacts)"))
    add("")

    add(ui("## Чек-лист для текстового разбора", "## Checklist for reviewing the game"))
    add("")
    add(ui("1. Разбить партию на 3 фазы по кривой eff и появлению городов.", "1. Divide the game into three phases based on effective power and town captures."))
    add(ui("2. Назвать перелом: не «когда стало больше армии», а когда противник потерял "
           "возможность отвечать (экономика, артефакт, гибель героя).",
           "2. Identify when the opponent lost the ability to respond (economy, artifact, hero loss)."))
    add(ui("3. Проверить сигналы выше глазами: сверить с хронологией, не является ли «обвал» "
           "перекладыванием армии в гарнизон или обычным разменом.",
           "3. Check each alert against the timeline for garrison transfers or ordinary exchanges."))
    add(ui("4. Для каждого обвинения указать день, числа и чем это подтверждается в сейвах.", "4. Give the day, numbers, and evidence from the saves for each finding."))
    add(ui("5. Отметить, что сделано правильно (защита от ретрита, блокеры, тайминги артефактов).", "5. Note what went well (retreat prevention, blockers, artifact timing)."))
    add("")

    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    return path


def build_all(outdir, days, self_color=0, ref=15, skipped=()):
    labels, colors, series = build_series(days)
    info = turning_points(days, self_color)
    flag = flags(days, self_color)
    events = all_events(days)
    os.makedirs(outdir, exist_ok=True)
    ctx = dict(days=days, labels=labels, colors=colors, series=series,
               self_color=self_color, turning=info, flags=flag, events=events,
               ref=ref, skipped=list(skipped))
    ctx["charts"] = write_charts(outdir, labels, colors, series, self_color, days, events)
    write_csv(os.path.join(outdir, "days.csv"), labels, colors, series, self_color)
    write_markdown(os.path.join(outdir, "report.md"), ctx)
    return ctx
