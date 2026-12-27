#!/usr/bin/env python3
"""gm1gui — окно-плеер таймлапса партии HoMM3/HotA по папке с сейвами `.GM1`/`.GM2`.

Вид окна — тот же кадр, что в ролике `tools/gm1anim.py`: шапка с названием
карты, две карты уровней, справа панель с датой, счётчиками по игрокам и
тремя графиками. Кадр по-прежнему рисует `gm1anim` (Pillow), а окно, клавиши,
выбор папки и хит-карта — Qt (`PySide6`).

Что умеет:

  * пустое окно с единственной кнопкой **Import folder** — системный выбор
    папки; либо папка сразу из аргумента командной строки;
  * окно показывает **день за днём**: **h** / **l** — день назад/вперёд,
    **g** — первый день, **G** — последний (`Home` / `End` делают то же
    самое). Проигрывание по времени (пробел) и сборка mp4 временно выключены
    (`gm1gui.PLAYBACK_ENABLED`, `gm1anim.VIDEO_ENABLED`): сейчас смотрим
    именно по дням;
  * день можно проиграть и внутри (`gm1timeline`): герои едут между точками
    траектории по прямой, по очереди хода — красный → синий → коричневый →
    зелёный; значки городов, шахт и жилищ перекрашиваются и побеждённые
    герои исчезают в тот момент, когда кружок героя приезжает в их точку, а
    выбывший игрок теряет шахты и жилища только после потери последнего
    города и гибели героев. Эту ленту пока никто не запускает — она ждёт
    включения проигрывания;
  * **колесо** над картой — зум относительно курсора, **перетаскивание** —
    пан, **двойной клик** — назад к 1:1. Приближается только карта: панель
    с датой и графиками стоит на месте. Карта на зуме рисуется заново
    в масштабе зума (а не растягивается из кадра), причём сразу и с запасом
    вокруг видимой части: перетаскивание — это сдвиг готовой картинки,
    поэтому при пане ничего не перерисовывается и не мигает;
  * снизу тонкая полоса: «день N / M», **кликабельная** полоса дней (клик —
    перемотка на этот день), состояние, клавиши. Подписи клавиш в полосе —
    ссылки (`h`, `l`, `g`, `G`, `b`, `o`, `a`, `m`, `v`), поэтому всем
    интерфейсом можно управлять одной мышью;
  * наведение на героя, город, шахту, жилище, отряд или артефакт
    подсвечивает объект и показывает **попап картинкой**, как в игре:
    у героя — целый экран героя (`hero_window`), у отряда, артефакта,
    шахты, жилища, сокровищницы, утопии и качалки — карточка на общей
    подложке (`sprite_popups`, `popup_canvas`). Текстовая подсказка
    (`QToolTip`) осталась резервом — на случай, когда картинку собрать не
    из чего, и у города (город ещё не переведён). Горячие зоны строит
    `gm1anim.Anim.places` — тот же список, по которому рисуется кадр, поэтому
    попадание и подсветка не могут раз’ехаться с картинкой. Подсветка идёт
    по силуэту спрайта (`gm1anim.sprite_mask`), а не по прямоугольнику с
    полями клетки таблицы;
    при зуме подсветка и попадание считаются по той же трансформации карты;
  * в попапах и подсказках героя, города и шахты видно, что изменилось с
    прошлого дня: добавившиеся существа, артефакты, заклинания, статы и
    навыки — зелёным, исчезнувшие — красным. Если отряда стало меньше,
    красное только число, а исчезнувший отряд зачёркнут вместе с названием;
  * наведение на точку графика показывает её значение: «день N · игрок: число».

Запуск:

    python3 tools/gm1gui.py [ПАПКА] [--fps 6] [--level both|0|1]
                            [--scale N] [--play]

Зависимости: Pillow + PySide6 (`pip install PySide6 pillow`).
"""
import argparse
import math
import os
import sys
import textwrap
import time
import traceback
from functools import lru_cache
from html import escape

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gm1anim                                                    # noqa: E402
from h3parser.i18n import add_language, select_language, tr  # noqa: E402
import gm1timeline                                                # noqa: E402
import hero_modes                                                 # noqa: E402
import hero_window                                                # noqa: E402
import popup_canvas                                               # noqa: E402
import sprite_popups                                              # noqa: E402

from PIL import Image, ImageChops, ImageFilter                # noqa: E402

from PySide6.QtCore import (QPoint, QPointF, QRect, QRectF, QSize, Qt,
                            QThread, QTimer, Signal)
from PySide6.QtGui import (QCursor, QColor, QFont, QFontMetrics, QImage, QKeySequence,
                           QPainter, QPalette, QPen, QPixmap, QShortcut)
from PySide6.QtWidgets import (QApplication, QFileDialog, QHBoxLayout, QLabel,
                               QMainWindow, QMessageBox, QPushButton,
                               QSizePolicy, QStackedWidget, QToolTip,
                               QVBoxLayout, QWidget)

BG = gm1anim.BG
PANEL_BG = gm1anim.PANEL_BG
TEXT = gm1anim.TEXT
DIM = gm1anim.DIM_TEXT

BAR_H = 28
CHART_HIT_R = 7        # px кадра: насколько близко к точке графика считается наведение
HINT_LINK_COLOR = "#8ab4e8"
# Запас вокруг видимой части карты при рендере в масштабе зума (доля
# видимой части в каждую сторону). Пана в это время не видно: карта уже
# нарисована, и сдвиг — это сдвиг готовой картинки, а не перерисовка.
VIEW_MARGIN = 0.25
# Подсветка наведённого объекта рисуется по силуэту спрайта: белая кайма
# шириной GLOW_EDGE_PX экранных px и лёгкая заливка самого силуэта, чтобы
# значок «вспыхнул», но цифры и цвет владельца остались видны.
GLOW_EDGE_PX = 2
GLOW_FILL = 60

# Сколько кадров в секунду перерисовывать и с какой скоростью едут герои.
# `--fps` теперь именно кадры: день состоит из шагов, а не из одного кадра.
ANIM_FPS = 25
DAY_SPEED = gm1timeline.SPEED_DEFAULT      # клеток в секунду
DAY_HOLD = gm1timeline.HOLD_SEC            # пауза на итоговом кадре дня
# Проигрывание по времени (пробел) выключено: пока смотрим только «по дням»
# (h/l, полоса дней, g/G). Механика прокрутки осталась в коде и рабочия
# (её проверяют тесты), но окно её больше не запускает, а пробел ничего не
# делает. Вернуть — PLAYBACK_ENABLED = True.
PLAYBACK_ENABLED = False


def hint_link(href, text):
    """Подпись-ссылка в нижней полосе: по ней можно кликнуть мышью."""
    return '<a href="%s" style="color:%s">%s</a>' % (href, HINT_LINK_COLOR,
                                                     text)


def hints_text(show=gm1anim.LAYERS_DEFAULT):
    """Подсказка внизу + состояние слоёв (o — препятствия, a — артефакты, m — монстры).

    Возвращается html: каждая подпись — ссылка с кодом действия (`toggle`,
    `prev`, `next`, `first`, `last`, `levels`, `obstacles`, `artifacts`,
    `monsters`). Окно превращает клик в то же действие, что и клавиша, — так
    интерфейс управляется одной мышью.
    """
    show = set(show or ())
    parts = (("prev", tr("h — день назад")),
             ("next", tr("l — день вперёд")),
             ("first", tr("g — первый день")),
             ("last", tr("G — последний день")),
             ("levels", tr("b — уровни")),
             ("obstacles", tr("o — препятствия: %s")
              % (tr("вкл") if "obstacles" in show else tr("выкл"))),
             ("artifacts", tr("a — артефакты: %s")
              % (tr("вкл") if "artifacts" in show else tr("выкл"))),
             ("monsters", tr("m — монстры: %s")
              % (tr("вкл") if "monsters" in show else tr("выкл"))),
             ("objects", tr("v — сокровищницы: %s")
              % (tr("вкл") if "objects" in show else tr("выкл"))))
    # без ссылки: это подсказка про мышь, а не переключатель
    parts = parts + (("", tr("ПКМ по герою — рюкзак и книга")),)
    return " · ".join(hint_link(href, text) if href else text
                      for href, text in parts)
LEVEL_TITLES = {"both": "оба уровня", "0": "поверхность",
                "1": "подземелье"}

# Панель кадра (дата, счётчики, четыре графика) рисуется фиксированными
# шрифтами, поэтому у неё есть минимальные разумные размеры: уже — и дата
# с графиками перестают помещаться.
PANEL_MIN_W = 430
FRAME_MIN_H = 420      # на четыре графика в панели
MIN_FACTOR = 0.8       # насколько можно сжать кадр ради размера карты


# ---------------------------------------------------------------------------
# 1. Диск и разбор (правило отбора файлов — то же, что в gm1anim)
# ---------------------------------------------------------------------------
def list_saves(folder):
    """Сейвы папки в порядке дней.

    Берутся только файлы, названные по схеме «месяц-неделя-день» (`111.GM1`,
    `342.gm1`, `1011.GM2`); всё остальное (`AutoSave.GM1`, копии `111 (2)`
    и пр.) молча пропускается — правило одно с `gm1anim.list_saves`, поэтому
    здесь просто делегируем. Расширение `.GM1`/`.GM2` роли не играет.
    """
    return gm1anim.list_saves(folder, None, None)


class Loader(QThread):
    """Разбор всех сейвов папки в фоне: 79 файлов — ~5 с, окно не должно встать."""

    progress = Signal(int, int)
    loaded = Signal(object)
    failed = Signal(str)

    def __init__(self, folder, parent=None):
        super().__init__(parent)
        self.folder = folder
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        paths = list_saves(self.folder)
        days = []
        try:
            for i, path in enumerate(paths):
                if self._cancel:
                    return
                self.progress.emit(i, len(paths))
                days.append(gm1anim.extract_day(path))
        except Exception:                                    # noqa: BLE001
            self.failed.emit(traceback.format_exc())
            return
        days.sort(key=lambda d: d["turn"])
        self.loaded.emit(days)


# ---------------------------------------------------------------------------
# 2. Кадр: Pillow -> QImage
# ---------------------------------------------------------------------------
def pil_to_qimage(img):
    """PIL RGB -> QImage с копированием (QImage не держит буфер Python)."""
    if img.mode != "RGB":
        img = img.convert("RGB")
    data = img.tobytes("raw", "RGB")
    qimg = QImage(data, img.width, img.height, img.width * 3,
                  QImage.Format.Format_RGB888)
    return qimg.copy()


def pil_to_qimage_rgba(img):
    """PIL RGBA -> QImage с копированием (для подсветки со своей альфой)."""
    img = img.convert("RGBA")
    data = img.tobytes("raw", "RGBA")
    qimg = QImage(data, img.width, img.height, img.width * 4,
                  QImage.Format.Format_RGBA8888)
    return qimg.copy()


def owner_name(owner):
    return sprite_popups.owner_name(owner)


def _key3(obj):
    """Ключ объекта карты: координаты (город/шахта живут в одной клетке)."""
    return (obj["x"], obj["y"], obj["z"])


def stacks_text(stacks):
    """[{'name','count'}] -> '64 Nymph, 9 Sea Witch'; пусто — 'пусто'."""
    if not stacks:
        return tr("пусто")
    return ", ".join("%d %s" % (s.get("count") or 0, tr(s.get("name")))
                     for s in stacks)


def wrapped(prefix, items, width=76):
    """Длинный список в одну строку с переносом по словам и отступом."""
    body = ", ".join(str(x) for x in items if x)
    if not body:
        return prefix + "—"
    lines = textwrap.wrap(body, width=width, initial_indent=prefix,
                          subsequent_indent=" " * len(prefix))
    return "\n".join(lines)


