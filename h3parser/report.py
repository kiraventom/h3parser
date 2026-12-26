"""Сборка артефактов отчёта: CSV, SVG-графики и markdown-сводка."""
import csv
import os

from .events import all_events
from .i18n import game_name, tr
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
    kind = game_name(towns[0]["type_name"]) if towns else "?"
    name = tr(COLOR_RU.get(color, str(color)))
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
            kill_markers.append({"index": idx, "label": tr("−игрок ") + tr(COLOR_RU.get(color, str(color)))})
        elif kind == "artifact_gained" and "Angelic Alliance" in event["artifacts"]:
            aa_markers.append({"index": idx, "label": tr("Ангельский союз")})

    markers = town_markers + kill_markers
    markers.sort(key=lambda m: m["index"])

    kind_map = {}
    for color in colors:
        towns = (days[0]["players"].get(color) or {}).get("towns") or []
        if towns:
            kind_map[color] = game_name(towns[0].get("type_name"))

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
                "name": tr("свой: без статов"),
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

    charts["eff"] = build("power_eff.svg", tr("Эффективная сила: армия + гарнизоны × статы героя"),
                          tr("сила, AI value"), "eff", with_raw=True)
    charts["raw"] = build("power_raw.svg", tr("Сила без статов героя (только AI value армий и гарнизонов)"),
                          tr("сила, AI value"), "raw")
    charts["towns"] = build("towns.svg", tr("Города по дням"), tr("городов"), "towns")
    return charts


