"""CLI: разбор архива сейвов в отчёт.

    python -m h3parser.cli analyze <архив|каталог> -o <каталог вывода> [--self 0]

Кэш: <каталог вывода>/days.json — повторный запуск без --reparse только
пересобирает отчёт и графики (несколько секунд вместо минуты).
"""
import argparse
import json
import os
import shutil
import sys

from . import AI_VALUES_PATH
from ._report_locale import color_name, ui
from .archive import collect, staging_dir, unpack
from .i18n import add_language, language, select_language, set_language, tr
from .parse import parse_save
from .power import CreatureValues
from .report import build_all


def _load_days(path):
    with open(path, encoding="utf-8") as fh:
        days = json.load(fh)
    for rec in days:
        rec["day"] = tuple(rec["day"])
        rec["players"] = {int(k): v for k, v in rec["players"].items()}
    return days


def _save_days(path, days):
    serial = []
    for rec in days:
        rec = dict(rec)
        rec["day"] = list(rec["day"])
        rec["players"] = {str(k): v for k, v in rec["players"].items()}
        serial.append(rec)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(serial, fh, ensure_ascii=False)


def cmd_analyze(args):
    outdir = os.path.abspath(args.out)
    os.makedirs(outdir, exist_ok=True)
    cache = os.path.join(outdir, "days.json")

    if os.path.exists(cache) and not args.reparse:
        print(ui("Беру кэш {cache} (--reparse, чтобы перечитать сейвы)",
                 "Using cache {cache} (--reparse to read saves again)").format(cache=cache))
        days = _load_days(cache)
        skipped = []
    else:
        if not os.path.exists(args.archive):
            sys.exit(ui("нет такого пути: {path}", "path not found: {path}").format(path=args.archive))
        staging = staging_dir(outdir if args.keep_staging else None)
        saves = unpack(args.archive, staging)
        known, skipped = collect(saves)
        if not known:
            sys.exit(ui("в архиве не нашлось файлов с читаемой датой в имени",
                        "no files with a readable date in the filename were found"))
        count_message = ui("Сейвов к разбору: ", "Saves to analyze: ") + str(len(known))
        if skipped:
            count_message += ui(", без даты в имени: ", ", without a date in the filename: ") + str(len(skipped))
        print(count_message)
        cv = CreatureValues(AI_VALUES_PATH)
        days = []
        for pos, (day, path) in enumerate(known, 1):
            rec = parse_save(path, cv)
            rec["day"] = day
            days.append(rec)
            progress = ui("  разобрано ", "  processed ") + f"{pos}/{len(known)}"
            if sys.stdout.isatty():
                print("\r" + progress, end="", flush=True)
            elif pos % 10 == 0 or pos == len(known):
                print(progress, flush=True)
        print()
        if cv.unknown:
            print(ui("Незнакомые существа (взял AI value по умолчанию): ",
                     "Unrecognized creatures (using default AI value): ")
                  + ", ".join(map(tr, sorted(cv.unknown)[:12])))
        _save_days(cache, days)
        if not args.keep_staging:
            shutil.rmtree(staging, ignore_errors=True)

    ctx = build_all(outdir, days, self_color=args.self, ref=args.ref, skipped=skipped)

    print()
    print(ui("Дней: ", "Days: ") + f"{len(ctx['labels'])}  ({ctx['labels'][0]} – {ctx['labels'][-1]})")
    print(ui("Свой игрок: ", "Selected player: ") + color_name(args.self))
    print(ui("Первый день сильнее суммы противников: ", "First day stronger than all opponents combined: ")
          + str(ctx["turning"]["first_beat_sum"]))
    print(ui("Первый день сильнее каждого по отдельности: ", "First day stronger than each opponent individually: ")
          + str(ctx["turning"]["first_beat_each"]))
    print(ui("Готово:", "Written:"))
    for name in ("report.md", "days.csv", "power_eff.svg", "power_raw.svg", "towns.svg", "days.json"):
        print("  " + os.path.join(outdir, name))


def main(argv=None):
    previous_language = language()
    try:
        # Select the language before argparse renders help.
        select_language(argv)
        _main(argv)
    finally:
        set_language(previous_language)


def _main(argv):
    parser = argparse.ArgumentParser(
        prog="h3parser", allow_abbrev=False,
        description=ui("Разбор серии сейвов HoMM3", "Analyze a series of HoMM3 saves"))
    add_language(parser)
    sub = parser.add_subparsers(dest="cmd", required=True)

    analyze = sub.add_parser(
        "analyze", allow_abbrev=False,
        help=ui("архив сейвов → отчёт и графики", "build a report and charts from a save archive"))
    add_language(analyze)
    analyze.add_argument("archive",
                         help=ui("архив (.tar/.tar.gz/.zip) или каталог с .GM1/.GM2",
                                 "archive (.tar/.tar.gz/.zip) or directory with .GM1/.GM2 saves"))
    analyze.add_argument("-o", "--out", default="out", help=ui("каталог вывода", "output directory"))
    analyze.add_argument("--self", type=int, default=0,
                         help=ui("цвет разбираемого игрока (0 = красный)", "color of the selected player (0 = red)"))
    analyze.add_argument("--ref", type=int, default=15,
                         help=ui("эталонная защита/атака для множителей", "reference attack/defense for multipliers"))
    analyze.add_argument("--reparse", action="store_true",
                         help=ui("перечитать сейвы, игнорируя days.json", "read saves again, ignoring days.json"))
    analyze.add_argument("--keep-staging", action="store_true",
                         help=ui("не удалять распакованные сейвы", "keep extracted saves"))
    analyze.set_defaults(func=cmd_analyze)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
