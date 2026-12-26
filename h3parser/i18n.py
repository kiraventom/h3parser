"""Язык плеера и отчётов выбирается до создания окна и загрузки партии.

Подписи интерфейса в исходниках русские. Имена в игровых таблицах
английские и служат ключами для расчётов, поэтому переводим их при выводе.
Текст из самого сейва (в том числе имена героев и городов) не переводим.
"""
import argparse
import json
from pathlib import Path


def _catalog(name):
    with (Path(__file__).resolve().parents[1] / "data" / name).open(encoding="utf-8") as f:
        return json.load(f)


_EN = _catalog("ui_en.json")
_RU = _catalog("game_ru.json")
_language = "ru"


def configure(argv):
    """Выбрать язык до разбора --help и построения основного парсера."""
    global _language
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    add_language(parser)
    _language = parser.parse_known_args(argv)[0].lang


def add_language(parser):
    parser.add_argument("--lang", choices=("ru", "en"), default="ru",
                        help=tr("язык интерфейса (по умолчанию ru)"))


def tr(text):
    return _EN.get(text, text) if _language == "en" else text


def game_name(name):
    if not name or _language == "en":
        return name
    if name.startswith("Spell Scroll: "):
        return _RU["Spell Scroll"] + ": " + game_name(name.split(": ", 1)[1])
    return _RU.get(name, name)


def object_name(obj):
    key = "name_en" if _language == "en" else "name"
    return obj.get(key) or obj.get("name") or obj.get("name_en")