def _legend(color, self_color, colors, kind_map=None):
    if color == self_color:
        return tr("свой")
    kind = (kind_map or {}).get(color)
    return f"{tr(COLOR_RU.get(color, color))} ({kind})" if kind else f"{tr(COLOR_RU.get(color, color))}"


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

    add(tr("# Разбор серии сейвов Heroes III"))
    add("")
    add(tr("## Что на входе"))
    add("")
    add(tr("- Карта: **{}**").format(meta.get('name')))
    add(tr("- Шаблон/описание: {}").format(meta.get('desc')))
    add(tr("- Игра: {} (версия сейва: {})").format(meta.get('game'), meta.get('version')))
    add(tr("- Сейвов разобрано: **{}**, диапазон `{}` – `{}` (формат имени: месяц/неделя/день)").format(
        len(days), labels[0], labels[-1]))
    if ctx["skipped"]:
        add(tr("- Пропущено файлов без читаемой даты: {}").format(len(ctx['skipped'])))
    add(tr("- Разбираемый игрок: **{}** (цвет {}); остальные считаются противниками").format(
        _player_label(self_color, series, first), self_color))
    add(tr("- Модель силы: AI value армии × множители атаки и защиты героя (эталон {}/{}), гарнизоны городов — без множителя").format(
        ctx['ref'], ctx['ref']))
    add("")

    add(tr("## Итог по игрокам"))
    add("")
    rows = []
    for color in colors:
        player = last["players"].get(color)
        if player is None:
            rows.append([_player_label(color, series, first), 0, "-", "-", "-", "-", "-", tr("выбыл")])
            continue
        t = totals(player)
        peak = info["peaks"].get(color, {})
        rows.append([_player_label(color, series, first), t["towns"], t["gold"], t["level"],
                     _stats_str(player["heroes"]), round(t["raw"]), round(t["eff"]),
                     f"{peak.get('eff', 0)} ({peak.get('day', '-')})"])
    add(_table([tr("игрок"), tr("города"), tr("золото"), tr("уровень"), tr("статы"), "raw", "eff", tr("пик eff (день)")], rows))
    add("")

    add(tr("## Переломные точки"))
    add("")
    add(tr("- Первый день, когда «свой» сильнее **каждого** отдельного противника: **{}**; без отставаний после — **{}**").format(
        info['first_beat_each'] or tr('не было'), info['stable_from_best'] or tr('не наступил')))
    add(tr("- Первый день, когда «свой» сильнее **суммы** живых противников: **{}**; без отставаний после — **{}**").format(
        info['first_beat_sum'] or tr('не было'), info['stable_from_sum'] or tr('не наступил')))
    if info["jumps"]:
        add(tr("- Самые большие суточные скачки (eff, раз): ") +
            ", ".join(f"{d} ×{r}" for r, d, _a, _b in info["jumps"][:4]))
    if info["drops"]:
        add(tr("- Обвалы армии (>50 % за день): ") +
            "; ".join(f"{d['day']} {d['before']} → {d['after']}" for d in info["drops"]))
    if info["weaker_than_sum"]:
        add(tr("- Периоды, когда «свой» слабее суммы противников: {}").format(
            ', '.join(info['weaker_than_sum'])))
    if info["weaker_than_best"]:
        add(tr("- Периоды, когда «свой» слабее сильнейшего противника: {}").format(
            ', '.join(info['weaker_than_best'])))
    add("")

    add(tr("## Хронология ключевых событий"))
    add("")
    rows = []
    for event in events:
        kind, is_self = event["kind"], event["color"] == self_color
        if kind in ("town_gained", "town_lost", "player_gone", "hero_lost", "hero_new"):
            pass
        elif kind == "artifact_gained" and is_self and not any(
                "Spell Scroll" in a for a in event["artifacts"]):
            pass
        elif kind == "skill_new" and is_self:
            pass
        else:
            continue
        who = tr("свой") if is_self else _player_label(event["color"], series, first)
        rows.append([event["day"], who, event["text"]])
    add(_table([tr("день"), tr("игрок"), tr("событие")], rows))
    add("")

    add(tr("## Сигналы «похоже на ошибку» (эвристики, не приговоры)"))
    add("")
    dead = flag["dead_skills"]
    if dead:
        add(tr("- Сомнительные навыки: ") + "; ".join(f"{d['day']} {game_name(d['skill'])}={game_name(d['level'])}" for d in dead))
    else:
        add(tr("- Сомнительных навыков не найдено"))
    ns = flag["no_spellbook"]
    add(tr("- Книга магии: первые заклинания — {} ({} дней без магии)").format(
        ns['first_day_with_spellbook'] or tr('так и не появились'), ns['days_without']))
    if flag["gold_hoard"]:
        days_hoard = [x["day"] for x in flag["gold_hoard"]]
        top = max(flag["gold_hoard"], key=lambda x: x["gold"])
        add(tr("- Золото лежало без дела (армия не росла при живых противниках): {} дн., максимум в казне {} ({})").format(
            len(days_hoard), top['gold'], top['day']))
    if flag["expansion_gap"]:
        add(tr("- Паузы без новых городов: ") +
            "; ".join(tr("{} – {} ({} дн.)").format(g['start'], g['end'], g['days']) for g in flag["expansion_gap"]))
    if flag["army_wipes"]:
        add(tr("- Обвалы армии: ") +
            "; ".join(f"{d['day']} ({d['before']} → {d['after']})" for d in flag["army_wipes"]))
    if flag["missing_key_skills"]:
        add(tr("- К концу партии нет: ") + ", ".join(map(game_name, flag["missing_key_skills"])))
    if flag["garrisonless"]:
        g = flag["garrisonless"]
        add(tr("- Города без гарнизонов: {} из {} дней с 6+ городами ({} %) — для JO это норма, но это же и окно для контрудара").format(
            g['days'], g['of'], g['share']))
    for note in flag["notes"]:
        add(f"- {note}")
    add("")

    add(tr("## Файлы"))
    add("")
    for key, file in ctx["charts"].items():
        add(tr("- `{}` — график ({})").format(os.path.basename(file), key))
    add(tr("- `days.csv` — таблица по дням (города, золото, статы, raw и eff по каждому игроку)"))
    add(tr("- `days.json` — полный разбор сейвов (герои, армии, навыки, артефакты)"))
    add("")

    add(tr("## Чек-лист для текстового разбора"))
    add("")
    add(tr("1. Разбить партию на 3 фазы по кривой eff и появлению городов."))
    add(tr("2. Назвать перелом: не «когда стало больше армии», а когда противник потерял возможность отвечать (экономика, артефакт, гибель героя)."))
    add(tr("3. Проверить сигналы выше глазами: сверить с хронологией, не является ли «обвал» перекладыванием армии в гарнизон или обычным разменом."))
    add(tr("4. Для каждого обвинения указать день, числа и чем это подтверждается в сейвах."))
    add(tr("5. Отметить, что сделано правильно (защита от ретрита, блокеры, тайминги артефактов)."))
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