# --- подсказки: что изменилось с прошлого дня -------------------------------
# По тикету: добавившееся — зелёным, исчезнувшее — красным; у отряда, которого
# стало меньше, красное только число, а исчезнувший отряд — целиком зачёркнут.
ADD_COLOR = "#79d97f"
GONE_COLOR = "#ff6f6a"
SKILL_ORDER = {name: i for i, name in enumerate(gm1anim.SKILL_LEVELS)}


def seg(text, color=None, strike=False):
    """Кусок строки подсказки: текст, цвет и признак зачёркивания."""
    return (str(text), color, strike)


def line_text(line):
    return "".join(piece[0] for piece in line)


def line_html(line):
    out = []
    for text, color, strike in line:
        piece = escape(popup_canvas.display_text(text))
        if color:
            piece = '<span style="color:%s">%s</span>' % (color, piece)
        if strike:
            piece = "<s>%s</s>" % piece
        out.append(piece)
    return "".join(out)


class Popup:
    """Подсказка объекта: строки из кусков + плоский и html-вид.

    Плоский вид (`text`) — тот же текст, что был до цветов: по нему удобно
    искать, и его проверяют тесты. `html` — то же самое для показа в окне,
    с зелёным/красным и зачёркиванием у того, что изменилось с прошлого дня.
    """

    def __init__(self):
        self.lines = []

    def add(self, *pieces):
        self.lines.append(list(pieces))
        return self

    def extend(self, lines):
        self.lines.extend(lines)
        return self

    def append_last(self, *pieces):
        """Дописать куски в последнюю строку (хвост той же фразы)."""
        if not self.lines:
            self.lines.append([])
        self.lines[-1].extend(pieces)
        return self

    @property
    def text(self):
        return "\n".join(line_text(line) for line in self.lines)

    @property
    def html(self):
        return ('<div style="font-size:200%%">%s</div>'
                % "<br>".join(line_html(line) for line in self.lines))


def wrap_segments(prefix, items, width=76):
    """Список кусков по строкам с отступом — как `textwrap`, но с цветом.

    Перенос — только между элементами списка, поэтому цветной кусок никогда
    не рвётся посередине.
    """
    if not items:
        return [[seg(prefix + "—")]]
    lines = []
    current = [seg(prefix)]
    used = len(prefix)
    for index, item in enumerate(items):
        text = line_text(item)
        joiner = ", " if index else ""
        if used > len(prefix) and used + len(joiner) + len(text) > width:
            lines.append(current)
            current = [seg(" " * len(prefix))]
            used = len(prefix)
            joiner = ""
        if joiner:
            current.append(seg(joiner))
            used += len(joiner)
        current.extend(item)
        used += len(text)
    lines.append(current)
    return lines


def stacked(prefix, items, width=76):
    """Тот же список строк, но на обычных строках (постройки и пр.)."""
    return wrap_segments(prefix, [[seg(tr(x))] for x in items if x], width)


def _by_name(items):
    out = {}
    for item in items or ():
        out[item.get("name")] = item
    return out


def stack_items(now, prev):
    """Стеки отряда с отметкой изменений с прошлого дня.

    `prev is None` — сравнивать не с чем (первый день), цветов нет.
    Добавившийся стек — зелёным; стало меньше — красным только число;
    стек исчез целиком — красным вместе с названием и зачёркнутым.

    Само сравнение живёт в `sprite_popups.stack_diff`: по тем же данным
    строятся портреты в спрайтовых попапах, и две реализации раз’ехались бы.
    """
    items = []
    for row in sprite_popups.stack_diff(now, prev):
        name = tr(row.get("name"))
        count = row.get("count") or 0
        if row.get("died"):
            items.append([seg("%d %s" % (count, name), GONE_COLOR, True)])
        elif prev is None:
            items.append([seg("%d %s" % (count, name))])
        elif row.get("added"):
            items.append([seg("%d %s" % (count, name), ADD_COLOR)])
        else:
            was = row.get("was") or 0
            color = (ADD_COLOR if count > was
                     else GONE_COLOR if count < was else None)
            items.append([seg("%d" % count, color), seg(" %s" % name)])
    return items


def stack_lines(prefix, now, prev):
    """Строки отряда с диффом; пустой отряд — «пусто», как раньше."""
    items = stack_items(now, prev)
    if not items:
        return [[seg(prefix + tr("пусто"))]]
    return wrap_segments(prefix, items)


def artifact_items(now, prev):
    """Надетые артефакты: новые — зелёным, снятые — красным."""
    now = now or []
    prev_names = None if prev is None else {a.get("name") for a in prev}
    now_names = {a.get("name") for a in now}
    items = []
    for art in now:
        text = "%s — %s" % (tr(art.get("slot_name")), tr(art.get("name")))
        color = (ADD_COLOR if prev_names is not None
                 and art.get("name") not in prev_names else None)
        items.append([seg(text, color)])
    for art in prev or ():
        if art.get("name") in now_names:
            continue
        items.append([seg("%s — %s" % (tr(art.get("slot_name")), tr(art.get("name"))),
                          GONE_COLOR)])
    return items


def skill_items(now, prev):
    """Навыки: новый или выросший уровень — зелёным, упавший — красным."""
    prev_by = None if prev is None else _by_name(prev)
    items = []
    seen = set()
    for skill in now or ():
        name = skill.get("name")
        level = skill.get("level")
        seen.add(name)
        color = None
        if prev_by is not None:
            old = prev_by.get(name)
            if old is None:
                color = ADD_COLOR
            elif old.get("level") != level:
                grown = (SKILL_ORDER.get(level, 0)
                         > SKILL_ORDER.get(old.get("level"), 0))
                color = ADD_COLOR if grown else GONE_COLOR
        items.append([seg("%s (%s)" % (tr(name), tr(level)), color)])
    for skill in prev or ():
        if skill.get("name") in seen:
            continue
        items.append([seg("%s (%s)" % (tr(skill.get("name")), tr(skill.get("level"))),
                          GONE_COLOR)])
    return items


def spell_items(now, prev):
    """Книга заклинаний: новые — зелёным, пропавшие — красным."""
    now = now or []
    prev_names = None if prev is None else set(prev)
    now_names = set(now)
    items = [(name, ADD_COLOR if prev_names is not None
              and name not in prev_names else None) for name in now]
    items.extend((name, GONE_COLOR) for name in prev or () if name not in now_names)
    items.sort(key=lambda item: hero_modes.spell_name_sort_key(item[0]))
    return [[seg(tr(name), color)] for name, color in items]


def stat_segments(now, prev):
    """«статы A/D/P/K: …» с цветом на каждом выросшем/упавшем числе."""
    pieces = [seg(tr("статы A/D/P/K: "))]
    for i, value in enumerate(now):
        if i:
            pieces.append(seg("/"))
        color = None
        if prev is not None and i < len(prev):
            color = (ADD_COLOR if value > prev[i]
                     else GONE_COLOR if value < prev[i] else None)
        pieces.append(seg("%d" % value, color))
    return pieces


def hero_popup(hero, prev=None):
    """Подсказка героя: армия, статы, артефакты, навыки, заклинания."""
    name = (hero["name"] or "").strip() or tr("без имени")
    prim = list(hero.get("prim") or [0, 0, 0, 0])
    prev_prim = None if prev is None else list(prev.get("prim") or [0, 0, 0, 0])
    popup = Popup()
    popup.add(seg(tr("герой %s (слот %d)") % (tr(name), hero["hero_id"])))
    popup.add(seg(tr("владелец: %s · уровень %d · армия %d")
                  % (owner_name(hero["owner"]), hero["level"], hero["army"])))
    popup.add(*(stat_segments(prim, prev_prim)
                + [seg(tr(" · мощь %d") % sum(prim))]))
    popup.extend(wrap_segments(tr("армия: "), stack_items(
        hero.get("army_stacks"),
        None if prev is None else prev.get("army_stacks"))))
    popup.add(seg(tr("артефакты: всего %d (надето %d, в рюкзаке %d)")
                  % (hero.get("artifacts_total", 0),
                     len(hero.get("artifacts") or []),
                     len(hero.get("backpack") or []))))
    popup.extend(wrap_segments(tr("надето: "), artifact_items(
        hero.get("artifacts"),
        None if prev is None else prev.get("artifacts"))))
    popup.extend(wrap_segments(tr("навыки: "), skill_items(
        hero.get("skills"), None if prev is None else prev.get("skills"))))
    spells = hero.get("spells") or []
    popup.extend(wrap_segments(tr("заклинания (%d): ") % len(spells), spell_items(
        spells, None if prev is None else prev.get("spells"))))
    return popup


def town_popup(town, prev=None):
    """Подсказка города: фракция, владелец, гарнизон, постройки."""
    line = [seg(tr("город: %s") % sprite_popups.town_title(town))]
    line.append(seg(tr(" · владелец: %s") % owner_name(town["owner"])))
    if town.get("buildings_count"):
        line.append(seg(tr(" · зданий: %d") % town["buildings_count"]))
    popup = Popup().add(*line)
    popup.extend(stack_lines(tr("гарнизон: "), town.get("garrison"),
                             None if prev is None else prev.get("garrison")))
    popup.extend(stacked(tr("постройки: "), town.get("buildings_names") or []))
    return popup


def mine_popup(mine, prev=None):
    """Подсказка шахты: ресурс, владелец, заброшенность, гарнизон."""
    popup = Popup().add(seg("%s · %s" % (sprite_popups.mine_title(mine),
                                          sprite_popups.mine_owner_line(
                                              mine["owner"]))))
    if mine.get("guards") or (prev and prev.get("guards")):
        popup.extend(stack_lines(tr("гарнизон: "), mine.get("guards"),
                                 None if prev is None else prev.get("guards")))
    if mine.get("abandoned"):
        popup.append_last(seg(tr(" · заброшена")))
    return popup


def reward_words(bank):
    """Строка награды банка: ресурсы, существа и артефакты — по-русски.

    В сейве награда лежит числами (`i32[7]` ресурсов, существо с количеством
    и список id артефактов) — здесь она собирается в тот же текст, что в игре:
    «6 серы, 3000 золота, 8 циклопов, артефакты: Меч Армагеддона».
    """
    parts = []
    for item in bank.get("resources") or ():
        word = gm1anim.RESOURCE_WORDS.get(item.get("resource"),
                                          item.get("resource"))
        if parts:
            parts.append(seg(", "))
        parts.append(seg("%d %s" % (item.get("count") or 0, tr(word))))
    creature = bank.get("creature_reward")
    if creature and creature.get("count"):
        if parts:
            parts.append(seg(", "))
        parts.append(seg("%d %s" % (creature["count"], tr(creature.get("name")))))
    return parts


def object_popup(obj, prev=None):
    """Подсказка важного объекта: что это и что внутри.

    У сокровищницы — уровень (по составу охраны), охрана и награда;
    у утопии драконов — артефакты, которые в ней лежат; у университета —
    навыки, которые он предлагает; у древа знаний — чем платить за уровень.
    Уровень разграбленного банка берётся из прошлого дня: в сейве от уровня
    остаётся только размер охраны, а у разграбленного он обнулён.
    """
    bank = dict(obj.get("bank") or {})
    if bank.get("level") is None and prev is not None:
        bank["level"] = (prev.get("bank") or {}).get("level")
    # Заголовок — тот же, что в шапке спрайтового попапа: вид, имя, а у
    # самоназванных (университет, древо знаний) — только имя.
    line = [seg(sprite_popups.object_title(obj))]
    if bank.get("level"):
        line.append(seg(tr(" · уровень %d") % bank["level"]))
    if bank.get("cleared"):
        line.append(seg(tr(" · разграблена")))
    popup = Popup().add(*line)
    if bank.get("guards"):
        popup.extend(stack_lines(tr("охрана: "), bank["guards"], None))
        popup.append_last(seg(tr(" (сила %d)") % bank.get("guards_ai")))
    reward = reward_words(bank)
    if reward:
        popup.add(seg(tr("награда: ")), *reward)
    artifacts = bank.get("artifacts") or []
    if artifacts:
        popup.extend(stacked(tr("артефакты: "), [a.get("name") for a in artifacts]))
    skills = obj.get("skills") or []
    if skills:
        popup.extend(stacked(tr("навыки: "), [s.get("name") for s in skills]))
    primary, choose = sprite_popups.booster_effect(obj)
    if primary:
        bonuses = ["%s %+d" % (tr(name), value)
                   for name, value in zip(sprite_popups.ARTIFACT_STATS, primary) if value]
        popup.add(seg((tr("на выбор: ") if choose else "") + ", ".join(bonuses)))
    if obj.get("tree_cost"):
        popup.add(seg(tr("уровень даётся за: %s") % tr(obj["tree_cost"])))
    return popup


