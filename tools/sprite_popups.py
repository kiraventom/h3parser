#!/usr/bin/env python3
"""Спрайтовые попапы объектов карты — вместо текстовых подсказок `QToolTip`.

Попап рисуется Pillow-ом, как окно героя (`hero_window`), и проверяется в
тестах без экрана. Подложка — общая с окном героя: рамка 9-slice и кожа из
`popup_canvas` (`data/popup_ui/`).

Что показывается (слова те же, что были в текстовых подсказках `gm1gui`):

  * отряд — портрет существа, число и уровень;
  * артефакт — иконка из инвентаря и имя;
  * шахта — иконка ресурса, флаг владельца, охрана портретами, «заброшена»;
  * жилище — портрет существа, уровень, «доступно для найма: N», владелец;
  * сокровищница / утопия / качалка — спрайт объекта, охрана портретами и
    «сила N», награда иконками ресурсов и существ, артефакты утопии, навыки
    университета, чем платить за уровень у древа знаний.

Значок флага владельца есть только у того, что в игре можно захватить, —
у шахты (город и герой рисуются своими попапами). Жилища, сокровищницы,
утопии и качалки не захватываются: в записи жилища владелец всегда `0xFF`,
а у банков поля владельца нет вовсе, так что флаг там был бы всегда серым
и означал бы ровно ничего.

Дифф с прошлым днём — как в окне героя: у отряда «зачёркнутое старое → новое»
зелёным при приросте и красным при потере, погибший отряд — призрачный
портрет с «было → 0».

`popup_image(kind, data, prev)` возвращает PIL RGB или None, если подложки нет
(тогда `gm1gui` показывает прежнюю текстовую подсказку).
"""
import math
import os

from PIL import Image, ImageDraw, ImageEnhance, ImageOps

import gm1anim
import hero_modes
import popup_canvas
from h3parser.i18n import language, tr
import town_buildings

WIDTH = 360                       # ширина попапа (рамка + поля)
PAD = 10                          # поле внутри рамки
HEADER_ICON = 64                  # слот картинки объекта в шапке
ROW_ICON = 58                     # ширина клетки портрета в сетке
ROW_CELL = 60                     # шаг клетки портрета
ROW_H = 64                        # высота картинки в клетке
ROW_BLOCK = ROW_H + 16            # клетка вместе с числом под портретом
REWARD_ICON = 32                  # иконка ресурса/артефакта в награде
REWARD_CELL = 44
RAIDED_ALPHA = 0.5                # награда разграбленной сокровищницы
SKILL_ICON = 32
LINE_H = 16
EFFECT_ICON = 56
EFFECT_CELL = 80
COMPONENT_GAP = 18
# Ряд жилищ в окне города: сверху спрайт жилища, под ним существо и два
# числа (прирост слева, сколько ждёт найма справа)
DWELL_CELL = 50                   # 8 жилищ Factory × 50 = 400 = ширина ряда
DWELL_ICON = (48, 44)             # слот иконки постройки 58×64
DWELL_PORTRAIT = 30               # портрет существа под жилищем
DWELL_H = DWELL_ICON[1] + DWELL_PORTRAIT + 15 + 8
BUILD_CELL = 64                   # клетка строки построек (экономика, …)
# Клетка построек шире клетки жилищ (64 против 50): под иконкой должна влезть
# подпись, а «Сокровищница»/«Мистический пруд» в 50 px не помещаются даже
# 8-м шрифтом (мельче `gm1anim._font` не умеет). Ряд из четырёх клеток всё
# равно уже ряда из восьми жилищ (256 против 400).
BUILD_LABEL_SIZE = 8
BUILD_LABEL_LINE = 9
BUILD_LABEL_H = 2 * BUILD_LABEL_LINE + 2
BUILD_H = DWELL_ICON[1] + 6 + BUILD_LABEL_H
TOWN_SCREENS = ("Обзор", "Гильдия магов", "Гарнизон", "Префектура")
TOWN_WIDTH = 448                  # шире прочих: восемь жилищ Factory в ряд
SECSKILL_PATH = os.path.join(gm1anim.HERO_UI_DIR, "secskill.png")

TEXT = popup_canvas.TEXT
DIM = popup_canvas.DIM
ADD = popup_canvas.ADD
GONE = popup_canvas.GONE


# ---------------------------------------------------------------------------
# Подписи: одни и те же слова, что в текстовых подсказках `gm1gui`
# ---------------------------------------------------------------------------
OBJECT_KIND_WORDS = {"bank": "сокровищница", "utopia": "утопия драконов",
                     "booster": "качалка"}
# Объекты, у которых имя уже готовое название: «качалка: университет» не надо
SELF_NAMED_OBJECTS = {"avsuniv0", "avxtrek0", "avsutop0", "avsutopw", "avxtwngt"}


def owner_name(owner):
    """Имя владельца по номеру цвета: «красный», «нейтральный», …"""
    return tr(gm1anim.PLAYER_NAMES.get(owner, tr("нейтральный")))


def mine_title(mine):
    return tr("шахта: %s") % (tr(mine.get("resource")) or "?")


def owner_line(owner):
    return tr("владелец: %s") % owner_name(owner)


def dwelling_title(dwelling):
    name = tr(dwelling.get("creature_name"))
    level = dwelling.get("creature_level")
    if name and level:
        return tr("жилище: %s (уровень %d)") % (name, level)
    if name:
        return tr("жилище: %s") % name
    return tr("жилище")


def monster_title(monster):
    return tr("монстр: %s") % tr(monster.get("name"))


def artifact_title(artifact):
    return tr("артефакт: %s") % tr(artifact.get("name"))


def town_title(town):
    """Заголовок города: имя и фракция (как в текстовой подсказке)."""
    name = (town.get("name") or "").strip()
    faction = town.get("faction") or gm1anim.town_faction(town.get("type"))
    name, faction = tr(name), tr(faction)
    if name and faction:
        return "%s (%s)" % (name, faction)
    return name or faction or tr("город")


