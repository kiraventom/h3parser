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
from .archive import collect, staging_dir, unpack
from .parse import parse_save, COLOR_RU
from .i18n import tr, configure, add_language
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
        print(tr("Беру кэш {} (--reparse, чтобы перечитать сейвы)").format(cache))
        days = _load_days(cache)
        skipped = []
    else:
        if not os.path.exists(args.archive):
            sys.exit(tr("нет такого пути: {}").format(args.archive))
        staging = staging_dir(outdir if args.keep_staging else None)
        saves = unpack(args.archive, staging)
        known, skipped = collect(saves)
        if not known:
            sys.exit(tr("в архиве не нашлось файлов с читаемой датой в имени"))
        print(tr("Сейвов к разбору: {}").format(len(known))
              + (tr(", без даты в имени: {}").format(len(skipped)) if skipped else ""))
        cv = CreatureValues(AI_VALUES_PATH)
        days = []
        for pos, (day, path) in enumerate(known, 1):
            rec = parse_save(path, cv)
            rec["day"] = day
            days.append(rec)
            if sys.stdout.isatty():
                print(tr("\r  разобрано {}/{}").format(pos, len(known)), end="", flush=True)
            elif pos % 10 == 0 or pos == len(known):
                print(tr("  разобрано {}/{}").format(pos, len(known)), flush=True)
        print()
        if cv.unknown:
            print(tr("Незнакомые существа (взял AI value по умолчанию): ")
                  + ", ".join(sorted(cv.unknown)[:12]))
        _save_days(cache, days)
        if not args.keep_staging:
            shutil.rmtree(staging, ignore_errors=True)

    ctx = build_all(outdir, days, self_color=args.self, ref=args.ref, skipped=skipped)

    print()
    print(tr("Дней: {}  ({} – {})").format(
        len(ctx['labels']), ctx['labels'][0], ctx['labels'][-1]))
    print(tr("Свой игрок: {}").format(tr(COLOR_RU.get(args.self, args.self))))
    print(tr("Первый день сильнее суммы противников: {}").format(
        ctx['turning']['first_beat_sum'] or tr('не было')))
    print(tr("Первый день сильнее каждого по отдельности: {}").format(
        ctx['turning']['first_beat_each'] or tr('не было')))
    print(tr("Готово:"))
    for name in ("report.md", "days.csv", "power_eff.svg", "power_raw.svg", "towns.svg", "days.json"):
        print("  " + os.path.join(outdir, name))


def main(argv=None):
    configure(argv)
    parser = argparse.ArgumentParser(prog="h3parser", description=tr("Разбор серии сейвов HoMM3"))
    sub = parser.add_subparsers(dest="cmd", required=True)

    analyze = sub.add_parser("analyze", help=tr("архив сейвов → отчёт и графики"))
    add_language(analyze)
    analyze.add_argument("archive",
                         help=tr("архив (.tar/.tar.gz/.zip) или каталог с .GM1/.GM2"))
    analyze.add_argument("-o", "--out", default="out", help=tr("каталог вывода"))
    analyze.add_argument("--self", type=int, default=0, help=tr("цвет разбираемого игрока (0 = красный)"))
    analyze.add_argument("--ref", type=int, default=15, help=tr("эталонная защита/атака для множителей"))
    analyze.add_argument("--reparse", action="store_true", help=tr("перечитать сейвы, игнорируя days.json"))
    analyze.add_argument("--keep-staging", action="store_true", help=tr("не удалять распакованные сейвы"))
    analyze.set_defaults(func=cmd_analyze)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
