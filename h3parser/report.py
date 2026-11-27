"""Сборка артефактов отчёта: CSV, SVG-графики и markdown-сводка."""
import csv
import os

from .events import day_label, all_events
from .metrics import build_series, turning_points, flags
from .parse import COLOR_RU, totals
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
    kind = (towns[0].get("type_ru") or towns[0]["type_name"]) if towns else "?"
    name = COLOR_RU.get(color, str(color))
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
            town_markers.append({"index": idx, "label": "+" + event["text"].split("взят город ")[-1].split(" (")[0]})
        elif kind == "player_gone":
            kill_markers.append({"index": idx, "label": "−игрок " + COLOR_RU.get(color, str(color))})
        elif kind == "artifact_gained" and "Angelic Alliance" in event["text"]:
            aa_markers.append({"index": idx, "label": "Ангельский союз"})

    markers = town_markers + kill_markers
    markers.sort(key=lambda m: m["index"])

    kind_map = {}
    for color in colors:
        towns = (days[0]["players"].get(color) or {}).get("towns") or []
        if towns:
            kind_map[color] = towns[0].get("type_ru") or towns[0].get("type_name")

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
                "name": "свой: без статов",
                "values": [None if row is None else round(row["raw"]) for row in series[self_color]],
                "color": PALETTE[0],
                "width": 1.2,
                "dash": "2 2",
            })
        path = os.path.join(outdir, name)
        line_chart(path, labels, items, title=title, y_label=y_label,
                   markers=markers + aa_markers, bands=_bands(series, colors, self_color))
        charts[key] = path
        return path

    charts["eff"] = build("power_eff.svg", "Эффективная сила: армия + гарнизоны × статы героя",
                          "сила, AI value", "eff", with_raw=True)
    charts["raw"] = build("power_raw.svg", "Сила без статов героя (только AI value армий и гарнизонов)",
                          "сила, AI value", "raw")
    charts["towns"] = build("towns.svg", "Города по дням", "городов", "towns")
    return charts