def object_title(obj):
    """Заголовок важного объекта: вид, имя и уровень (как в тексте)."""
    kind = tr(OBJECT_KIND_WORDS.get(obj.get("kind"), tr("объект")))
    name = (obj.get("name") or obj.get("bank_type") or obj.get("name_en")
            or obj.get("def") or "?")
    name = (obj.get("name_en") if language() == "en" else None) or tr(name)
    if obj.get("kind") == "portal" or obj.get("def") in SELF_NAMED_OBJECTS:
        return name
    return "%s: %s" % (kind, name)


# ---------------------------------------------------------------------------
# Дифф отряда: одна логика и для картинок, и для текста (`gm1gui`)
# ---------------------------------------------------------------------------
def stack_diff(now, prev):
    """Стеки отряда с тем, что было в прошлом дне (по имени, как в тексте).

    Возвращает список словарей:
    `creature`, `name`, `count`, `was` (None — сравнивать не с чем или стек
    новый), `added` (стек появился при известном прошлом дне), `died` (стек
    был вчера и исчез — тогда `count` — вчерашнее число).
    """
    rows = []
    if prev is None:
        for stack in now or ():
            rows.append({"creature": stack.get("creature"),
                         "name": stack.get("name"),
                         "count": stack.get("count") or 0,
                         "was": None, "added": False, "died": False})
        return rows
    prev_by = {}
    for stack in prev or ():
        prev_by.setdefault(stack.get("name"), stack)
    seen = set()
    for stack in now or ():
        name = stack.get("name")
        count = stack.get("count") or 0
        seen.add(name)
        old = prev_by.get(name)
        if old is None:
            rows.append({"creature": stack.get("creature"), "name": name,
                         "count": count, "was": 0, "added": True,
                         "died": False})
        else:
            rows.append({"creature": stack.get("creature"), "name": name,
                         "count": count,
                         "was": old.get("count") or 0, "added": False,
                         "died": False})
    for stack in prev or ():
        name = stack.get("name")
        if name in seen:
            continue
        rows.append({"creature": stack.get("creature"), "name": name,
                     "count": stack.get("count") or 0, "was": None,
                     "added": False, "died": True})
    return rows