def dwelling_popup(dwelling):
    """Подсказка жилища: существо, уровень, сколько можно нанять, владелец.

    `hire` — сколько существ ждёт найма (`creature_counts` записи жилища из
    `object_properties`): в игре эта цифра растёт каждую неделю, и именно её
    видно в окне жилища. В подсказке она нужна у любого жилища — и у
    захваченного, и у нейтрального: заходить за существами можно и в чужое.
    """
    hire = dwelling.get("available")
    text = "%s · %s" % (sprite_popups.dwelling_title(dwelling),
                        sprite_popups.owner_line(dwelling["owner"]))
    popup = Popup().add(seg(text))
    if hire:
        popup.add(seg(tr("доступно для найма: %d") % hire))
    return popup


def monster_popup(monster):
    """Подсказка отряда: существо, число, уровень и мощь (AI value × число)."""
    text = sprite_popups.monster_title(monster)
    if monster.get("count"):
        text += tr(" · %d существ") % monster["count"]
    if monster.get("level"):
        text += tr(" · уровень %d") % monster["level"]
    if monster.get("power"):
        text += tr(" · мощь %d") % monster["power"]
    return Popup().add(seg(text))


# ---------------------------------------------------------------------------
# 3. Спрайтовый попап: окно-картинка рядом с курсором
# ---------------------------------------------------------------------------
@lru_cache(maxsize=2)
def adventure_cursor(hero=False):
    name = "helmet.png" if hero else "arrow.png"
    pixmap = QPixmap(os.path.join(gm1anim.DATA_DIR, "cursors", name))
    if pixmap.isNull():
        return QCursor(Qt.CursorShape.PointingHandCursor if hero else Qt.CursorShape.ArrowCursor)
    return QCursor(pixmap, pixmap.width() // 2, pixmap.height() // 2) if hero else QCursor(pixmap, 0, 0)


class HeroOverlay(QWidget):
    """Постоянная карточка внутри PlayerView. Координаты слотов — в пикселях фона."""

    CLOSE = QRect(526, 501, 66, 32)

    def __init__(self, parent, hero, image, prev=None):
        super().__init__(parent)
        self.setGeometry(parent.rect())
        self.setMouseTracking(True)
        self.setCursor(adventure_cursor())
        self.setAttribute(Qt.WidgetAttribute.WA_NoMousePropagation)
        self.picture = pil_to_qimage(image)
        self.close_icon = QPixmap(os.path.join(gm1anim.HERO_UI_DIR, "Iokay32.png"))
        self.regions = []
        self.cards = {}
        self.active = None
        self.pointer = QPoint()
        esc = QShortcut(QKeySequence("Esc"), self)
        esc.activated.connect(parent.close_hero)

        for i, (stack, _, _) in enumerate(hero_window.army_slots(hero, prev)):
            x = hero_window.ARMY_LEFT + hero_window.ARMY_STEP * i
            rect = QRect(x, hero_window.ARMY_TOP, hero_window.ARMY_STEP,
                         hero_window.ARMY_COUNT_Y - hero_window.ARMY_TOP + 1)
            data = dict(stack, level=gm1anim.creature_level(stack["creature"]),
                        power=round(gm1anim.army_ai([stack])))
            self.regions.append((rect, "monster", data))
        for art, pos in zip(hero.get("backpack") or (), hero_window.BACKPACK_SLOTS):
            self.add_slot(pos, "artifact", art)
        for art in (hero.get("artifacts") or []) + (hero.get("machines") or []):
            slot = art.get("slot")
            if slot in hero_window.SLOT_POS and slot != 17:
                self.add_slot(hero_window.SLOT_POS[slot], "artifact", art)
        if hero_modes.enumerate_spells(hero) or any(
                art.get("slot") == 17 for art in hero.get("machines") or ()):
            self.add_slot(hero_window.SLOT_POS[17], "book", hero)
        self.regions.append((QRect(*hero_window.BACKPACK_BUTTON), "backpack", hero))
        for skill, (x, y) in zip(hero.get("skills") or (), hero_window.SKILL_SLOTS):
            level = skill.get("level")
            text = "%s · %s" % (tr(skill.get("name")) or "",
                                tr(hero_window.SKILL_LEVEL_WORDS.get(level, level)))
            self.regions.append((QRect(x, y, 132, hero_window.CELL), "skill", text))

    def add_slot(self, pos, kind, data):
        self.regions.append((QRect(*pos, hero_window.CELL, hero_window.CELL), kind, data))

    def fitted(self, image, max_scale=2):
        size = (image.size() * max_scale).boundedTo(self.size())
        rect = QRect(QPoint(), image.size().scaled(size, Qt.AspectRatioMode.KeepAspectRatio))
        rect.moveCenter(self.rect().center())
        return rect

    def local_point(self, point):
        box = self.fitted(self.picture)
        return QPoint((point.x() - box.x()) * self.picture.width() // max(1, box.width()),
                      (point.y() - box.y()) * self.picture.height() // max(1, box.height()))

    def region_at(self, point):
        return next((i for i, (rect, _, _) in enumerate(self.regions)
                     if rect.contains(point)), None)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        box = self.fitted(self.picture)
        painter.drawImage(box, self.picture)
        painter.save()
        painter.translate(box.topLeft())
        painter.scale(box.width() / self.picture.width(), box.height() / self.picture.height())
        if self.close_icon.isNull():
            painter.setPen(Qt.GlobalColor.white)
            painter.drawText(self.CLOSE, Qt.AlignmentFlag.AlignCenter, tr("ОК"))
        else:
            painter.drawPixmap(self.CLOSE, self.close_icon, QRect(0, 0, 66, 32))
        painter.restore()
        card = self.cards.get(self.active)
        if card is not None:
            painter.drawImage(self.card_rect(card), card)

    def card_rect(self, card):
        kind = self.regions[self.active][1]
        rect = self.fitted(card, 2 if kind in ("book", "backpack") else 1)
        # У края переносим карточку на другую сторону курсора.
        # Если ни одна сторона не подходит, оставляем её по центру.
        for pos, length, limit, move in (
                (self.pointer.x(), rect.width(), self.width(), rect.moveLeft),
                (self.pointer.y(), rect.height(), self.height(), rect.moveTop)):
            if pos + 18 + length <= limit:
                move(pos + 18)
            elif pos - 18 >= length:
                move(pos - 18 - length)
        return rect

    def mouseMoveEvent(self, event):
        self.pointer = event.position().toPoint()
        point = self.local_point(self.pointer)
        self.active = self.region_at(point)
        hint = tr("Закрыть окно героя") if self.CLOSE.contains(point) else ""
        if self.active is not None:
            _, kind, data = self.regions[self.active]
            if kind == "skill":
                hint = data
            elif self.active not in self.cards:
                if kind == "book":
                    image = hero_modes.spellbook_image(data)
                elif kind == "backpack":
                    image = hero_modes.backpack_image(data)
                else:
                    image = sprite_popups.popup_image(kind, data)
                if image is not None:
                    self.cards[self.active] = pil_to_qimage(image)
        self.setToolTip(popup_canvas.display_text(hint))
        self.update()

    def leaveEvent(self, event):
        self.active = None
        self.update()

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        point = self.local_point(event.position().toPoint())
        if self.CLOSE.contains(point) or not self.picture.rect().contains(point):
            self.parentWidget().close_hero()

    def wheelEvent(self, event):
        event.accept()


class SpritePopup(QWidget):
    """Попап картинкой рядом с курсором: окно героя или объект карты.

    Это отдельное окно без рамки и без захвата фокуса: мышь в него не
    попадает (ToolTip-окно событий мыши не получает), поэтому достаточно
    показать его при наведении на объект и спрятать при уходе.
    """

    OFFSET = 18                      # насколько отступить от курсора

    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.ToolTip)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        # без рамки: ToolTip-окно на части платформ получает рамку в 2 px,
        # и тогда окно, прижатое к краю экрана, вылезает за него
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        self._shown_key = None
        self.label = QLabel(self)
        self.label.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.label)

    def show_image(self, image, at, scale=1):
        """Показать картинку у точки `at` (глобальные координаты)."""
        screen = QApplication.screenAt(at) or QApplication.primaryScreen()
        area = screen.availableGeometry()
        # У героя фон и координаты слотов фиксированы, поэтому увеличиваем
        # весь экран. Карточки объектов уже нарисованы крупными шрифтами.
        target = (image.size() * scale).boundedTo(area.size())
        key = image.cacheKey(), target
        if key != self._shown_key:
            self._shown_key = key
            if target != image.size():
                image = image.scaled(target, Qt.AspectRatioMode.KeepAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation)
            self.label.setPixmap(QPixmap.fromImage(image))
            self.setFixedSize(image.size())
        # окно не должно вылезать за экран: прижимаем к его краю
        x = max(area.left(),
                min(at.x() + self.OFFSET, area.right() - self.width() + 1))
        y = max(area.top(),
                min(at.y() + self.OFFSET, area.bottom() - self.height() + 1))
        self.move(x, y)
        self.show()


