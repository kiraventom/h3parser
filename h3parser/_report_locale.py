"""Language choices for the analysis CLI and its reports."""
from .i18n import language, tr, ui
from .parse import COLOR_RU

COLOR_EN = dict(enumerate(("red", "blue", "tan", "green", "orange", "purple", "teal", "pink")))


def color_name(color):
    return ui(COLOR_RU, COLOR_EN).get(color, str(color))


def town_name(town):
    english = town.get("type_name") or town.get("type_ru") or "?"
    if language() == "en":
        return english
    russian = tr(english)
    if russian != english:
        return russian
    return town.get("type_ru") or english