# ---------------------------------------------------------------------------
# Карточка: шапка, подписи, сетки иконок
# ---------------------------------------------------------------------------
class Card:
    """Полотно попапа: блоки рисуются сверху вниз, размер — по содержимому."""

    def __init__(self, width=WIDTH):
        self.width = width
        self.blocks = []
        border = popup_canvas.meta()["border"]
        self.x = border + PAD
        self.right = width - border - PAD

    # --- блоки ---------------------------------------------------------
    def header(self, icon, title, subtitle=None, flag=None, effects=()):
        """Шапка: картинка объекта в слоте, имя и вторая строка мельче."""
        self.blocks.append(("header", {"icon": icon, "title": title,
                                       "subtitle": subtitle, "flag": flag,
                                       "effects": effects}))
        return self

    def label(self, value, color=None):
        self.blocks.append(("label", {"text": value, "color": color}))
        return self

    def line(self, value, color=None):
        self.blocks.append(("line", {"text": value, "color": color}))
        return self

    def grid(self, items, label=None):
        """Сетка портретов с числами (армия, гарнизон, охрана)."""
        self.blocks.append(("grid", {"items": items, "label": label}))
        return self

    def icons(self, items, label=None):
        """Сетка мелких иконок с числом под ними (награда, артефакты)."""
        self.blocks.append(("icons", {"items": items, "label": label}))
        return self

    def components(self, ids):
        """Состав сборного артефакта одной строкой."""
        self.blocks.append(("components", ids))
        return self

    def skills(self, items, label=None):
        """Сетка навыков: иконка и название (университет)."""
        self.blocks.append(("skills", {"items": items, "label": label}))
        return self

    def buildings(self, rows):
        """Строки построек города: клетки 58×64 без чисел."""
        self.blocks.append(("buildings", {"rows": rows}))
        return self

    def dwellings(self, items, label=None):
        """Ряд жилищ города: иконка постройки, существо и два числа под ним."""
        self.blocks.append(("dwellings", {"items": items, "label": label}))
        return self

    # --- отрисовка -----------------------------------------------------
    def _block_height(self, draw, block):
        kind, data = block
        inner = self.right - self.x
        if kind == "header":
            lines, size, sub = self._header_layout(draw, data)
            title_h = len(lines) * (size + 4)
            body = title_h + 4 + len(sub) * LINE_H
            body += sum(height for height, _ in self._effect_rows(draw, data))
            return max(HEADER_ICON, body) + 8
        if kind in ("label", "line"):
            size = 13 if kind == "label" else 12
            text = data["text"]
            return len(_wrap(draw, text, size,
                             inner)) * LINE_H + (2 if kind == "line" else 0)
        if kind == "grid":
            cols = max(1, inner // ROW_CELL)
            rows = int(math.ceil(len(data["items"]) / float(cols)))
            return (16 if data["label"] else 0) + rows * ROW_BLOCK
        if kind == "icons":
            cols = max(1, inner // REWARD_CELL)
            rows = int(math.ceil(len(data["items"]) / float(cols)))
            return (16 if data["label"] else 0) + rows * (REWARD_ICON + 16)
        if kind == "components":
            return REWARD_ICON
        if kind == "skills":
            cols = 2
            rows = int(math.ceil(len(data["items"]) / float(cols)))
            return (16 if data["label"] else 0) + rows * (SKILL_ICON + 6)
        if kind == "dwellings":
            return (16 if data["label"] else 0) + DWELL_H
        if kind == "buildings":
            return len(data["rows"]) * BUILD_H
        return 0

    def _draw_block(self, canvas, draw, block, y):
        kind, data = block
        inner = self.right - self.x
        if kind == "header":
            return self._draw_header(canvas, draw, data, y)
        if kind in ("label", "line"):
            size = 13 if kind == "label" else 12
            color = data.get("color") or (TEXT if kind == "label" else DIM)
            for part in _wrap(draw, data["text"], size, inner):
                popup_canvas.text(draw, (self.x, y), part, size=size,
                                  fill=color, stroke=1)
                y += LINE_H
            return y
        if kind == "grid":
            if data["label"]:
                popup_canvas.text(draw, (self.x, y), data["label"], size=12,
                                  fill=DIM, stroke=1)
                y += 16
            cols = max(1, inner // ROW_CELL)
            for i, item in enumerate(data["items"]):
                cx = self.x + (i % cols) * ROW_CELL
                cy = y + (i // cols) * ROW_BLOCK
                self._draw_grid_item(canvas, draw, item, (cx, cy))
            rows = int(math.ceil(len(data["items"]) / float(cols)))
            return y + rows * ROW_BLOCK
        if kind == "icons":
            if data["label"]:
                popup_canvas.text(draw, (self.x, y), data["label"], size=12,
                                  fill=DIM, stroke=1)
                y += 16
            cols = max(1, inner // REWARD_CELL)
            for i, item in enumerate(data["items"]):
                cx = self.x + (i % cols) * REWARD_CELL
                cy = y + (i // cols) * (REWARD_ICON + 16)
                self._draw_icon_item(canvas, draw, item, (cx, cy))
            rows = int(math.ceil(len(data["items"]) / float(cols)))
            return y + rows * (REWARD_ICON + 16)
        if kind == "components":
            step = REWARD_ICON + COMPONENT_GAP
            x = self.x + (inner - (len(data) * step - COMPONENT_GAP)) // 2
            for i, aid in enumerate(data):
                if i:
                    popup_canvas.text(draw, (x - COMPONENT_GAP // 2, y + REWARD_ICON // 2),
                                      "+", size=16, anchor="mm", stroke=1)
                icon = gm1anim.artifact_icon(aid, REWARD_ICON)
                if icon is not None:
                    popup_canvas.paste(canvas, icon, (x, y), cell=REWARD_ICON)
                else:
                    popup_canvas.text(draw, (x + REWARD_ICON // 2, y + REWARD_ICON // 2),
                                      str(aid), size=12, anchor="mm", stroke=1)
                x += step
            return y + REWARD_ICON
        if kind == "skills":
            if data["label"]:
                popup_canvas.text(draw, (self.x, y), data["label"], size=12,
                                  fill=DIM, stroke=1)
                y += 16
            col_w = inner // 2
            for i, item in enumerate(data["items"]):
                cx = self.x + (i % 2) * col_w
                cy = y + (i // 2) * (SKILL_ICON + 6)
                icon = item.get("icon")
                if icon is not None:
                    canvas.paste(icon, (cx, cy), icon)
                popup_canvas.text(draw, (cx + SKILL_ICON + 6, cy + 9),
                                  tr(item.get("name")) or "", size=12, stroke=1)
            rows = int(math.ceil(len(data["items"]) / 2.0))
            return y + rows * (SKILL_ICON + 6)
        if kind == "buildings":
            for row in data["rows"]:
                # строки стоят друг под другом слева: клетки — фиксированные
                # места построек, поэтому столбцы совпадают от строки к строке
                left = self.x
                for i, slot in enumerate(row):
                    self._draw_build_slot(canvas, draw,
                                          (left + i * BUILD_CELL, y), slot)
                y += BUILD_H
            return y
        if kind == "dwellings":
            if data["label"]:
                popup_canvas.text(draw, (self.x, y), data["label"], size=12,
                                  fill=DIM, stroke=1)
                y += 16
            count = len(data["items"])
            left = self.x + max(0, (inner - count * DWELL_CELL) // 2)
            for i, item in enumerate(data["items"]):
                self._draw_dwelling(canvas, draw, item,
                                    (left + i * DWELL_CELL, y))
            return y + DWELL_H
        return y

    def _draw_header(self, canvas, draw, data, y):
        popup_canvas.slot(draw, (self.x, y), (HEADER_ICON, HEADER_ICON))
        icon = popup_canvas.fit(data.get("icon"), (HEADER_ICON - 6,
                                                   HEADER_ICON - 6))
        if icon is not None:
            popup_canvas.paste(canvas, icon,
                              (self.x + 3, y + 3), cell=HEADER_ICON - 6)
        tx = self.x + HEADER_ICON + 8
        lines, size, sub = self._header_layout(draw, data)
        top = y + 2
        for i, part in enumerate(lines):
            popup_canvas.text(draw, (tx, top + i * (size + 4)), part,
                              size=size, weight="semibold", stroke=1)
        top += len(lines) * (size + 4) + 2
        for i, part in enumerate(sub):
            popup_canvas.text(draw, (tx, top + i * LINE_H), part, size=12,
                              fill=DIM, stroke=1)
        effect_y = top + len(sub) * LINE_H
        for height, row in self._effect_rows(draw, data):
            icon_y = effect_y + (LINE_H if any(item[3] == "enemy" for item in row) else 0)
            for x, icon, labels, mark in row:
                if mark == "enemy":
                    popup_canvas.text(draw, (x + EFFECT_ICON // 2, effect_y), tr("враг"),
                                      size=12, anchor="mt", fill=GONE, stroke=1)
                if icon is not None:
                    left = x + (EFFECT_ICON - icon.width) // 2
                    iy = icon_y + (EFFECT_ICON - icon.height) // 2
                    canvas.paste(icon, (left, iy), icon)
                    right, bottom = left + icon.width - 1, iy + icon.height - 1
                    if mark == "spells":
                        draw.rectangle((left - 1, iy - 1, right + 1, bottom + 1),
                                       outline=ADD, width=2)
                    elif mark == "immunity":
                        draw.line((left, bottom, right, iy), fill=GONE, width=2)
                for i, label in enumerate(labels):
                    popup_canvas.text(draw, (x + EFFECT_ICON // 2,
                                             icon_y + EFFECT_ICON + 4 + i * 14),
                                      label, size=12, anchor="mt", fill=TEXT, stroke=1)
            effect_y += height
        flag = data.get("flag")
        if flag is not None:
            canvas.paste(flag, (self.right - flag.width, y + 2), flag)
        return y + max(HEADER_ICON, effect_y - y) + 8

    def _effect_rows(self, draw, data):
        x = self.x + HEADER_ICON + 8
        columns = max(1, (self.right - x) // EFFECT_CELL)
        cell = (self.right - x) // columns
        effects = data["effects"]
        for start in range(0, len(effects), columns):
            row = []
            for col, (icon, name, value, mark) in enumerate(
                    effects[start:start + columns]):
                label = name if icon is None or mark is None else ""
                if icon is None and mark in ("spells", "immunity"):
                    prefix = tr("Даёт") if mark == "spells" else tr("Иммунитет:")
                    label = "%s %s" % (prefix, name)
                labels = [value] if value else []
                labels.extend(_wrap(draw, label, 12, cell - 5) if label else ())
                if icon is not None:
                    scale = EFFECT_ICON / max(icon.size)
                    icon = icon.resize(tuple(round(side * scale) for side in icon.size),
                                       Image.Resampling.LANCZOS)
                row.append((x + col * cell + (cell - EFFECT_ICON) // 2,
                            icon, labels, mark))
            top_pad = LINE_H if any(item[3] == "enemy" for item in row) else 0
            yield top_pad + EFFECT_ICON + 8 + 14 * max(len(item[2]) for item in row), row

    def _header_layout(self, draw, data):
        """Перенести заголовок и подзаголовок в пределах шапки.

        Имена артефактов и сокровищниц длинные («Breastplate of Brimstone»,
        «склады циклопов»), а справа ещё стоит флаг владельца: без переноса
        заголовок уезжал прямо на золотую рамку.
        """
        tx = self.x + HEADER_ICON + 8
        flag = data.get("flag")
        reserve = (flag.width + 8) if flag is not None else 0
        avail = max(48, self.right - tx - reserve)
        title = data.get("title") or ""
        size = 15
        lines = _wrap(draw, title, size, avail, "semibold")
        sub = _wrap(draw, data.get("subtitle"), 12, avail) \
            if data.get("subtitle") else []
        return lines, size, sub

    def _draw_grid_item(self, canvas, draw, item, xy):
        x, y = xy
        popup_canvas.slot(draw, (x, y), (ROW_ICON, ROW_H))
        icon = popup_canvas.fit(item.get("icon"), (ROW_ICON, ROW_H))
        if icon is not None:
            if item.get("died"):
                # погибший отряд — призрачный портрет, как в окне героя
                ghost = icon.copy()
                ghost.putalpha(ghost.getchannel("A").point(
                    lambda v: int(v * 0.35)))
                icon = ghost
            canvas.paste(icon, (x + (ROW_ICON - icon.width) // 2,
                                y + (ROW_H - icon.height) // 2), icon)
        count = item.get("count") or 0
        was = item.get("was")
        right = x + ROW_ICON - 1
        bottom = y + ROW_H + 13
        if item.get("died"):
            popup_canvas.diff_text(draw, right, bottom, count, 0, size=12,
                                   max_width=ROW_ICON - 4)
        elif was is None:
            if count:
                popup_canvas.text(draw, (x + ROW_ICON // 2, y + ROW_H + 1),
                                  str(count), size=12, weight="semibold",
                                  anchor="ma", stroke=1)
        elif was != count:
            popup_canvas.diff_text(draw, right, bottom, was, count, size=12,
                                   max_width=ROW_ICON - 4)
        else:
            popup_canvas.text(draw, (x + ROW_ICON // 2, y + ROW_H + 1),
                              str(count), size=12, weight="semibold",
                              anchor="ma", stroke=1)

    def _draw_build_slot(self, canvas, draw, xy, slot):
        """Клетка строки построек: иконка 58×64, подпись и пустой квадрат.

        Подпись есть только у построенного: у пустой клетки это место
        оставлено коже, чтобы не читалось «здание без названия».
        """
        x, y = xy
        w, h = DWELL_ICON
        popup_canvas.slot(draw, (x + 1, y), (w, h))
        built = bool(slot.get("built"))
        sprite = slot.get("icon")
        if sprite is not None and built:
            sprite = popup_canvas.fit(sprite, (w, h))
            canvas.paste(sprite, (x + 1 + (w - sprite.width) // 2,
                                  y + (h - sprite.height) // 2), sprite)
        elif built:
            # постройка есть, а иконки для неё в атласе нет — клетка заметно
            # светлее пустой, чтобы «построено» не читалось как «не построено»
            draw.rectangle([x + 2, y + 1, x + w - 1, y + h - 1],
                           fill=(66, 50, 32))
        name = tr(slot.get("name"))
        if built and name:
            lines, size = _fit_label(draw, name, BUILD_CELL - 4)
            for i, part in enumerate(lines[:2]):
                popup_canvas.text(draw, (x + BUILD_CELL // 2,
                                         y + h + 2 + i * BUILD_LABEL_LINE),
                                  part, size=size, fill=TEXT,
                                  anchor="ma", stroke=1)

    def _draw_dwelling(self, canvas, draw, item, xy):
        """Клетка ряда жилищ: жилище сверху, существо и два числа снизу.

        Непостроенное — серое и полупрозрачное (видно, к чему город ещё
        не дорос); улучшенное — маленькая зелёная стрелка вверх над
        жилищем. Под жилищем портрет существа, слева «+N» недельного
        прироста (зелёным, если он больше базового), справа — сколько
        ждёт найма.
        """
        x, y = xy
        w, h = DWELL_ICON
        popup_canvas.slot(draw, (x + 1, y), (w, h))
        sprite = item.get("icon")
        if sprite is not None and item.get("built"):
            sprite = popup_canvas.fit(sprite, (w, h))
            canvas.paste(sprite, (x + 1 + (w - sprite.width) // 2,
                                  y + (h - sprite.height) // 2), sprite)
        if not item.get("built"):
            return
        growth = item.get("growth")
        if growth is not None:
            # прирост — на самой постройке, под иконкой
            color = ADD if item.get("booster") else TEXT
            popup_canvas.text(draw, (x + DWELL_CELL // 2, y + h - 12),
                              "+%d" % growth, size=11, fill=color,
                              weight="semibold", anchor="ma", stroke=1)
        portrait = item.get("creature")
        if portrait is not None:
            py = y + h + 1
            canvas.paste(portrait, (x + (DWELL_CELL - portrait.width) // 2,
                                    py), portrait)
        available = item.get("available")
        if available is not None:
            ny = y + h + DWELL_PORTRAIT + 4
            draw.rectangle([x + 1, ny - 2, x + DWELL_CELL - 2, ny + 13],
                           fill=popup_canvas.SLOT_BG)
            popup_canvas.text(draw, (x + DWELL_CELL // 2, ny), str(available),
                              size=11, weight="semibold", anchor="ma",
                              stroke=1)

    def _draw_icon_item(self, canvas, draw, item, xy):
        x, y = xy
        icon = popup_canvas.fit(item.get("icon"),
                                (REWARD_ICON, REWARD_ICON))
        # разграбленная награда рисуется наполовину прозрачной: её уже нет
        alpha = item.get("alpha")
        if icon is not None and alpha is not None and alpha < 1.0:
            icon = icon.copy()
            icon.putalpha(icon.getchannel("A").point(
                lambda v: int(v * alpha)))
        if icon is not None:
            canvas.paste(icon, (x + (REWARD_ICON - icon.width) // 2,
                                y + (REWARD_ICON - icon.height) // 2), icon)
        value = item.get("count")
        if value:
            popup_canvas.text(draw, (x + REWARD_ICON // 2, y + REWARD_ICON + 1),
                              str(value), size=11, anchor="ma", stroke=1,
                              fill=item.get("color") or TEXT)

    def _fit_width(self, draw):
        """Сжать карточку до самого широкого блока в пределах текущей ширины."""
        inner = self.right - self.x
        widths = []
        for kind, data in self.blocks:
            if kind == "header":
                font = gm1anim._font(15, "semibold")
                words = data["title"].split()
                title = draw.textlength(data["title"], font=font)
                if data["effects"] and len(words) > 1:
                    title = min(max(draw.textlength(" ".join(words[:i]), font=font),
                                    draw.textlength(" ".join(words[i:]), font=font))
                                for i in range(1, len(words)))
                subtitle = draw.textlength(data["subtitle"] or "", font=gm1anim._font(12))
                effects = EFFECT_CELL * len(data["effects"])
                widths.append(HEADER_ICON + 8 + max(title, subtitle, effects))
            elif kind in ("grid", "icons"):
                step = ROW_CELL if kind == "grid" else REWARD_CELL
                label = draw.textlength(data["label"] or "", font=gm1anim._font(12))
                widths.append(max(step * len(data["items"]), label))
            elif kind == "components":
                widths.append(len(data) * (REWARD_ICON + COMPONENT_GAP) - COMPONENT_GAP)
            elif kind == "skills":
                widths.append(inner)
            else:
                widths.append(draw.textlength(data["text"], font=gm1anim._font(12)))
        self.width = math.ceil(min(inner, max(widths))) + 2 * self.x
        self.right = self.width - self.x

    def image(self, vertical_pad=PAD, *, fit_width=False):
        """Собрать картинку попапа; None — если подложки нет."""
        scratch = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        if fit_width and self.blocks:
            self._fit_width(scratch)
        height = 0
        for block in self.blocks:
            height += self._block_height(scratch, block)
        height += 2 * vertical_pad
        canvas = popup_canvas.background(self.width, height)
        if canvas is None:
            return None
        canvas = canvas.copy()
        draw = ImageDraw.Draw(canvas)
        y = vertical_pad
        for block in self.blocks:
            y = self._draw_block(canvas, draw, block, y)
        return canvas


def _fit_label(draw, value, width):
    """Подпись постройки в две строки: ужать шрифт под самое длинное слово.

    Клетка всего 50 px, а слова бывают длиннее: «Мистический» в 8 px не
    влезает и вылезал на соседнюю клетку. Шрифт уменьшается до 6 px —
    меньше в игре уже не читается.
    """
    size = BUILD_LABEL_SIZE
    while size > 6:
        font = gm1anim._font(size)
        longest = max((draw.textlength(w, font=font)
                       for w in str(value).split()), default=0)
        if longest <= width:
            break
        size -= 1
    return _wrap(draw, value, size, width), size


def _wrap(draw, value, size, width, weight="regular"):
    """Разбить строку по ширине (по словам, шрифтом нужного размера).

    `weight` обязателен тому же, каким строка будет нарисована: заголовок —
    semibold, и мерять его обычным шрифтом значит ошибиться на пару букв и
    оставить одну строку вместо двух.
    """
    font = gm1anim._font(size, weight)
    words = str(value).split()
    lines = []
    current = ""
    for word in words:
        probe = word if not current else current + " " + word
        if draw.textlength(probe, font=font) <= width or not current:
            current = probe
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines or [""]


# ---------------------------------------------------------------------------
# Данные -> блоки
# ---------------------------------------------------------------------------
def _stack_items(stacks):
    """Портреты отряда для сетки (без диффа — охрана банка, первый день)."""
    items = []
    for stack in stacks or ():
        cid = stack.get("creature")
        icon = gm1anim.creature_portrait(cid, ROW_H)
        if icon is None:
            icon = gm1anim.creature_map_icon(cid, ROW_H)
        items.append({"icon": icon, "count": stack.get("count") or 0,
                      "was": None, "died": False})
    return items


def _diff_stack_items(rows):
    """Сетка отряда с диффом к прошлому дню (армия, гарнизон, охрана)."""
    items = []
    for row in rows:
        cid = row.get("creature")
        icon = gm1anim.creature_portrait(cid, ROW_H)
        if icon is None:
            icon = gm1anim.creature_map_icon(cid, ROW_H)
        items.append({"icon": icon, "count": row.get("count") or 0,
                      "was": row.get("was"), "died": row.get("died"),
                      "added": row.get("added")})
    return items


def monster_image(monster):
    cid = monster.get("creature")
    icon = gm1anim.creature_portrait(cid, HEADER_ICON)
    if icon is None:
        icon = gm1anim.creature_map_icon(cid, HEADER_ICON)
    parts = []
    if monster.get("count"):
        parts.append(tr("%d существ") % monster["count"])
    if monster.get("level"):
        parts.append(tr("уровень %d") % monster["level"])
    if monster.get("power"):
        parts.append(tr("мощь %d") % monster["power"])
    card = Card().header(icon, monster_title(monster), " · ".join(parts))
    return card.image()


RESOURCE_ORDER = ("wood", "mercury", "ore", "sulfur", "crystal", "gem", "gold")
STATUS_ICONS = {
    "morale": ("боевой дух", "Morale.gif", "Morale-1.gif"),
    "luck": ("удача", "Luck.gif", "Luck-1_HotA.gif"),
}
ARTIFACT_STATS = ("атака", "защита", "сила магии", "знания")
RESOURCE_LABELS = {
    "wood": "дерево", "ore": "руда", "mercury": "ртуть", "sulfur": "сера",
    "crystal": "кристаллы", "gem": "самоцветы", "gold": "золото",
}


def _artifact_effect(artifact):
    aid = artifact.get("artifact")
    if aid == 1:
        name = gm1anim._json_table("spells.json").get(artifact.get("sub"))
        return {"spells": [name]} if name else {}
    effect = gm1anim._json_table("artifact_effects.json").get(aid) or {}
    return {key: sorted(value, key=hero_modes.spell_name_sort_key)
            if key in ("spells", "immunity") else value
            for key, value in effect.items()}


def _status_effects(effect):
    for prefix in ("", "enemy_"):
        for key, (label, positive, negative) in STATUS_ICONS.items():
            value = effect.get(prefix + key)
            if value:
                yield (tr(label) + (tr(" врага") if prefix else ""), value,
                       positive if value > 0 else negative, bool(prefix))


def artifact_effect_lines(artifact):
    """Текстовый вариант карточки для QToolTip."""
    effect = _artifact_effect(artifact)
    modifiers = ["%+d %s" % (value, tr(label))
                 for label, value in zip(ARTIFACT_STATS, effect.get("primary", ()))
                 if value]
    modifiers.extend("%+d %s" % (value, tr(label))
                     for label, value, _, _ in _status_effects(effect))
    lines = [", ".join(modifiers)] if modifiers else []
    spells = effect.get("spells")
    if spells:
        label = tr("Даёт заклинание: ") if len(spells) == 1 else tr("Даёт заклинания: ")
        lines.append(label + ", ".join(map(tr, spells)))
    if effect.get("immunity"):
        lines.append(tr("Иммунитет: ") + ", ".join(map(tr, effect["immunity"])))
    for name, value in effect.get("skills", {}).items():
        lines.append("%s %+.3g%%" % (tr(name), value))
    for name, value in effect.get("resources", {}).items():
        lines.append(tr("%s %+d в день") % (tr(RESOURCE_LABELS[name]), value))
    if effect.get("components"):
        lines.append(" + ".join(tr(gm1anim.artifact_name(aid)) for aid in effect["components"]))
    return lines + [tr(line) for line in effect.get("text", [])]


def _effect_tile(filename, index):
    """Атласы Pskill и Resour82 — горизонтальные полосы ячеек 82×93."""
    sheet = popup_canvas.sheet(os.path.join(popup_canvas.UI_DIR, filename))
    if sheet is None:
        return None
    return sheet.crop((index * 82, 0, (index + 1) * 82, 93))


def _artifact_effect_icons(effect):
    icons = []
    for index, value in enumerate(effect.get("primary", ())):
        if value:
            icon = _effect_tile("Pskill.png", index)
            icons.append((icon, tr(ARTIFACT_STATS[index]), "%+d" % value, "primary"))
    for label, value, filename, enemy in _status_effects(effect):
        icon = popup_canvas.sheet(os.path.join(popup_canvas.UI_DIR, filename))
        icons.append((icon, label, "%+d" % value, "enemy" if enemy else "status"))
    if effect.get("spells") or effect.get("immunity"):
        spell_ids = hero_modes.name_ids()
        for kind in ("spells", "immunity"):
            for name in effect.get(kind, ()):
                ids = spell_ids.get(name)
                icon = hero_modes.spell_icon(ids[0] if ids else None, EFFECT_ICON)
                icons.append((icon, tr(name), None, kind))
    if effect.get("skills"):
        skill_ids = {name: sid for sid, name in gm1anim._json_table("skills.json").items()}
        for name, value in effect["skills"].items():
            sid = skill_ids.get(name)
            icon = None
            if sid is not None:
                index = 1 + 3 * int(sid)
                sheet = popup_canvas.sheet(os.path.join(popup_canvas.UI_DIR, "Secsk82.png"))
                icon = (_effect_tile("Secsk82.png", index)
                        if sheet is not None and (index + 1) * 82 <= sheet.width
                        else _skill_icon(sid))
            icons.append((icon, tr(name), "%+.3g%%" % value, "skill"))
    for name, value in effect.get("resources", {}).items():
        icon = _effect_tile("Resour82.png", RESOURCE_ORDER.index(name))
        icons.append((icon, tr(RESOURCE_LABELS[name]) + tr(" в день"), "%+d" % value, "resource"))
    return icons


def artifact_image(artifact):
    aid = artifact.get("artifact")
    icon = gm1anim.artifact_icon(aid, HEADER_ICON, artifact.get("sub", -1))
    effect = _artifact_effect(artifact)
    components = effect.get("components", ())
    width = WIDTH
    if (sum(bool(value) for value in effect.get("primary", ())) == 4
            or len(effect.get("resources", ())) == 4):
        width += EFFECT_CELL
    if components:
        row_width = len(components) * (REWARD_ICON + COMPONENT_GAP) - COMPONENT_GAP
        width = max(width, row_width + 2 * (popup_canvas.meta()["border"] + PAD))
    card = Card(width).header(icon, artifact_title(artifact),
                              " · ".join(map(tr, effect.get("text", ()))),
                              effects=_artifact_effect_icons(effect))
    if components:
        card.components(components)
    return card.image(vertical_pad=card.x, fit_width=True)


def mine_image(mine, prev=None):
    icon = gm1anim.resource_icon(tr(mine.get("resource")), HEADER_ICON)
    flag = popup_canvas.owner_flag(mine.get("owner"), 20)
    card = Card().header(icon, mine_title(mine), owner_line(mine.get("owner")),
                         flag=flag)
    guards = mine.get("guards") or []
    rows = stack_diff(guards, None if prev is None else prev.get("guards"))
    if rows:
        card.grid(_diff_stack_items(rows), tr("гарнизон:"))
    else:
        card.line(tr("гарнизон: пусто"))
    if mine.get("abandoned"):
        card.line(tr("заброшена"), GONE)
    return card.image()


def dwelling_image(dwelling):
    cid = dwelling.get("creature")
    icon = gm1anim.creature_portrait(cid, HEADER_ICON)
    if icon is None:
        icon = gm1anim.creature_map_icon(cid, HEADER_ICON)
    # без флага: жилища не захватываются (владелец в сейве всегда 0xFF)
    card = Card().header(icon, dwelling_title(dwelling),
                         owner_line(dwelling.get("owner")))
    if dwelling.get("available"):
        card.line(tr("доступно для найма: %d") % dwelling["available"], TEXT)
    return card.image()


def _dim(img, alpha=0.7, brightness=0.6):
    """Обесцветить и притушить: так рисуется то, чего в городе ещё нет.

    Именно затемнить, а не только обесцветить: светлое каменное жилище
    без этого на тёмной коже выглядит ярче построенного.
    """
    grey = ImageOps.grayscale(img).convert("RGBA")
    grey = ImageEnhance.Brightness(grey).enhance(brightness)
    grey.putalpha(grey.getchannel("A").point(lambda v: int(v * alpha)))
    return grey


def _up_arrow(draw, xy, size=9):
    """Маленькая зелёная стрелка вверх — жилище улучшено."""
    x, y = xy
    half = size // 2
    points = [(x + half, y), (x, y + size), (x + size, y + size)]
    draw.polygon(points, fill=ADD, outline=(12, 8, 6))


def _dwelling_items(town):
    """Ряд жилищ города для карточки: иконки постройки и существа + числа."""
    faction = town.get("faction") or gm1anim.town_faction(town.get("type"))
    variants = town_buildings.DWELLINGS.get(faction) or {}
    items = []
    for row in town.get("dwelling_rows") or ():
        cid = row.get("creature")
        options = variants.get(row.get("level")) or ()
        variant = min(row.get("variant") or 0, max(0, len(options) - 1))
        stem = options[variant] if options else None
        # у непостроенного жилища иконка всё равно не рисуется — не дёргаем
        # атлас лишний раз (см. `gm1anim.building_icon_cell`)
        icon = (town_buildings.icon(stem, max(DWELL_ICON))
                if row.get("built") else None)
        portrait = gm1anim.creature_portrait(cid, DWELL_PORTRAIT)
        if portrait is None:
            portrait = gm1anim.creature_map_icon(cid, DWELL_PORTRAIT)
        items.append({"icon": icon, "creature": portrait,
                      "built": bool(row.get("built")),
                      "upgraded": bool(row.get("upgraded")),
                      "growth": row.get("growth"),
                      "available": row.get("available"),
                      "booster": bool(row.get("booster")),
                      "level": row.get("level"),
                      "name": row.get("name")})
    return items


def town_image(town, prev=None, screen=0):
    """Город: спрайт, владелец, гарнизон и ряд жилищ с приростом и наймом.

    По решению человека 2026-12-07 город рисуется «компактно» (вариант B): без
    экрана TownView и без прочих построек — только то, что важно для найма:
    7 (у Factory 8) жилищ, существо под каждым, недельный прирост слева и
    сколько ждёт найма справа. Список построек остаётся в текстовом виде.
    """
    icon = gm1anim.town_map_sprite(town.get("sprite"), 1.0, town.get("owner"))
    if icon is not None:
        bbox = icon.split()[3].getbbox()
        if bbox:
            icon = icon.crop(bbox)
        icon = popup_canvas.fit(icon, (HEADER_ICON - 6, HEADER_ICON - 6))
    parts = [owner_line(town.get("owner"))]
    if town.get("buildings_count"):
        parts.append(tr("построек: %d") % town["buildings_count"])
    card = Card(TOWN_WIDTH).header(icon, town_title(town), " · ".join(parts),
                                   flag=popup_canvas.owner_flag(
                                       town.get("owner"), 20))
    if screen:
        card.label(tr(TOWN_SCREENS[screen]))
        if screen == 1:
            guild = town.get("guild_spells") or ()
            if not guild:
                card.line(tr("Гильдия не построена"))
            for level, spell_ids in enumerate(guild, 1):
                label = tr("Уровень %d") % level
                if spell_ids:
                    spell_ids = sorted(spell_ids, key=lambda sid: hero_modes.spell_sort_key(
                        sid, gm1anim.spell_name(sid)))
                    card.skills([{"icon": hero_modes.spell_icon(sid, SKILL_ICON),
                                  "name": gm1anim.spell_name(sid) or "№%d" % sid}
                                 for sid in spell_ids], label)
                else:
                    card.line(tr("%s — нет заклинаний") % label)
        elif screen == 2:
            _town_garrison(card, town, prev)
            for key, label in (("garrisoned_hero", tr("Герой в гарнизоне")),
                               ("visiting_hero", tr("Герой у ворот"))):
                hero_id = town.get(key, 255)
                if hero_id == 255:
                    card.line(tr("%s — нет") % label)
                else:
                    name = town.get(key + "_name") or "#%d" % hero_id
                    card.skills([{"icon": gm1anim.hero_portrait(hero_id, SKILL_ICON),
                                  "name": name}], label)
        else:
            economy = [slot for row in town_buildings.rows(town) for slot in row
                       if slot["built"] and slot["key"] in
                       ("hall", "market", "silo", "smith", "grail")]
            if economy:
                card.buildings([economy[:4], economy[4:]] if len(economy) > 4
                               else [economy])
            hall = next((slot for slot in economy if slot["key"] == "hall"), None)
            if hall:
                income = (500, 1000, 2000, 4000)[hall["level"] - 1]
                card.line(tr("Доход от ратуши — %d золота в день") % income)
            if "built_this_turn" in town:
                card.line(tr("Постройка в этот ход — %s") %
                          (tr("уже сделана") if town["built_this_turn"] else tr("ещё не сделана")))
        return card.image()
    _town_garrison(card, town, prev)
    # строки, где ни одна постройка не сделана, не рисуем: три пустых
    # квадрата ничего не сообщают
    rows = [row for row in town_buildings.rows(town)
            if any(slot["built"] for slot in row)]
    if rows:
        card.buildings(rows)
    dwellings = _dwelling_items(town)
    if dwellings:
        card.dwellings(dwellings)
    return card.image()


def _town_garrison(card, town, prev):
    rows = stack_diff(town.get("garrison"),
                      None if prev is None else prev.get("garrison"))
    if rows:
        card.grid(_diff_stack_items(rows), tr("гарнизон:"))
    else:
        card.line(tr("гарнизон: пусто"))


def _resources_items(resources, alpha=None):
    items = []
    for item in resources or ():
        icon = gm1anim.resource_icon(item.get("resource"), REWARD_ICON)
        items.append({"icon": icon, "count": item.get("count") or 0,
                      "alpha": alpha})
    return items


# Порядок: атака, защита, сила магии, знания.
BOOSTER_STATS = {
    "avsaxis0": ((0, 0, 1, 0), False),
    "avsgrdn0": ((0, 0, 0, 1), False),
    "avsmarl": ((0, 1, 0, 0), False),
    "avsmerc0": ((1, 0, 0, 0), False),
    "avsarna0": ((2, 2, 0, 0), True),
    "avswar20": ((1, 1, 0, 0), True),
    "avsschm0": ((0, 0, 1, 1), True),
    "avsschm1": ((0, 0, 1, 1), True),
    "avslibr0": ((2, 2, 2, 2), False),
    "avslibs0": ((2, 2, 2, 2), False),
    **dict.fromkeys(("avsclvd0", "avsclvg0", "avsclvs0", "avsmgarn"),
                    ((0, 0, 2, 2), True)),
}


def booster_effect(obj):
    return BOOSTER_STATS.get(obj.get("def"), ((), False))


def object_image(obj, prev=None):
    """Сокровищница, утопия драконов или качалка: содержимое картинками."""
    bank = dict(obj.get("bank") or {})
    if bank.get("level") is None and prev is not None:
        bank["level"] = (prev.get("bank") or {}).get("level")
    icon = gm1anim.object_map_sprite(obj.get("def"), 1.0)
    if icon is not None:
        # клетка таблицы (196×141) с прозрачным запасом вокруг: в шапку
        # вписывается сам объект, а не пустое поле клетки
        bbox = icon.split()[3].getbbox()
        if bbox:
            icon = icon.crop(bbox)
    # без флага: сокровищницы, утопии и качалки не захватываются
    parts = []
    if bank.get("level"):
        parts.append(tr("уровень %d") % bank["level"])
    if bank.get("cleared"):
        parts.append(tr("разграблена"))
    primary, choose = booster_effect(obj)
    if choose:
        parts.append(tr("одна характеристика на выбор"))
    card = Card(WIDTH + EFFECT_CELL if sum(map(bool, primary)) == 4 else WIDTH)
    card.header(icon, object_title(obj), " · ".join(parts),
                effects=_artifact_effect_icons({"primary": primary}))
    guards = bank.get("guards") or []
    if guards:
        card.grid(_stack_items(guards), tr("охрана:"))
        if bank.get("guards_ai"):
            card.line(tr("сила %d") % bank["guards_ai"])
    # Разграбленная сокровищница награду уже не отдаст, но в сейве она ещё
    # лежит: рисуем её наградой с прозрачностью 50 %, чтобы не читалось как
    # «ещё можно взять».
    alpha = RAIDED_ALPHA if bank.get("cleared") else None
    reward = _resources_items(bank.get("resources"), alpha)
    creature = bank.get("creature_reward")
    if creature and creature.get("count"):
        cid = creature.get("creature")
        portrait = gm1anim.creature_portrait(cid, REWARD_ICON)
        if portrait is None:
            portrait = gm1anim.creature_map_icon(cid, REWARD_ICON)
        reward.append({"icon": portrait, "count": creature["count"],
                       "alpha": alpha})
    if reward:
        card.icons(reward, tr("награда:"))
    artifacts = bank.get("artifacts") or []
    if artifacts:
        card.icons([{"icon": gm1anim.artifact_icon(a.get("id"), REWARD_ICON),
                     "count": 0, "alpha": alpha} for a in artifacts],
                   tr("артефакты:"))
    skills = obj.get("skills") or []
    if skills:
        card.skills([{"icon": _skill_icon(s.get("id")),
                      "name": s.get("name") or ""} for s in skills],
                    tr("навыки:"))
    if obj.get("tree_cost"):
        card.line(tr("уровень даётся за: %s") % tr(obj["tree_cost"]), TEXT)
    return card.image(vertical_pad=card.x, fit_width=True)


def _skill_icon(sid):
    """Иконка навыка из `Secsk32` — базовая, как в окне университета."""
    sheet = popup_canvas.sheet(SECSKILL_PATH)
    return popup_canvas.icon_cell(sheet, 1 + 3 * int(sid or 0), SKILL_ICON)


_DRAW = {"town": town_image,
         "monster": lambda data, prev: monster_image(data),
         "artifact": lambda data, prev: artifact_image(data),
         "mine": mine_image,
         "dwelling": lambda data, prev: dwelling_image(data),
         "object": object_image}


def popup_image(kind, data, prev=None, *, town_screen=0):
    """Картинка попапа для вида объекта; None — если собрать не из чего."""
    builder = _DRAW.get(kind)
    if builder is None or not data:
        return None
    try:
        if kind == "town":
            image = town_image(data, prev, screen=town_screen)
        else:
            image = builder(data, prev)
    except (KeyError, TypeError, ValueError, OSError):
        return None
    if image is None:
        return None
    return image.convert("RGB")