# ---------------------------------------------------------------------------
# 4. Кадр и хит-карта
# ---------------------------------------------------------------------------
class PlayerView(QWidget):
    """Холст: рисует кадр gm1anim, слушает клавиши, считает горячие зоны."""

    indexChanged = Signal()
    playStateChanged = Signal()
    layersChanged = Signal()

    def __init__(self, fps=ANIM_FPS, level="both", scale=None,
                 speed=DAY_SPEED, hold=DAY_HOLD, show=None, parent=None):
        super().__init__(parent)
        self._hero_overlay = None
        self._sprite_popup = None          # окно героя картинкой (создаётся лениво)
        self._sprite_key = None            # для чего собрана текущая картинка
        self._sprite_img = None
        # Режим попапа героя (0 — окно героя, 1 — рюкзак, 2 — книга
        # заклинаний). Выбирается правой кнопкой по герою и живёт на всю
        # программу: наведение на другого героя и смена дня его не сбрасывают.
        self.hero_mode = hero_modes.MODE_HERO
        self.town_screen = 0
        self.fps = max(1, int(fps))
        self.level_opt = level
        self.forced_scale = scale
        self.speed = float(speed)
        self.hold = float(hold)
        self.show = set(show if show is not None
                        else gm1anim.LAYERS_DEFAULT)

        self.days = []
        self.anim = None
        # позиция ленты: дробная — внутри дня (2.5 = половина пути в день 2)
        self.pos = 0.0
        self.playing = False
        self._last_tick = 0.0

        self._qimg = None
        self._qimg_pos = None
        self._hot = []
        self._hot_pos = None
        self._hot_zoom = None
        self._hover = None
        self._hover_text = None
        self._glow = {}                  # кеш подсветки: (спрайт, толщина)
        self._sprq = {}                  # кеш QImage спрайтов для подсветки
        # указатель над холстом (локальные координаты): по нему рисуется
        # плашка с координатой клетки; None — мышь вне холста
        self._pointer = None
        # куда лёг кадр в холсте и с каким коэффициентом (окно может быть
        # меньше кадра — тогда кадр показывается уменьшенным)
        self._frame_rect = QRect(0, 0, 0, 0)
        self._factor = 1.0
        self._factor_y = 1.0
        # зум и пан карты: панель с датой и графиками при этом не двигается
        self.zoom = 1.0
        self.max_zoom = 8.0
        self.pan = QPointF(0.0, 0.0)
        self._dragging = False
        self._drag_from = QPoint()
        self._drag_pan = QPointF(0.0, 0.0)
        self._chart_hover = None

        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumSize(320, 200)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        # приближенная карта: картинки видимой части в масштабе зума
        self._view = []                  # [(уровень, ix, cx, cy, cols, rows, QImage)]
        self._view_ready = None          # ключ вида, для которого они собраны
        self._refit_timer = QTimer(self)
        self._refit_timer.setSingleShot(True)
        self._refit_timer.setInterval(120)          # не пересобирать Anim на каждый пиксель drag
        self._refit_timer.timeout.connect(self._refit)

    # --- данные ------------------------------------------------------------
    def set_days(self, days):
        self.close_hero()
        self.days = days
        self.pos = 0.0
        self.anim = None
        self._hover = None
        self._chart_hover = None
        self.zoom = 1.0                  # новая партия — карта снова 1:1
        self.pan = QPointF(0.0, 0.0)
        self._refit(force=True)
        self.indexChanged.emit()

    @property
    def idx(self):
        """День, с которого идёт проигрывание (целая часть позиции)."""
        if not self.days:
            return 0
        last = len(self.days) - 1
        return max(0, min(last, int(math.floor(self.pos + 1e-9))))

    @property
    def display_day(self):
        """День, данные которого видны на кадре (панель показывает именно его)."""
        if not self.days:
            return 0
        last = len(self.days) - 1
        return max(0, min(last, int(math.ceil(self.pos - 1e-9))))

    def scene(self):
        """Сцена текущей позиции — то, что попадает в кадр."""
        if self.anim is None:
            return None
        return self.anim.scene_at(self.pos)

    def frame_size(self):
        if self.anim is None:
            return QSize(0, 0)
        return QSize(self.anim.width, self.anim.height)

    # --- геометрия ---------------------------------------------------------
    def _panel_w(self, scale):
        w = self.days[0]["map_size"]
        return max(PANEL_MIN_W, min(560, int(w * scale * 0.55)))

    def _levels_shown(self):
        if self.days[0]["levels"] == 1:
            return 1
        return 2 if self.level_opt == "both" else 1

    def _frame_size(self, scale):
        """Размер кадра для масштаба — та же арифметика, что в Anim."""
        w = self.days[0]["map_size"]
        fw = w * scale * self._levels_shown() + self._panel_w(scale)
        fh = w * scale + 76
        fw += fw % 2
        fh += fh % 2
        return fw, fh

    def _view_factor(self, scale):
        """Во сколько раз кадр уменьшается при показе (1.0 — как есть).

        Та же арифметика, что в `_draw_frame`: кадр сжимается только тогда,
        когда в окно не влезает целиком. От этого зависит, рисовать ли
        спрайты или значки (`gm1anim.Anim.small`): при масштабе кадра 10 в
        окне на клетку приходится 8.6 px, и спрайты в четыре клетки
        превращают карту в кашу.
        """
        fw, fh = self._frame_size(scale)
        return min(1.0, self.width() / float(fw),
                   self.height() / float(fh))

    def _best_scale(self, box_w, box_h):
        """Крупнейший масштаб, который заполняет окно.

        Берём самый большой кадр, который либо влезает целиком, либо
        сжимается не сильнее MIN_FACTOR: в полноэкранном окне лучше крупная
        карта с лёгким сжатием, чем мелкая пиксель-в-пиксель с полями.
        Мелче читаемого минимума (высота под четыре графика) не спускаемся:
        тогда кадр просто показывается уменьшенным (см. paintEvent).
        """
        if self.forced_scale:
            return max(1, int(self.forced_scale))
        if not self.days:
            return 1
        box_w = max(160, box_w)
        box_h = max(140, box_h)
        readable = 1
        while readable < 12 and self._frame_size(readable)[1] < FRAME_MIN_H:
            readable += 1
        for s in range(12, 0, -1):
            if s < readable:
                break
            fw, fh = self._frame_size(s)
            factor = min(1.0, box_w / float(fw), box_h / float(fh))
            if factor >= MIN_FACTOR:
                return s
        return readable

    def _refit(self, force=False, box=None):
        """Пересобрать Anim под рамку (по умолчанию — размер самого холста)."""
        if not self.days:
            return
        box_w, box_h = box if box else (self.width(), self.height())
        scale = self._best_scale(box_w, box_h)
        if self.anim is not None and not force and self.anim.scale == scale:
            return
        self.anim = gm1anim.Anim(self.days, scale=scale, level=self.level_opt,
                                 fps=self.fps, panel_w=self._panel_w(scale),
                                 speed=self.speed, hold=self.hold,
                                 show=self.show,
                                 view_factor=self._view_factor(scale))
        self._qimg = None
        self._qimg_pos = None
        self._hot = []
        self._hot_pos = None
        self._hover = None
        self._chart_hover = None
        self._view = []                  # куски карты в масштабе зума
        self._view_ready = None
        self._hide_sprite_popup()        # кадр пересобран — герой уже не тот
        self._clamp_pan()
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._hero_overlay is not None:
            self._hero_overlay.setGeometry(self.rect())
        self._refit_timer.start()

    # --- кадр --------------------------------------------------------------
    def _frame(self):
        """Кадр текущей позиции: на целой — день целиком, на дробной — анимация."""
        if self.anim is None:
            return None
        if self._qimg is None or self._qimg_pos != self.pos:
            self._qimg = pil_to_qimage(self.anim.frame_at(self.pos))
            self._qimg_pos = self.pos
        return self._qimg

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(*BG))
        img = self._frame()
        if img is None:
            return
        self._draw_frame(painter, img)
        if self._hover is not None:
            self._draw_hover(painter)
        if self._chart_hover is not None:
            self._draw_chart_point(painter)
        if self._pointer is not None:
            cell = self._cell_at(self._pointer)
            if cell is not None:
                self._draw_coords(painter, cell)

    def _draw_frame(self, painter, img):
        """Кадр в холсте: карта — с зумом и паном, панель — как есть."""
        avail_w, avail_h = self.width(), self.height()
        factor = min(1.0, avail_w / float(img.width()),
                     avail_h / float(img.height()))
        target_w = max(1, int(round(img.width() * factor)))
        target_h = max(1, int(round(img.height() * factor)))
        x = (avail_w - target_w) // 2
        y = (avail_h - target_h) // 2
        self._frame_rect = QRect(x, y, target_w, target_h)
        # Настоящий коэффициент — из уже округлённого размера кадра: иначе
        # подсветка уезжает от объекта на 1–2 px (было видно на мелких значках).
        self._factor = target_w / float(img.width())
        self._factor_y = target_h / float(img.height())
        # окно могло измениться при приближенной карте — пан подрезаем
        # по новым границам, иначе карта уедет в пустоту
        self._clamp_pan()
        if factor < 1.0:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.drawImage(self._frame_rect, img)
        if self.zoom == 1.0 and not self.pan.x() and not self.pan.y():
            return
        # Карта приближается отдельно: панель с датой и графиками стоит на
        # месте, а карта ходит под курсором и обрезается по своим границам.
        rect = self._map_rect()
        painter.save()
        painter.setClipRect(rect)
        # Зум — это увеличение уже отрисованного кадра, поэтому тянем пиксели
        # без сглаживания: SmoothPixmapTransform на увеличении размывал
        # спрайты существ и артефактов в «мыло». На уменьшении (factor*zoom < 1)
        # сглаживание, наоборот, нужно.
        sx, sy = self._map_scale()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform,
                              min(sx, sy) <= 1.0)
        painter.drawImage(QRectF(rect.x() - self.pan.x(),
                                 rect.y() - self.pan.y(),
                                 rect.width() * self.zoom,
                                 rect.height() * self.zoom),
                          img,
                          QRectF(0, self.anim.header_h,
                                 self.anim.map_w, self.anim.map_h))
        # поверх кадра — карта, нарисованная в масштабе зума: растянутых
        # пикселей не видно, каждая клетка и каждый спрайт нарисованы заново
        # с тем же числом пикселей на клетку, с каким показываются
        self._draw_zoom_view(painter, rect)
        painter.restore()

    # --- приближенная карта -------------------------------------------------
    def _view_key(self):
        """Ключ текущего вида: всё, от чего зависит нарисованная карта.

        Пана здесь намеренно нет: содержимое карты от него не зависит,
        сдвиг делается по готовой картинке. Иначе перетаскивание каждый
        раз сбрасывало бы её — это и было то самое «мигание».
        """
        if self.anim is None:
            return None
        return (round(float(self.pos), 6), round(float(self.zoom), 4),
                self.width(), self.height(), self.level_opt,
                tuple(sorted(self.show)), self.anim.scale, id(self.anim))

    def _view_frame_rect(self):
        """Видимый кусок карты в пикселях кадра (что сейчас в окне)."""
        rect = self._map_rect()
        sx, sy = self._map_scale()
        if sx <= 0 or sy <= 0:
            return QRectF()
        return QRectF(self.pan.x() / sx, self.pan.y() / sy,
                      rect.width() / sx, rect.height() / sy)

    def _view_boxes(self):
        """Что просить у `Anim.map_view`: [(уровень, клетки, ширина, высота)].

        Куски берутся с запасом (`VIEW_MARGIN` видимой части в каждую
        сторону): пан — это сдвиг уже нарисованной карты, а не повод
        перерисовывать её. Пока видимый кусок остаётся внутри нарисованного,
        карта на экране не меняется ни на пиксель — и мигать нечем.
        """
        rect = self._map_rect()
        if self.anim is None or self.zoom <= 1.0 or rect.width() <= 0:
            return []
        sx, sy = self._map_scale()         # экранных пикселей на пиксель кадра
        s = float(self.anim.scale)
        w = self.anim.w
        view = self._view_frame_rect()
        # запас в целых клетках — по видимой части
        mx = int(math.ceil(view.width() / s * VIEW_MARGIN)) + 1
        my = int(math.ceil(view.height() / s * VIEW_MARGIN)) + 1
        cy = int(math.floor(view.y() / s)) - my
        rows = int(math.ceil((view.y() + view.height()) / s)) + my - cy
        # клетки в координатах карты: уровни идут колонками,
        # [i*w, (i+1)*w) — колонка уровня i
        c0 = int(math.floor(view.x() / s)) - mx
        c1 = int(math.ceil((view.x() + view.width()) / s)) + mx
        boxes = []
        for i, lvl in enumerate(self.anim.shown):
            lo, hi = max(c0, i * w), min(c1, (i + 1) * w)
            if hi <= lo:
                continue
            boxes.append((lvl, lo - i * w, cy, hi - lo, rows))
        return boxes

    def _view_span(self):
        """Прямоугольник нарисованной карты в пикселях кадра (без учёта пана)."""
        if not self._view:
            return QRectF()
        s = float(self.anim.scale)
        xs, ys, xe, ye = [], [], [], []
        for _lvl, ix, cx, cy, cols, rows, _img in self._view:
            xs.append((ix + cx) * s)
            xe.append((ix + cx + cols) * s)
            ys.append(cy * s)
            ye.append((cy + rows) * s)
        return QRectF(min(xs), min(ys), max(xe) - min(xs), max(ye) - min(ys))

    def _view_covers(self):
        """Нарисованного куска хватает, чтобы показать текущий вид?"""
        if not self._view or self._view_ready != self._view_key():
            return False
        need = self._view_frame_rect()
        span = self._view_span()
        return (span.left() <= need.left() and span.top() <= need.top()
                and span.right() >= need.right()
                and span.bottom() >= need.bottom())

    def _render_view(self):
        """Нарисовать карту в масштабе зума (сразу, без отложенного таймера).

        Рисуется всегда в том масштабе, с каким карта сейчас показывается:
        растянутого кадра в качестве «пока не готово» больше нет — именно
        из-за него при любом пане все спрайты перерисовывались в низком
        разрешении. Пана в ключе нет: сдвиг карты использует уже нарисованное
        (см. `_view_boxes`), перерисовка — только когда видимый кусок вышел
        за нарисованный запас или поменялся зум/день/слои.
        """
        if self.anim is None or self.zoom <= 1.0:
            self._view = []
            self._view_ready = None
            return
        scale_z = self.anim.display_scale(self.zoom)
        scene = self.anim.scene_at(self.pos)
        day_no = self.anim.day_number(self.pos)
        out = []
        for lvl, cx, cy, cols, rows in self._view_boxes():
            img = self.anim.map_view(scene, lvl, scale_z, cx, cy, cols, rows,
                                     day_no)
            i = self.anim.shown.index(lvl)
            out.append((lvl, i * self.anim.w, cx, cy, cols, rows,
                        pil_to_qimage(img)))
        self._view = out
        self._view_ready = self._view_key()

    def _draw_zoom_view(self, painter, rect):
        """Карта в масштабе зума — вместо растянутого кадра."""
        if self.zoom <= 1.0:
            return
        if not self._view_covers():
            self._render_view()
        if not self._view:
            return
        sx, sy = self._map_scale()
        s = float(self.anim.scale)
        painter.save()
        # только по самой карте: за её краем (например, справа от последней
        # колонки уровня) виден не чёрный запас рендера, а панель
        painter.setClipRect(rect.intersected(QRectF(
            rect.x() - self.pan.x(),
            rect.y() - self.pan.y(),
            self.anim.map_w * sx, self.anim.map_h * sy)))
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform,
                              self._factor < 1.0)
        for _lvl, ix, cx, cy, cols, rows, img in self._view:
            dest = QRectF(rect.x() - self.pan.x() + (ix + cx) * s * sx,
                          rect.y() - self.pan.y() + cy * s * sy,
                          cols * s * sx, rows * s * sy)
            painter.drawImage(dest, img)
        painter.restore()

    def _map_rect(self):
        """Где на холсте лежит карта при зуме 1:1 (панель сюда не входит)."""
        if self.anim is None:
            return QRectF()
        return QRectF(self._frame_rect.x(),
                      self._frame_rect.y() + self.anim.header_h * self._factor_y,
                      self.anim.map_w * self._factor,
                      self.anim.map_h * self._factor_y)

    def _map_scale(self):
        """Пикселей холста на пиксель кадра по карте (с учётом зума)."""
        return self._factor * self.zoom, self._factor_y * self.zoom

    def _clamp_pan(self):
        """Пан не даёт утащить карту: она всегда закрывает свой прямоугольник."""
        rect = self._map_rect()
        self.pan = QPointF(
            min(max(0.0, self.pan.x()), max(0.0, rect.width() * (self.zoom - 1.0))),
            min(max(0.0, self.pan.y()), max(0.0, rect.height() * (self.zoom - 1.0))))

    def zoom_at(self, point, factor):
        """Приблизить карту в `factor` раз, оставив `point` на месте."""
        if self.anim is None:
            return False
        rect = self._map_rect()
        if rect.width() <= 0 or rect.height() <= 0:
            return False
        before = self.zoom
        after = min(self.max_zoom, max(1.0, before * float(factor)))
        if abs(after - before) < 1e-6:
            return False
        # доля точки под курсором внутри карты — её и держим на месте
        fx = (point.x() - rect.x() + self.pan.x()) / (rect.width() * before)
        fy = (point.y() - rect.y() + self.pan.y()) / (rect.height() * before)
        self.zoom = after
        self.pan = QPointF(fx * rect.width() * after - (point.x() - rect.x()),
                           fy * rect.height() * after - (point.y() - rect.y()))
        self._clamp_pan()
        self._hover = None
        self._hover_text = None
        self._chart_hover = None
        self._hide_sprite_popup()        # объект под курсором сместился
        return True

    def reset_view(self):
        """Вернуть карту к масштабу 1:1 (двойной клик по карте)."""
        if self.zoom == 1.0 and not self.pan.x() and not self.pan.y():
            return False
        self.zoom = 1.0
        self.pan = QPointF(0.0, 0.0)
        self.update()
        return True

    def _draw_hover(self, painter):
        """Подсветка объекта — по силуэту спрайта, в координатах кадра.

        Белая кайма идёт по контуру самого спрайта (`gm1anim.sprite_mask`), а
        не по прямоугольнику с запасом: раньше рамка обводила bbox с полями
        клетки таблицы и вставала вокруг пустого места рядом с городом или
        жилищем.
        """
        rect = self._map_rect()
        sx, sy = self._map_scale()
        if sx <= 0 or sy <= 0:
            return
        item = self._hover
        spr = item.get("spr")
        painter.save()
        painter.setClipRect(rect)
        painter.translate(rect.x() - self.pan.x(), rect.y() - self.pan.y())
        painter.scale(sx, sy)
        painter.translate(0, -self.anim.header_h)
        if spr is not None:
            # пиксель спрайта — это пиксель кадра, а на экране он тянется в
            # `sx`. Кайму толщиной 2 экранных px при сильном зуме пришлось бы
            # делать в десятки пикселей спрайта — там остаётся одна заливка.
            step = item.get("step") or 1.0
            # экранных пикселей на пиксель спрайта: пиксель спрайта — это
            # `step` пикселей кадра, а пиксель кадра тянется в `sx`
            per_px = max(min(sx, sy) * step, 0.01)
            thickness = max(1, int(round(GLOW_EDGE_PX / per_px)))
            glow = self._glow_image(spr, thickness)
            x, y = item["pos"]
            area = QRectF(x, y, spr.width * step, spr.height * step)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform,
                                  per_px < 1.0)
            # сначала сам спрайт — поверх всего, что уже нарисовано в кадре:
            # под курсором объект виден целиком, даже если его перекрывает
            # сосед, нарисованный позже (тот, что ниже по Y, см. Anim.places)
            painter.drawImage(area, self._sprite_qimage(spr))
            painter.drawImage(area, glow)
        else:
            painter.setPen(QPen(QColor(255, 255, 255), 2))
            painter.drawRoundedRect(QRectF(item["rect"]), 3, 3)
        painter.restore()

    def _sprite_qimage(self, spr):
        """QImage самого спрайта для подсветки — кеш, как у каймы.

        Кешируется по `id(spr)`: пока кеш жив, спрайт не соберётся заново
        (спрайты приходят из кешей `gm1anim` и живут долго).
        """
        key = id(spr)
        entry = self._sprq.get(key)
        if entry is not None and entry[0] is spr:
            return entry[1]
        image = pil_to_qimage_rgba(spr)
        self._sprq[key] = (spr, image)
        if len(self._sprq) > 256:
            self._sprq.clear()
        return image

    def _glow_image(self, spr, thickness):
        """Картинка подсветки: белая кайма шириной `thickness` + лёгкая заливка.

        Считается один раз на (спрайт, толщину): кайма — это расширение
        силуэта минус сам силуэт (`MaxFilter` по альфе), заливка — сам силуэт
        с малой альфой. Кеш держит и картинку: пока она жива, `id(spr)` не
        переиспользуется (спрайты приходят из кешей `gm1anim` и живут долго).
        """
        key = (id(spr), thickness)
        entry = self._glow.get(key)
        if entry is not None and entry[0] is spr:
            return entry[1]
        alpha = spr.getchannel("A").point(
            lambda v: 255 if v >= gm1anim.MASK_ALPHA else 0)
        grow = alpha.filter(ImageFilter.MaxFilter(2 * thickness + 1))
        ring = ImageChops.subtract(grow, alpha)
        fill = alpha.point(lambda v: GLOW_FILL if v else 0)
        image = Image.new("RGBA", spr.size, (255, 255, 255, 0))
        image.putalpha(ImageChops.lighter(ring, fill))
        qimage = pil_to_qimage_rgba(image)
        self._glow[key] = (spr, qimage)
        if len(self._glow) > 256:
            self._glow.clear()
        return qimage

    def _draw_chart_point(self, painter):
        """Кружок вокруг точки графика, значение которой видно в подсказке."""
        point = self._chart_hover["point"]
        painter.save()
        painter.translate(self._frame_rect.x(), self._frame_rect.y())
        painter.scale(self._factor, self._factor_y)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(QColor(255, 255, 255), 2)
        pen.setCosmetic(True)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(point, 5, 5)
        painter.restore()

    # --- горячие зоны ------------------------------------------------------
    def _hotspots(self):
        """Объекты текущей сцены в координатах кадра: силуэт, подсказка, тип.

        Геометрию (что нарисовано и где) отдаёт `gm1anim.Anim.places` — тот
        же список, по которому рисуется кадр. Раньше окно повторяло формулы
        кадра своими, и они раз’езжались: попадание и подсветка вставали по
        форме запасного значка, а не по самому спрайту. Здесь остаются только
        силуэты и подсказки.

        Подсказки сравнивают объект с прошлым днём: герой — с уходящим днём
        (`floor`), города и шахты — с приходящим (`ceil`), потому что в сцене
        они уже из нового дня. Сравнивать есть с чем только со второго дня, а
        у только что нанятого героя прошлого дня нет вовсе — тогда без цветов.
        """
        if self.anim is None:
            return []
        if (self._hot_pos == self.pos and self._hot_zoom == self.zoom
                and self._hot is not None):
            return self._hot
        day = self.anim.scene_at(self.pos)
        base = int(math.floor(self.pos + 1e-9))
        today = int(math.ceil(self.pos - 1e-9))
        prev_day_heroes = self.days[base - 1] if base >= 1 else None
        prev_day_objects = self.days[today - 1] if today >= 1 else None
        prev_heroes = ({h["hero_id"]: h for h in prev_day_heroes["heroes"]}
                       if prev_day_heroes is not None else {})
        prev_towns = ({_key3(t): t for t in prev_day_objects["towns"]}
                      if prev_day_objects is not None else {})
        prev_mines = ({_key3(t): t for t in prev_day_objects["mines"]}
                      if prev_day_objects is not None else {})
        prev_objects = ({_key3(o): o for o in prev_day_objects["objects"]}
                        if prev_day_objects is not None else {})

        # Горячие зоны считаются в том масштабе, в каком карта нарисована:
        # при зуме `_render_view` рисует её заново с `scale * zoom` пикселей
        # на клетку, и значки там уже спрайты, а не маркеры. Раньше окно
        # считало их по масштабу кадра, и на приближенной карте подсветка
        # вставала по форме мелкого значка, а не по спрайту под курсором.
        s_disp = self.anim.display_scale(self.zoom)
        k = self.anim.scale / float(s_disp)      # пиксель значка -> пиксель кадра
        w = self.anim.w
        hh = self.anim.header_h
        day_no = self.anim.day_number(self.pos)
        hot = []
        for li, lvl in enumerate(self.anim.shown):
            ox = li * w * s_disp
            for place in self.anim.places(day, lvl, day_no, s_disp, ox, hh):
                data = place.get("data") or {}
                kind = place["kind"]
                prev = None
                if kind == "mine":
                    popup = mine_popup(data, prev_mines.get(_key3(data)))
                elif kind == "object":
                    popup = object_popup(data, prev_objects.get(_key3(data)))
                elif kind == "dwelling":
                    popup = dwelling_popup(data)
                elif kind == "town":
                    popup = town_popup(data, prev_towns.get(_key3(data)))
                elif kind == "hero":
                    prev = prev_heroes.get(data.get("hero_id"))
                    popup = hero_popup(data, prev)
                elif kind == "artifact":
                    popup = Popup().add(seg(sprite_popups.artifact_title(data)))
                    for line in sprite_popups.artifact_effect_lines(data):
                        popup.add(seg(line))
                else:
                    popup = monster_popup(data)
                spr = place.get("spr")
                # Позиция значка в координатах кадра: по x масштаб общий, а по
                # y из масштабирования вычитается шапка — она в кадре не
                # масштабируется вместе с картой.
                item = {"kind": kind, "data": data, "popup": popup,
                        "text": popup.text, "html": popup.html,
                        "spr": spr, "step": k,
                        "pos": (place["pos"][0] * k,
                                hh + (place["pos"][1] - hh) * k)}
                item["rect"] = self._place_rect(item)
                if spr is not None:
                    # силуэт — по нему и попадание, и подсветка
                    item["mask"] = gm1anim.sprite_mask(spr)
                if kind == "hero":
                    # по этой записи рисуется окно героя картинкой
                    item["hero"] = data
                item["prev"] = prev
                hot.append(item)
        self._hot = hot
        self._hot_pos = self.pos
        self._hot_zoom = self.zoom
        return hot

    @staticmethod
    def _place_rect(item):
        """Прямоугольник видимой части значка в координатах кадра."""
        spr = item.get("spr")
        x, y = item["pos"]
        if spr is None:
            return QRect(int(x), int(y), 0, 0)
        k = item.get("step") or 1.0
        dx, dy, bw, bh = gm1anim.sprite_box(spr)
        return QRect(int(round(x + dx * k)), int(round(y + dy * k)),
                     max(1, int(round(bw * k))), max(1, int(round(bh * k))))

    @staticmethod
    def _in_shape(item, point):
        """Попала ли точка кадра в значок — по силуэту, с допуском 2 px.

        Допуск нужен, чтобы тыкать мышью в 6–12-пиксельный значок было
        можно; проверяются пять точек (центр и четыре соседние). Прямоугольник
        bbox для этого не годится: у города, жилища и сокровищницы вокруг
        спрайта остаются прозрачные поля, и зона цепляла воздух рядом.
        """
        mask = item.get("mask")
        if mask is None:
            return item["rect"].adjusted(-2, -2, 2, 2).contains(point)
        x, y = item["pos"]
        step = item.get("step") or 1.0
        for dx, dy in ((0, 0), (-2, 0), (2, 0), (0, -2), (0, 2)):
            if gm1anim.mask_hit(mask, (point.x() + dx - x) / step,
                                (point.y() + dy - y) / step):
                return True
        return False

    def _map_point(self, pt):
        """Точка холста -> координата кадра на карте (с зумом и паном)."""
        rect = self._map_rect()
        sx, sy = self._map_scale()
        if sx <= 0 or sy <= 0:
            return QPointF(0, 0)
        return QPointF((pt.x() - rect.x() + self.pan.x()) / sx,
                       (pt.y() - rect.y() + self.pan.y()) / sy
                       + self.anim.header_h)

    def _cell_at(self, pt):
        """Клетка карты под точкой холста: `(колонка уровня, x, y)` или None.

        `x`, `y` — как в сейве и `docs/SAVE_FORMAT.md`: с нуля, 0..w-1.
        Колонка — номер столбца уровня в кадре (0 — поверхность на
        двухуровневой карте), шапка и панель клеток не дают.
        """
        if self.anim is None or not self._frame_rect.contains(pt):
            return None
        if not self._map_rect().contains(QPointF(pt)):
            return None                     # шапка и панель — не карта
        point = self._map_point(pt)
        s = float(self.anim.scale)
        w = self.anim.w
        # уровни идут колонками влево-вправо, ширина колонки — w клеток
        col = int(point.x() // (w * s))
        col = max(0, min(col, len(self.anim.shown) - 1))
        x = int((point.x() - col * w * s) // s)
        y = int((point.y() - self.anim.header_h) // s)
        if not (0 <= x < w and 0 <= y < w):
            return None
        return col, x, y

    def _draw_coords(self, painter, cell):
        """Координата клетки под курсором — плашкой в левом нижнем углу карты."""
        _col, x, y = cell
        text = "X: %d  Y: %d" % (x, y)
        font = QFont(self.font())
        font.setPixelSize(13)
        metrics = QFontMetrics(font)
        pad_x, pad_y = 8, 4
        box = QRectF(0, 0, metrics.horizontalAdvance(text) + 2 * pad_x,
                     metrics.height() + 2 * pad_y)
        rect = self._map_rect()
        # внутри карты, с отступом от её края
        box.moveTo(rect.x() + 6, rect.bottom() - box.height() - 6)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setFont(font)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(20, 20, 26, 190))
        painter.drawRoundedRect(box, 4, 4)
        painter.setPen(QColor(235, 235, 240))
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
        painter.restore()

    def _panel_point(self, pt):
        """Точка холста -> координата кадра на панели (она не зумится)."""
        return QPointF((pt.x() - self._frame_rect.x()) / (self._factor or 1.0),
                       (pt.y() - self._frame_rect.y()) / (self._factor_y or 1.0))

    def _hit(self, pt):
        """Точка холста -> объект карты (учитывая зум, пан и сжатие кадра)."""
        if self.anim is None:
            return None
        if not self._frame_rect.contains(pt):
            return None
        if not self._map_rect().contains(QPointF(pt)):
            return None                     # шапка и панель — не объекты карты
        point = self._map_point(pt).toPoint()
        for item in reversed(self._hotspots()):         # герои поверх городов
            # попадание — по силуэту спрайта с допуском 2 px
            # (`_in_shape`): прямоугольник bbox вокруг города или жилища
            # цеплял прозрачные поля рядом с картинкой
            if self._in_shape(item, point):
                return item
        return None

    def _chart_hit(self, pt):
        """Точка графика под курсором (график, игрок, день, значение, пиксель)."""
        if self.anim is None:
            return None
        if not self._frame_rect.contains(pt):
            return None
        if self._qimg_pos != self.pos:
            self._frame()                   # self.anim.charts — от этого кадра
        if not self.anim.charts:
            return None
        point = self._panel_point(pt)
        best = None
        best_dist = None
        for chart in self.anim.charts:
            x, y, w, h = chart["rect"]
            if not QRectF(x, y, w, h).adjusted(-2, -2, 2, 2).contains(point):
                continue
            for player, day_no, value, px, py in chart["points"]:
                dist = math.hypot(px - point.x(), py - point.y())
                if dist <= CHART_HIT_R and (best_dist is None or dist < best_dist):
                    best_dist = dist
                    best = {"chart": chart, "player": player, "day": day_no,
                            "value": value, "point": QPointF(px, py)}
        return best

    def _chart_text(self, hit):
        """Подсказка точки графика: что за график, день, игрок и значение."""
        value = hit["value"]
        if abs(value - round(value)) < 1e-6:
            shown = "%d" % int(round(value))
        else:
            shown = "%.1f" % value
        return tr("%s\nдень %d · %s: %s") % (hit["chart"]["label"], hit["day"],
                                         owner_name(hit["player"]), shown)

    def _show_tooltip(self, event, text):
        """Показать/сменить подсказку (только когда текст реально изменился)."""
        if text == self._hover_text:
            return
        self._hover_text = text
        if text:
            QToolTip.showText(event.globalPosition().toPoint(), text, self)
        else:
            QToolTip.hideText()

    def _hide_tooltip(self):
        if self._hover_text is not None:
            self._hover_text = None
            QToolTip.hideText()

    # --- спрайтовый попап --------------------------------------------------
    def sprite_image(self, item):
        """Картинка попапа для горячей зоны (кеш на текущий объект).

        Собирается Pillow-ом, а не рисуется виджетами: так попап выглядит
        как экран из игры и его можно проверить без экрана. Герой — по
        режиму `hero_mode`: окно героя (`hero_window`), весь рюкзак или
        книга заклинаний (`hero_modes`); остальные виды — `sprite_popups`
        на общей подложке (`popup_canvas`). None — если картинку собрать не
        из чего (нет ассетов): тогда показывается прежняя текстовая подсказка.
        """
        kind = item.get("kind")
        mode = {"hero": self.hero_mode, "town": self.town_screen}.get(kind)
        key = (id(item), mode)
        if self._sprite_key == key:
            return self._sprite_img
        if item.get("kind") == "hero":
            img = hero_modes.popup_image(item.get("hero") or {}, mode)
            if img is None:
                img = hero_window.hero_window(item.get("hero") or {},
                                              prev=item.get("prev"))
        else:
            img = sprite_popups.popup_image(kind, item.get("data") or {},
                                            item.get("prev"),
                                            town_screen=self.town_screen)
        self._sprite_img = pil_to_qimage(img) if img is not None else None
        self._sprite_key = key
        return self._sprite_img

    def _hide_sprite_popup(self):
        if self._sprite_popup is not None and self._sprite_popup.isVisible():
            self._sprite_popup.hide()

    def _show_sprite(self, item, at):
        image = self.sprite_image(item)
        if image is None:               # нет фона/данных — остаётся текст
            return False
        if self._sprite_popup is None:
            self._sprite_popup = SpritePopup(self)
        self._sprite_popup.show_image(image, at, scale=2 if item["kind"] == "hero" else 1)
        return True

    def mouseMoveEvent(self, event):
        pt = event.position().toPoint()
        if pt != self._pointer:
            # плашка с координатой клетки едет за курсором: перерисовка нужна
            # на каждом шаге мыши, даже когда под курсором пустой террейн
            self._pointer = pt
            self.update()
        if self._dragging:
            delta = pt - self._drag_from
            self.pan = QPointF(self._drag_pan.x() - delta.x(),
                               self._drag_pan.y() - delta.y())
            self._clamp_pan()
            self._hide_tooltip()
            self.update()
            return
        chart = self._chart_hit(pt)
        if chart is not None:
            if self._hover is not None:
                self._hover = None
                self.update()
            self.setCursor(adventure_cursor())
            self._chart_hover = chart
            self.update()
            self._show_tooltip(event, self._chart_text(chart))
            event.accept()
            return
        self._chart_hover = None
        item = self._hit(pt)
        self.setCursor(adventure_cursor(item is not None and item["kind"] == "hero"))
        if item is not self._hover:
            self._hover = item
            self.update()
        if item is not None and self._show_sprite(
                item, event.globalPosition().toPoint()):
            # вместо текстовой подсказки — попап картинкой, как в игре
            self._hide_tooltip()
            event.accept()
            return
        self._hide_sprite_popup()
        self._show_tooltip(event, item["html"] if item else None)
        event.accept()

    def mousePressEvent(self, event):
        """ЛКМ по герою открывает окно, ПКМ листает попап героя или города."""
        if event.button() == Qt.MouseButton.RightButton:
            pt = event.position().toPoint()
            item = self._hit(pt)
            if item is not None and item.get("kind") in ("hero", "town"):
                if item["kind"] == "hero":
                    self.hero_mode = (self.hero_mode + 1) % hero_modes.MODE_COUNT
                else:
                    self.town_screen = ((self.town_screen + 1)
                                        % len(sprite_popups.TOWN_SCREENS))
                self._sprite_key = None
                self._sprite_img = None
                self.update()
                if self._show_sprite(item,
                                     event.globalPosition().toPoint()):
                    self._hide_tooltip()
                else:
                    self._hide_sprite_popup()
                event.accept()
                return
        if event.button() == Qt.MouseButton.LeftButton:
            item = self._hit(event.position().toPoint())
            if item is not None and item["kind"] == "hero":
                hero = item.get("hero") or {}
                image = hero_window.hero_window(hero, prev=item.get("prev"))
                if image is not None:
                    self.pause()
                    self.close_hero()
                    self._hide_tooltip()
                    self._hide_sprite_popup()
                    self._hero_overlay = HeroOverlay(self, hero, image, item.get("prev"))
                    self._hero_overlay.show()
                    event.accept()
                    return
        if event.button() == Qt.MouseButton.LeftButton and self.zoom > 1.0:
            pt = event.position().toPoint()
            if self._map_rect().contains(QPointF(pt)):
                self._dragging = True
                self._drag_from = pt
                self._drag_pan = QPointF(self.pan)
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                self._hide_tooltip()
                event.accept()
                return
        super().mousePressEvent(event)

    def close_hero(self):
        if self._hero_overlay is not None:
            self._hero_overlay.hide()
            self._hero_overlay.deleteLater()
            self._hero_overlay = None

    def mouseReleaseEvent(self, event):
        if self._dragging and event.button() == Qt.MouseButton.LeftButton:
            self._dragging = False
            self.unsetCursor()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        """Двойной клик по карте — сброс зума и пана."""
        if event.button() == Qt.MouseButton.LeftButton and self.reset_view():
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def wheelEvent(self, event):
        """Колесо над картой — зум относительно курсора; панель не зумится."""
        if self.anim is None:
            return
        pt = event.position().toPoint()
        steps = event.angleDelta().y() / 120.0
        if not steps or not self._map_rect().contains(QPointF(pt)):
            return
        event.accept()
        if self.zoom_at(pt, 1.25 ** steps):
            self.update()

    def leaveEvent(self, event):
        self._hover = None
        self._chart_hover = None
        self._pointer = None
        self._hide_tooltip()
        self._hide_sprite_popup()
        self.update()
        super().leaveEvent(event)

    # --- проигрывание ------------------------------------------------------
    def set_index(self, idx):
        """Встать на день `idx` целиком (то же, что раньше: шаг по дням)."""
        if self.anim is None:
            return
        idx = max(0, min(len(self.days) - 1, int(idx)))
        if float(idx) != self.pos:
            self.close_hero()
            self.pos = float(idx)
            self._hover = None
            self._hide_sprite_popup()    # герой уехал из-под курсора
            self.update()
        self.indexChanged.emit()

    def seek(self, pos):
        """Встать на дробную позицию ленты (нужно тестам и будущей перемотке)."""
        if self.anim is None:
            return
        last = len(self.days) - 1
        pos = max(0.0, min(float(last), float(pos)))
        if pos != self.pos:
            self.close_hero()
            self.pos = pos
            self._hover = None
            self._hide_sprite_popup()    # герой уехал из-под курсора
            self.update()
        self.indexChanged.emit()

    def day_length(self, day_no):
        """Сколько секунд длится проигрывание дня `day_no`."""
        if self.anim is None:
            return 0.0
        return self.anim.day_seconds(day_no)

    def play(self):
        """Начать проигрывание по времени (сейчас выключено — см. `PLAYBACK_ENABLED`)."""
        if not PLAYBACK_ENABLED or self.anim is None or self.playing:
            return
        self.playing = True
        self._last_tick = time.monotonic()
        self._timer.start(max(1, int(round(1000.0 / self.fps))))
        self.playStateChanged.emit()

    def pause(self):
        if not self.playing:
            return
        self.playing = False
        self._timer.stop()
        self.playStateChanged.emit()

    def toggle(self):
        """Пауза/продолжить (пробел). Пока выключено совсем."""
        if not PLAYBACK_ENABLED:
            return
        if self.playing:
            self.pause()
            return
        if self.pos >= len(self.days) - 1:          # доиграли — начинаем сначала
            self.set_index(0)
        self.play()

    def step(self, delta):
        """Шаг по дням: вперёд — к концу следующего дня, назад — к предыдущему."""
        self.pause()
        if delta >= 1:
            self.set_index(math.floor(self.pos + 1e-9) + 1)
        else:
            # ceil, а не floor: на целом шаге (pos = 2.0, обычная пауза)
            # floor(pos - 1e-9) даёт 1, и «день назад» уводил на два дня
            self.set_index(math.ceil(self.pos - 1e-9) - 1)

    def advance(self, seconds):
        """Прокрутить ленту на `seconds` секунд реального времени.

        Каждый день длится столько, сколько едут его герои (постоянная
        скорость + пауза в конце), поэтому переход через границу дня влечёт
        пересчёт скорости на длину нового дня.
        """
        if self.anim is None:
            return
        last = len(self.days) - 1
        pos = self.pos
        left = max(0.0, float(seconds))
        while left > 0 and pos < last:
            day_no = int(math.floor(pos + 1e-9))
            dur = self.day_length(day_no + 1)
            if dur <= 0:                            # день без шагов — сразу дальше
                pos = float(day_no + 1)
                continue
            need = (1.0 - (pos - day_no)) * dur      # сколько осталось до конца дня
            if left < need:
                pos += left / dur
                left = 0.0
            else:
                left -= need
                pos = float(day_no + 1)
        self.pos = min(pos, float(last))
        if self.pos >= last:
            self.pause()
        self.update()
        self.indexChanged.emit()

    def goto_first(self):
        """Первый день партии."""
        self.pause()
        self.set_index(0)

    def goto_last(self):
        """Последний день партии (как `G` в vim)."""
        self.pause()
        self.set_index(len(self.days) - 1)

    def toggle_layer(self, name):
        """Включить/выключить слой карты: obstacles, artifacts или monsters."""
        if name in self.show:
            self.show.discard(name)
        else:
            self.show.add(name)
        if self.anim is not None:
            self.anim.show = set(self.show)
        # кадр и горячие зоны пересобираются: состав маркеров изменился
        self._qimg = None
        self._qimg_pos = None
        self._hot = []
        self._hot_pos = None
        self._hover = None
        self.update()
        self.layersChanged.emit()
        return True

    def cycle_level(self):
        """Режим карты по кругу: оба → поверхность → подземелье → оба.

        Для одноуровневой карты переключать нечего — возвращаем False.
        """
        if not self.days or self.days[0]["levels"] == 1:
            return False
        order = ("both", "0", "1")
        current = self.level_opt if self.level_opt in order else "both"
        self.level_opt = order[(order.index(current) + 1) % len(order)]
        self._refit(force=True)                 # кадр становится уже/шире
        self.update()
        self.indexChanged.emit()                # полоса перерисует режим
        return True

    def _tick(self):
        if self.anim is None:
            return
        now = time.monotonic()
        dt = now - self._last_tick
        self._last_tick = now
        # окно могло подвиснуть (загрузка, перетаскивание) — не прыгаем через полдня
        self.advance(min(dt, 0.25))


# ---------------------------------------------------------------------------
# 4. Пустое окно и нижняя полоса
# ---------------------------------------------------------------------------
class EmptyView(QWidget):
    importRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background: #18181c;")
        self.setMinimumSize(0, 0)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.addStretch(1)
        layout.setSpacing(10)

        title = QLabel(tr("Таймлапс партии HoMM3"))
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("color: #ebebf0; font-size: 22px;")

        subtitle = QLabel(tr("нужна папка с сейвами .GM1/.GM2 — по файлу на день"))
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setWordWrap(True)
        subtitle.setStyleSheet("color: #9696a4; font-size: 13px;")

        self.button = QPushButton(tr("Import folder"))
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button.setFixedSize(220, 42)
        self.button.setStyleSheet(
            "QPushButton { background: #2f4f7a; color: #f0f0f5;"
            " border: 1px solid #4b74a8; border-radius: 6px;"
            " font-size: 14px; }"
            "QPushButton:hover { background: #3a5f92; }"
            "QPushButton:disabled { background: #2a2a33; color: #7c7c88;"
            " border-color: #3a3a45; }")
        self.button.clicked.connect(self.importRequested.emit)

        self.status = QLabel("")
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status.setWordWrap(True)
        self.status.setStyleSheet("color: #9696a4; font-size: 12px;")
        self.status.hide()

        hint = QLabel(tr("…или запусти с путём к папке: "
                      "python3 tools/gm1gui.py /путь/к/сейвам"))
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #6f6f7c; font-size: 11px;")

        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(6)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.button)
        row.addStretch(1)
        layout.addLayout(row)
        layout.addWidget(self.status)
        layout.addSpacing(4)
        layout.addWidget(hint)
        layout.addStretch(1)

    def set_busy(self, text):
        """Текст вместо подсказки: пока разбираются сейвы, кнопка погашена."""
        if text:
            self.status.setText(text)
            self.status.show()
            self.button.setEnabled(False)
        else:
            self.status.hide()
            self.button.setEnabled(True)


class DaySlider(QWidget):
    """Полоса дней с перемоткой по клику и шагом по колесу."""

    dayRequested = Signal(int)          # номер дня, 1-based

    def __init__(self, parent=None):
        super().__init__(parent)
        self._maximum = 1
        self._value = 1
        self._wheel_delta = 0
        self.setFixedHeight(10)
        self.setMinimumWidth(120)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(tr("клик — перейти на день, колесо — листать дни"))

    def setMaximum(self, value):
        self._maximum = max(1, int(value))
        self._value = min(self._value, self._maximum)
        self.update()

    def maximum(self):
        return self._maximum

    def setValue(self, value):
        self._value = max(1, min(self._maximum, int(value)))
        self.update()

    def value(self):
        return self._value

    def day_at(self, x):
        """Номер дня под точкой `x` полосы (1..maximum)."""
        if self._maximum <= 1:
            return 1
        width = max(1, self.width() - 1)
        frac = min(1.0, max(0.0, float(x) / width))
        return int(round(1 + frac * (self._maximum - 1)))

    def _fraction(self):
        if self._maximum <= 1:
            return 0.0
        return (self._value - 1) / float(self._maximum - 1)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        height = self.height() - 2
        painter.setBrush(QColor(0x33, 0x33, 0x3c))
        painter.drawRoundedRect(QRectF(0, 1, self.width(), height), 2, 2)
        filled = self.width() * self._fraction()
        if filled > 0:
            painter.setBrush(QColor(0x5b, 0x8d, 0xd0))
            painter.drawRoundedRect(QRectF(0, 1, max(1.0, filled), height), 2, 2)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._maximum > 1:
            self.dayRequested.emit(self.day_at(event.position().x()))
            event.accept()
            return
        super().mousePressEvent(event)

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if not delta or self._maximum <= 1:
            super().wheelEvent(event)
            return
        self._wheel_delta += delta
        steps = int(self._wheel_delta / 120)
        self._wheel_delta -= steps * 120
        if steps:
            day = max(1, min(self._maximum, self._value + steps))
            self.dayRequested.emit(day)
        event.accept()


class BottomBar(QWidget):
    action = Signal(str)               # код действия из клика по подписи

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(BAR_H)
        self.setStyleSheet("background: #202026;")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 10, 0)
        layout.setSpacing(12)

        self.day = QLabel("")
        self.day.setStyleSheet("color: #ebebf0; font-size: 12px;")

        self.progress = DaySlider()

        self.levels = QLabel("")
        self.levels.setStyleSheet("color: #9a9aa8; font-size: 12px;")

        self.state = QLabel("")
        self.state.setStyleSheet("color: #9a9aa8; font-size: 12px;")

        self.hints = QLabel(hints_text())
        # подписи — ссылки: клик по подписи делает то же, что клавиша
        self.hints.setTextFormat(Qt.TextFormat.RichText)
        self.hints.setOpenExternalLinks(False)
        self.hints.linkActivated.connect(self.action.emit)
        # подписи идут одной строкой: перенос внутри 28-пиксельной полосы
        # обрезался. Ширину подсказка не навязывает (Ignored), поэтому окно
        # не растягивается, а на узком окне хвост просто уходит за край
        self.hints.setWordWrap(False)
        self.hints.setSizePolicy(QSizePolicy.Policy.Preferred,
                                 QSizePolicy.Policy.Preferred)
        # минимальную ширину задаём сами: иначе однострочная подсказка
        # требует всю свою длину и растягивает минимальную ширину окна
        self.hints.setMinimumWidth(120)
        self.hints.setStyleSheet("color: #6f6f7c; font-size: 10px;")

        layout.addWidget(self.day)
        layout.addWidget(self.progress, 1)
        layout.addWidget(self.levels)
        layout.addWidget(self.state)
        layout.addWidget(self.hints)

    def set_layers(self, show):
        """Показать в подсказке, какие слои маркеров включены."""
        self.hints.setText(hints_text(show))

    def set_state(self, idx, total, turn, playing, levels=None):
        self.day.setText(tr("день %d / %d · ход %d") % (idx, total, turn))
        self.progress.setMaximum(max(1, total))
        self.progress.setValue(idx)
        self.state.setText(tr("играет") if playing
                           else (tr("по дням") if not PLAYBACK_ENABLED else tr("пауза")))
        self.levels.setText(tr(LEVEL_TITLES.get(levels, "")) if levels else "")
        self.levels.setVisible(bool(levels))