def _legend(color, self_color, colors, kind_map=None):
    if color == self_color:
        return "свой"
    kind = (kind_map or {}).get(color)
    return f"{COLOR_RU.get(color, color)} ({kind})" if kind else f"{COLOR_RU.get(color, color)}"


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

    add("# Разбор серии сейвов Heroes III")
    add("")
    add("## Что на входе")
    add("")
    add(f"- Карта: **{meta.get('name')}**")
    add(f"- Шаблон/описание: {meta.get('desc')}")
    add(f"- Игра: {meta.get('game')} (версия сейва: {meta.get('version')})")
    add(f"- Сейвов разобрано: **{len(days)}**, диапазон `{labels[0]}` – `{labels[-1]}` "
        f"(формат имени: месяц/неделя/день)")
    if ctx["skipped"]:
        add(f"- Пропущено файлов без читаемой даты: {len(ctx['skipped'])}")
    add(f"- Разбираемый игрок: **{_player_label(self_color, series, first)}** "
        f"(цвет {self_color}); остальные считаются противниками")
    add(f"- Модель силы: AI value армии × множители атаки и защиты героя (эталон {ctx['ref']}/{ctx['ref']}), "
        f"гарнизоны городов — без множителя")
    add("")

    add("## Итог по игрокам")
    add("")
    rows = []
    for color in colors:
        player = last["players"].get(color)
        if player is None:
            rows.append([_player_label(color, series, first), 0, "-", "-", "-", "-", "-", "выбыл"])
            continue
        t = totals(player)
        peak = info["peaks"].get(color, {})
        rows.append([_player_label(color, series, first), t["towns"], t["gold"], t["level"],
                     _stats_str(player["heroes"]), round(t["raw"]), round(t["eff"]),
                     f"{peak.get('eff', 0)} ({peak.get('day', '-')})"])
    add(_table(["игрок", "города", "золото", "уровень", "статы", "raw", "eff", "пик eff (день)"], rows))
    add("")

    add("## Переломные точки")
    add("")
    add(f"- Первый день, когда «свой» сильнее **каждого** отдельного противника: "
        f"**{info['first_beat_each'] or 'не было'}**; без отставаний после — "
        f"**{info['stable_from_best'] or 'не наступил'}**")
    add(f"- Первый день, когда «свой» сильнее **суммы** живых противников: "
        f"**{info['first_beat_sum'] or 'не было'}**; без отставаний после — "
        f"**{info['stable_from_sum'] or 'не наступил'}**")
    if info["jumps"]:
        add("- Самые большие суточные скачки (eff, раз): " +
            ", ".join(f"{d} ×{r}" for r, d, _a, _b in info["jumps"][:4]))
    if info["drops"]:
        add("- Обвалы армии (>50 % за день): " +
            "; ".join(f"{d['day']} {d['before']} → {d['after']}" for d in info["drops"]))
    if info["weaker_than_sum"]:
        add(f"- Периоды, когда «свой» слабее суммы противников: {', '.join(info['weaker_than_sum'])}")
    if info["weaker_than_best"]:
        add(f"- Периоды, когда «свой» слабее сильнейшего противника: {', '.join(info['weaker_than_best'])}")
    add("")

    add("## Хронология ключевых событий")
    add("")
    rows = []
    for event in events:
        kind, is_self = event["kind"], event["color"] == self_color
        if kind in ("town_gained", "town_lost", "player_gone", "hero_lost", "hero_new"):
            pass
        elif kind == "artifact_gained" and is_self and "Spell Scroll" not in event["text"]:
            pass
        elif kind == "skill_new" and is_self:
            pass
        else:
            continue
        who = "свой" if is_self else _player_label(event["color"], series, first)
        rows.append([event["day"], who, event["text"]])
    add(_table(["день", "игрок", "событие"], rows))
    add("")

    add("## Сигналы «похоже на ошибку» (эвристики, не приговоры)")
    add("")
    dead = flag["dead_skills"]
    if dead:
        add("- Сомнительные навыки: " + "; ".join(f"{d['day']} {d['skill']}={d['level']}" for d in dead))
    else:
        add("- Сомнительных навыков не найдено")
    ns = flag["no_spellbook"]
    add(f"- Книга магии: первые заклинания — {ns['first_day_with_spellbook'] or 'так и не появились'} "
        f"({ns['days_without']} дней без магии)")
    if flag["gold_hoard"]:
        days_hoard = [x["day"] for x in flag["gold_hoard"]]
        top = max(flag["gold_hoard"], key=lambda x: x["gold"])
        add(f"- Золото лежало без дела (армия не росла при живых противниках): "
            f"{len(days_hoard)} дн., максимум в казне {top['gold']} ({top['day']})")
    if flag["expansion_gap"]:
        add("- Паузы без новых городов: " +
            "; ".join(f"{g['start']} – {g['end']} ({g['days']} дн.)" for g in flag["expansion_gap"]))
    if flag["army_wipes"]:
        add("- Обвалы армии: " +
            "; ".join(f"{d['day']} ({d['before']} → {d['after']})" for d in flag["army_wipes"]))
    if flag["missing_key_skills"]:
        add("- К концу партии нет: " + ", ".join(flag["missing_key_skills"]))
    if flag["garrisonless"]:
        g = flag["garrisonless"]
        add(f"- Города без гарнизонов: {g['days']} из {g['of']} дней с 6+ городами "
            f"({g['share']} %) — для JO это норма, но это же и окно для контрудара")
    for note in flag["notes"]:
        add(f"- {note}")
    add("")

    add("## Файлы")
    add("")
    for key, file in ctx["charts"].items():
        add(f"- `{os.path.basename(file)}` — график ({key})")
    add("- `days.csv` — таблица по дням (города, золото, статы, raw и eff по каждому игроку)")
    add("- `days.json` — полный разбор сейвов (герои, армии, навыки, артефакты)")
    add("")

    add("## Чек-лист для текстового разбора")
    add("")
    add("1. Разбить партию на 3 фазы по кривой eff и появлению городов.")
    add("2. Назвать перелом: не «когда стало больше армии», а когда противник потерял "
        "возможность отвечать (экономика, артефакт, гибель героя).")
    add("3. Проверить сигналы выше глазами: сверить с хронологией, не является ли «обвал» "
        "перекладыванием армии в гарнизон или обычным разменом.")
    add("4. Для каждого обвинения указать день, числа и чем это подтверждается в сейвах.")
    add("5. Отметить, что сделано правильно (защита от ретрита, блокеры, тайминги артефактов).")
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
