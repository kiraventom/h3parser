"""Presentation-only translations. None preserves the original mixed labels."""
import argparse
from functools import lru_cache
import json
import os
from pathlib import Path

_DATA = Path(__file__).resolve().parents[1] / "data"
_language = None


def language():
    return _language


def set_language(value):
    global _language
    if value not in (None, "en", "ru"):
        raise ValueError(f"Unknown language: {value}")
    _language = value


def select_language(argv, default=None):
    """Select the language before argparse renders even --help."""
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    add_language(parser)
    args, _ = parser.parse_known_args(argv)
    if args.lang not in (None, "ru", "en"):
        parser.error("H3PARSER_LANG: ru / en")
    set_language(args.lang or default)


def ui(ru, en):
    return en if language() == "en" else ru


def add_language(parser):
    parser.add_argument("--lang", choices=("ru", "en"),
                        default=os.environ.get("H3PARSER_LANG"),
                        help=ui("Язык (H3PARSER_LANG)", "Language (H3PARSER_LANG)"))


@lru_cache(maxsize=2)
def _catalog(lang):
    filename = "translations.json" if lang == "ru" else "ui_en.json"
    with (_DATA / filename).open(encoding="utf-8") as source:
        labels = json.load(source)
    if lang == "en":
        # Saves may contain localized hero and town names. Explicit UI
        # translations take precedence over ambiguous game terminology.
        for english, russian in _catalog("ru").items():
            labels.setdefault(russian, english)
    return labels


def tr(text):
    """Translate a whole label or game name, never part of a save name."""
    if not text or not _language:
        return text
    return _catalog(_language).get(text, text)