# ---------------------------------------------------------------------------
# 5. Главное окно
# ---------------------------------------------------------------------------
class MainWindow(QMainWindow):
    def __init__(self, folder=None, fps=ANIM_FPS, level="both",
                 scale=None, play=False, speed=DAY_SPEED, hold=DAY_HOLD,
                 show=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Таймлапс HoMM3"))
        self.setStyleSheet("QMainWindow { background: #18181c; }")

        self.player = PlayerView(fps=fps, level=level, scale=scale,
                                 speed=speed, hold=hold, show=show)
        self.empty = EmptyView()
        self.bar = BottomBar()
        self.stack = QStackedWidget()
        self.stack.addWidget(self.empty)
        self.stack.addWidget(self.player)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.stack, 1)
        layout.addWidget(self.bar, 0)
        self.setCentralWidget(central)
        self.setCursor(adventure_cursor())
        self.bar.hide()

        self.loader = None
        self.autoplay = bool(play)
        self.empty.importRequested.connect(self.pick_folder)
        self.player.indexChanged.connect(self._sync_bar)
        self.player.playStateChanged.connect(self._sync_bar)
        self.player.layersChanged.connect(self._sync_layers)
        self.bar.set_layers(self.player.show)
        # мышь: перемотка по полосе дней и ссылки внизу
        self.bar.progress.dayRequested.connect(self._seek_day)
        self.bar.action.connect(self._bar_action)

        # пробел больше не включает проигрывание (см. PLAYBACK_ENABLED):
        # `toggle` там же ничего не делает
        self._shortcut("Space", self.player.toggle)
        self._shortcut("H", lambda: self.player.step(-1))
        self._shortcut("L", lambda: self.player.step(1))
        self._shortcut("B", self.player.cycle_level)
        self._shortcut("O", lambda: self.player.toggle_layer("obstacles"))
        self._shortcut("A", lambda: self.player.toggle_layer("artifacts"))
        self._shortcut("M", lambda: self.player.toggle_layer("monsters"))
        self._shortcut("V", lambda: self.player.toggle_layer("objects"))
        # именно "Shift+G", а не "G": Qt хранит обе буквы без Shift и
        # последовательности становятся одинаковыми (шорткат не сработает вовсе)
        self._shortcut("g", self.player.goto_first)
        self._shortcut("Shift+G", self.player.goto_last)
        self._shortcut("Home", self.player.goto_first)
        self._shortcut("End", self.player.goto_last)
        self._shortcut("Ctrl+O", self.pick_folder)

        self.resize(900, 560)
        if folder:
            QTimer.singleShot(0, lambda: self.load_folder(folder))

    def _sync_layers(self):
        self.bar.set_layers(self.player.show)

    def _bar_action(self, code):
        """Клик по подписи в нижней полосе — то же действие, что клавиша."""
        player = self.player
        if code == "toggle":
            player.toggle()
        elif code == "prev":
            player.step(-1)
        elif code == "next":
            player.step(1)
        elif code == "first":
            player.goto_first()
        elif code == "last":
            player.goto_last()
        elif code == "levels":
            player.cycle_level()
        elif code == "obstacles":
            player.toggle_layer("obstacles")
        elif code == "artifacts":
            player.toggle_layer("artifacts")
        elif code == "monsters":
            player.toggle_layer("monsters")
        elif code == "objects":
            player.toggle_layer("objects")

    def _seek_day(self, day):
        """Встать на день `day` (1-based) и на паузу."""
        if self.player.anim is None:
            return
        self.player.pause()
        self.player.set_index(day - 1)

    def _shortcut(self, key, slot):
        sc = QShortcut(QKeySequence(key), self)
        sc.setContext(Qt.ShortcutContext.ApplicationShortcut)
        sc.activated.connect(slot)
        return sc

    # --- загрузка ----------------------------------------------------------
    def pick_folder(self):
        start = os.path.expanduser("~")
        if self.player.days:
            start = os.path.dirname(self.player.days[0]["file"])
        folder = QFileDialog.getExistingDirectory(
            self, tr("Папка с сейвами .GM1/.GM2"), start,
            QFileDialog.Option.ShowDirsOnly)
        if folder:
            self.load_folder(folder)

    def load_folder(self, folder):
        folder = os.path.abspath(os.path.expanduser(folder))
        if not os.path.isdir(folder):
            self._error(tr("Папки нет:\n%s") % folder)
            return False
        paths = list_saves(folder)
        if len(paths) < 2:
            self._error(tr("В папке %s меньше двух сейвов .GM1/.GM2 — таймлапс "
                        "строить не из чего.\n\nБерутся только файлы по схеме "
                        "«месяц-неделя-день»: 111.GM1 (месяц 1, неделя 1, "
                        "день 1), 342.GM1, а для 10–12-го месяца — "
                        "1011.GM1; остальные имена пропускаются.") % folder)
            return False

        if self.loader is not None and self.loader.isRunning():
            self.loader.cancel()
            self.loader.wait(5000)

        self.empty.set_busy(tr("Читаю сейвы 0 / %d") % len(paths))
        self.stack.setCurrentWidget(self.empty)
        self.bar.hide()

        self.loader = Loader(folder, self)
        self.loader.progress.connect(self._on_progress)
        self.loader.loaded.connect(self._on_loaded)
        self.loader.failed.connect(self._on_failed)
        self.loader.start()
        return True

    def _on_progress(self, done, total):
        self.empty.set_busy(tr("Читаю сейвы %d / %d") % (done, total))

    def _on_failed(self, text):
        self.empty.set_busy(None)
        self._error(tr("Не удалось разобрать сейвы:\n\n%s") % text.strip()[-800:])

    def _on_loaded(self, days):
        self.empty.set_busy(None)
        if len(days) < 2:
            self._error(tr("Прочитано меньше двух дней — таймлапса не будет."))
            return
        shapes = {(d["map_size"], d["levels"]) for d in days}
        if len(shapes) > 1:
            self._error(tr("В папке сейвы с разных карт (%s) — положи сейвы "
                        "одной партии.") % ", ".join(
                            tr("%d×%d/уровней %d") % (w, w, lv)
                            for w, lv in sorted(shapes)))
            return

        self.player.set_days(days)
        self.stack.setCurrentWidget(self.player)
        self.bar.show()
        # пока холст не показан, его размер ничего не значит: считаем масштаб
        # от всего экрана, а дальше окно максимизируется и кадр подстраивается
        screen = self.screen()
        if screen is not None:
            avail = screen.availableGeometry()
            self.player._refit(force=True, box=(avail.width(),
                                               avail.height() - BAR_H))
        self._fit_once()
        self.player.setFocus()
        # стартуем на паузе, на первом дне: таймлапс сам не поедет
        if self.autoplay:
            self.player.play()
        title = days[0]["map_name"] or "HoMM3"
        self.setWindowTitle(tr("Таймлапс HoMM3 — %s · %d дней") %
                            (title, len(days)))
        self._sync_bar()

    def _fit_once(self):
        """Открывать на весь экран: кадр сам подбирает масштаб под холст.

        Размер окна больше не гоним под размер кадра — наоборот, масштаб карты
        считается от окна (см. PlayerView._best_scale), поэтому максимизация
        и есть «адаптивность»: чем больше окно, тем крупнее карта.
        """
        if self.player.frame_size().isEmpty():
            return
        if not self.isMaximized():
            self.showMaximized()

    def _sync_bar(self):
        if self.player.anim is None or not self.player.days:
            return
        # номер дня — тот, чьи данные видны на кадре (во время анимации это
        # день, в который идёт переход), ход — из той же сцены
        day_no = self.player.display_day
        scene = self.player.anim.scene_at(self.player.pos)
        levels = self.player.level_opt if scene["levels"] > 1 else None
        self.bar.set_state(day_no + 1, len(self.player.days), scene["turn"],
                           self.player.playing, levels=levels)

    def _error(self, text):
        QMessageBox.critical(self, tr("Таймлапс HoMM3"), text)

    def closeEvent(self, event):
        if self.loader is not None and self.loader.isRunning():
            self.loader.cancel()
            self.loader.wait(5000)
        super().closeEvent(event)


# ---------------------------------------------------------------------------
# 6. CLI
# ---------------------------------------------------------------------------
def dark_palette():
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(*BG))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(*TEXT))
    palette.setColor(QPalette.ColorRole.Base, QColor(*PANEL_BG))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(*BG))
    palette.setColor(QPalette.ColorRole.Text, QColor(*TEXT))
    palette.setColor(QPalette.ColorRole.Button, QColor(*PANEL_BG))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(*TEXT))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(*PANEL_BG))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(*TEXT))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(47, 79, 122))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(240, 240, 245))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(*DIM))
    return palette


def apply_dark_theme(app):
    """Тёмная тема окна и подсказок (системная по умолчанию светлая)."""
    app.setStyle("Fusion")
    app.setPalette(dark_palette())
    app.setStyleSheet(
        "QToolTip { background: #202026; color: #ebebf0;"
        " border: 1px solid #4a4a58; padding: 4px 6px; }")


def build_parser():
    ap = argparse.ArgumentParser(
        description=tr("Плеер таймлапса партии HoMM3/HotA по папке с .GM1/.GM2"))
    add_language(ap)
    ap.add_argument("folder", nargs="?",
                    help=tr("папка с сейвами .GM1/.GM2 (если не указана — пустое окно)"))
    ap.add_argument("--fps", type=int, default=ANIM_FPS,
                    help=tr("кадров в секунду при проигрывании, то есть как "
                         "часто перерисовывается кадр (по умолчанию %d)")
                         % ANIM_FPS)
    ap.add_argument("--speed", type=float, default=DAY_SPEED,
                    help=tr("скорость героев в клетках за секунду (по умолчанию "
                         "%.0f): от неё зависит, сколько длится день") % DAY_SPEED)
    ap.add_argument("--hold", type=float, default=DAY_HOLD,
                    help=tr("пауза на итоговом кадре дня, секунд (по умолчанию "
                         "%.2f)") % DAY_HOLD)
    ap.add_argument("--level", default="both", choices=["0", "1", "both"],
                    help=tr("какие уровни карты показывать"))
    ap.add_argument("--player", default=None, metavar="all|0..7",
                    help=tr("оставлен для совместимости и ни на что не влияет: "
                         "тумана войны в кадре больше нет"))
    ap.add_argument("--scale", type=int, default=None,
                    help=tr("пикселей на клетку (по умолчанию — по размеру окна)"))
    ap.add_argument("--play", action="store_true",
                    help=tr("оставлен для совместимости и ни на что не влияет: "
                         "проигрывание по времени (пробел) выключено, окно "
                         "показывает день за днём"))
    ap.add_argument("--show", default=",".join(gm1anim.LAYERS_DEFAULT),
                    help=tr("слои карты через запятую: obstacles (непроходимые "
                         "клетки), artifacts, monsters (отряды), objects "
                         "(сокровищницы); none — выключить всё "
                         "(по умолчанию включены все)"))
    return ap


def main(argv=None):
    select_language(argv, default="ru")
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        layers = gm1anim.parse_layers(args.show)
    except ValueError as exc:
        parser.error(str(exc))
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("h3parser timelapse")
    apply_dark_theme(app)
    window = MainWindow(folder=args.folder, fps=args.fps, level=args.level,
                        scale=args.scale, play=args.play,
                        speed=args.speed, hold=args.hold, show=layers)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
