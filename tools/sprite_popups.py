#!/usr/bin/env python3
"""Спрайтовые попапы объектов карты — вместо текстовых подсказок `QToolTip`.

Попап рисуется Pillow-ом, как окно героя (`hero_window`), и проверяется в
тестах без экрана. Подложка — общая с окном героя: рамка 9-slice и кожа из
`popup_canvas` (`data/popup_ui/`).

Что показывается (слова те же, что были в текстовых подсказках `gm1gui`):

  * отряд — портрет существа, число и уровень;
  * артефакт — иконка из инвентаря и имя;
  * шахта — иконка ресурса, флаг владельца, охрана портретами, «заброшена»;
  * жилище — портрет существа, уровень, запас на портрете, флаг владельца;
  * сокровищница / утопия / качалка — спрайт объекта, охрана портретами и
    «сила N», награда иконками ресурсов и существ, артефакты утопии, навыки
    университета, чем платить за уровень у древа знаний.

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
import popup_fonts
import hero_modes
import popup_canvas
from h3parser.i18n import language, tr
import town_buildings

WIDTH = 640
PAD = 16
HEADER_ICON = 104
ROW_ICON = 104
ROW_CELL = 108
ROW_H = 114
ROW_BLOCK = ROW_H + 6
REWARD_ICON = 56
REWARD_CELL = 88
RAIDED_ALPHA = 0.5
SKILL_ICON = 48
LINE_H = 32
EFFECT_ICON = 82
EFFECT_CELL = 144
COMPONENT_GAP = 32

DWELL_CELL = 100
DWELL_ICON = (96, 70)
DWELL_PORTRAIT = 80
DWELL_H = DWELL_ICON[1] + DWELL_PORTRAIT + 8
BUILD_CELL = 132
BUILD_LABEL_SIZE = 16
BUILD_LABEL_LINE = 20
TOWN_SCREENS = ("Обзор", "Гильдия магов", "Гарнизон", "Префектура")
TOWN_WIDTH = 864                  # шире прочих: восемь жилищ Factory в ряд
SECSKILL_PATH = os.path.join(gm1anim.HERO_UI_DIR, "secskill.png")

TEXT = popup_canvas.TEXT
DIM = popup_canvas.DIM
ADD = popup_canvas.ADD
GONE = popup_canvas.GONE


# ---------------------------------------------------------------------------
# Подписи: одни и те же слова, что в текстовых подсказках `gm1gui`
# ---------------------------------------------------------------------------
MINE_NAMES = {
    "wood": ("Лесопилка", "Sawmill"),
    "mercury": ("Лаборатория алхимика", "Alchemist's Lab"),
    "ore": ("Рудник", "Ore Pit"),
    "sulfur": ("Залежи серы", "Sulfur Dune"),
    "crystal": ("Пещера кристаллов", "Crystal Cavern"),
    "gem": ("Пруд драгоценных камней", "Gem Pond"),
    "gold": ("Золотая шахта", "Gold Mine"),
}


def owner_name(owner):
    """Имя владельца по номеру цвета: «красный», «нейтральный», …"""
    return tr(gm1anim.PLAYER_NAMES.get(owner, tr("нейтральный")))


def mine_title(mine):
    names = MINE_NAMES.get(mine.get("resource"))
    if names:
        return names[language() == "en"]
    return tr(mine.get("resource")) or "?"


def mine_owner_line(owner):
    if owner in gm1anim.PLAYER_NAMES:
        return owner_line(owner)
    return tr("владелец: %s") % tr("нет")


def owner_line(owner):
    return tr("владелец: %s") % owner_name(owner)


def dwelling_title(dwelling):
    if (dwelling.get("sprite") or "").lower().removesuffix(".def") == "avgelem0":
        return tr("Сопряжение стихий")
    cid = dwelling.get("creature")
    if cid is None and dwelling.get("creature_name"):
        cid = next((i for i, row in gm1anim.creature_table().items()
                    if row["name"] == dwelling["creature_name"]), None)
    if (gm1anim.creature_table().get(cid) or {}).get("upgraded"):
        cid = {123: 115, 125: 113, 127: 112, 129: 114,
               151: 157, 171: 138}.get(cid, cid - 1)
    names = gm1anim._json_table("dwelling_names.json").get(cid)
    if names:
        return names[language() == "en"]
    return tr(dwelling.get("creature_name")) or dwelling.get("sprite") or "?"


def monster_title(monster):
    return tr(monster.get("name")) or "?"


def artifact_title(artifact):
    return tr(artifact.get("name")) or "?"


def town_title(town):
    """Заголовок города: имя и фракция (как в текстовой подсказке)."""
    name = (town.get("name") or "").strip()
    faction = town.get("faction") or gm1anim.town_faction(town.get("type"))
    name, faction = tr(name), tr(faction)
    if name and faction:
        return "%s (%s)" % (name, faction)
    return name or faction or tr("город")


def object_title(obj):
    name = (obj.get("name") or obj.get("bank_type") or obj.get("name_en")
            or obj.get("def") or "?")
    return (obj.get("name_en") if language() == "en" else None) or tr(name)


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
    def header(self, icon, title, subtitle=None, flag=None, effects=(), count=None):
        """Шапка: картинка объекта в слоте, имя и вторая строка мельче."""
        self.blocks.append(("header", {"icon": icon, "title": title,
                                       "subtitle": subtitle, "flag": flag,
                                       "effects": effects, "count": count}))
        return self

    def label(self, value, color=None):
        self.blocks.append(("label", {"text": value, "color": color}))
        return self

    def line(self, value, color=None):
        self.blocks.append(("line", {"text": value, "color": color}))
        return self

    def grid(self, items, label=None, right=None):
        """Сетка портретов с числами (армия, гарнизон, охрана)."""
        self.blocks.append(("grid", {"items": items, "label": label, "right": right}))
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
        """Ряд жилищ города с приростом и количеством доступных существ."""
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
            size = 26 if kind == "label" else 24
            text = data["text"]
            return len(_wrap(draw, text, size,
                             inner)) * LINE_H + (2 if kind == "line" else 0)
        if kind == "grid":
            cols = max(1, inner // ROW_CELL)
            rows = int(math.ceil(len(data["items"]) / float(cols)))
            return (LINE_H if data["label"] else 0) + rows * ROW_BLOCK
        if kind == "icons":
            cols = max(1, inner // REWARD_CELL)
            rows = int(math.ceil(len(data["items"]) / float(cols)))
            return (LINE_H if data["label"] else 0) + rows * (REWARD_ICON + LINE_H)
        if kind == "components":
            return REWARD_ICON
        if kind == "skills":
            return (LINE_H if data["label"] else 0) + sum(
                height for height, _ in self._skill_rows(draw, data))
        if kind == "dwellings":
            return (LINE_H if data["label"] else 0) + DWELL_H
        if kind == "buildings":
            return sum(self._building_height(draw, row) for row in data["rows"])
        return 0

    def _skill_rows(self, draw, data):
        width = (self.right - self.x) // 2 - SKILL_ICON - 14
        for start in range(0, len(data["items"]), 2):
            row = [(item.get("icon"), _wrap(draw, tr(item.get("name")) or "", 24, width))
                   for item in data["items"][start:start + 2]]
            yield max(SKILL_ICON, LINE_H * max(len(lines) for _, lines in row)) + 6, row

    def _building_height(self, draw, row):
        lines = max((len(_wrap(draw, tr(slot["name"]), BUILD_LABEL_SIZE, BUILD_CELL - 4))
                     for slot in row if slot.get("built") and slot.get("name")), default=0)
        return DWELL_ICON[1] + 8 + lines * BUILD_LABEL_LINE

    def _draw_block(self, canvas, draw, block, y):
        kind, data = block
        inner = self.right - self.x
        if kind == "header":
            return self._draw_header(canvas, draw, data, y)
        if kind in ("label", "line"):
            size = 26 if kind == "label" else 24
            color = data.get("color") or (TEXT if kind == "label" else DIM)
            for part in _wrap(draw, data["text"], size, inner):
                popup_canvas.text(draw, (self.x, y), part, size=size,
                                  fill=color, stroke=1)
                y += LINE_H
            return y
        if kind == "grid":
            if data["label"]:
                popup_canvas.text(draw, (self.x, y), data["label"], size=24,
                                  fill=DIM, stroke=1)
                if data["right"]:
                    popup_canvas.text(draw, (self.right, y), data["right"], size=24,
                                      fill=DIM, anchor="ra", stroke=1)
                y += LINE_H
            cols = max(1, inner // ROW_CELL)
            for i, item in enumerate(data["items"]):
                cx = self.x + (i % cols) * ROW_CELL
                cy = y + (i // cols) * ROW_BLOCK
                self._draw_grid_item(canvas, draw, item, (cx, cy))
            rows = int(math.ceil(len(data["items"]) / float(cols)))
            return y + rows * ROW_BLOCK
        if kind == "icons":
            if data["label"]:
                popup_canvas.text(draw, (self.x, y), data["label"], size=24,
                                  fill=DIM, stroke=1)
                y += LINE_H
            cols = max(1, inner // REWARD_CELL)
            for i, item in enumerate(data["items"]):
                cx = self.x + (i % cols) * REWARD_CELL
                cy = y + (i // cols) * (REWARD_ICON + LINE_H)
                self._draw_icon_item(canvas, draw, item, (cx, cy))
            rows = int(math.ceil(len(data["items"]) / float(cols)))
            return y + rows * (REWARD_ICON + LINE_H)
        if kind == "components":
            step = REWARD_ICON + COMPONENT_GAP
            x = self.x + (inner - (len(data) * step - COMPONENT_GAP)) // 2
            for i, aid in enumerate(data):
                if i:
                    popup_canvas.text(draw, (x - COMPONENT_GAP // 2, y + REWARD_ICON // 2),
                                      "+", size=32, anchor="mm", stroke=1)
                icon = gm1anim.artifact_icon(aid, REWARD_ICON)
                if icon is not None:
                    popup_canvas.paste(canvas, icon, (x, y), cell=REWARD_ICON)
                else:
                    popup_canvas.text(draw, (x + REWARD_ICON // 2, y + REWARD_ICON // 2),
                                      str(aid), size=24, anchor="mm", stroke=1)
                x += step
            return y + REWARD_ICON
        if kind == "skills":
            if data["label"]:
                popup_canvas.text(draw, (self.x, y), data["label"], size=24,
                                  fill=DIM, stroke=1)
                y += LINE_H
            for height, row in self._skill_rows(draw, data):
                for i, (icon, lines) in enumerate(row):
                    cx = self.x + i * (inner // 2)
                    if icon is not None:
                        canvas.paste(icon, (cx, y), icon)
                    for n, line in enumerate(lines):
                        popup_canvas.text(draw, (cx + SKILL_ICON + 6, y + n * LINE_H),
                                          line, size=24, stroke=1)
                y += height
            return y
        if kind == "buildings":
            for row in data["rows"]:
                # строки стоят друг под другом слева: клетки — фиксированные
                # места построек, поэтому столбцы совпадают от строки к строке
                left = self.x
                for i, slot in enumerate(row):
                    self._draw_build_slot(canvas, draw,
                                          (left + i * BUILD_CELL, y), slot)
                y += self._building_height(draw, row)
            return y
        if kind == "dwellings":
            if data["label"]:
                popup_canvas.text(draw, (self.x, y), data["label"], size=24,
                                  fill=DIM, stroke=1)
                y += LINE_H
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
        if data.get("count") is not None:
            _portrait_count(draw, self.x + HEADER_ICON - 5, y + HEADER_ICON - 5,
                            data["count"], HEADER_ICON - 10)
        tx = self.x + HEADER_ICON + 8
        lines, size, sub = self._header_layout(draw, data)
        body = len(lines) * (size + 4) + len(sub) * LINE_H
        top = y + (2 if data["effects"] else max(2, (HEADER_ICON - body) // 2))
        for i, part in enumerate(lines):
            popup_canvas.text(draw, (tx, top + i * (size + 4)), part,
                              size=size, weight="semibold", stroke=1)
        top += len(lines) * (size + 4) + 2
        for i, part in enumerate(sub):
            popup_canvas.text(draw, (tx, top + i * LINE_H), part, size=24,
                              fill=DIM, stroke=1)
        effect_y = top + len(sub) * LINE_H
        for height, row in self._effect_rows(draw, data):
            icon_y = effect_y + (LINE_H if any(item[3] == "enemy" for item in row) else 0)
            for x, icon, labels, mark in row:
                if mark == "enemy":
                    popup_canvas.text(draw, (x + EFFECT_ICON // 2, effect_y), tr("враг"),
                                      size=24, anchor="mt", fill=GONE, stroke=1)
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
                                             icon_y + EFFECT_ICON + 4 + i * LINE_H),
                                      label, size=24, anchor="mt", fill=TEXT, stroke=1)
            effect_y += height
        flag = data.get("flag")
        if flag is not None:
            center = y + max(HEADER_ICON, effect_y - y) // 2
            canvas.paste(flag, (self.right - flag.width, center - flag.height // 2), flag)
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
                labels.extend(_wrap(draw, label, 24, cell - 5) if label else ())
                if icon is not None:
                    scale = EFFECT_ICON / max(icon.size)
                    icon = icon.resize(tuple(round(side * scale) for side in icon.size),
                                       Image.Resampling.LANCZOS)
                row.append((x + col * cell + (cell - EFFECT_ICON) // 2,
                            icon, labels, mark))
            top_pad = LINE_H if any(item[3] == "enemy" for item in row) else 0
            yield top_pad + EFFECT_ICON + 8 + LINE_H * max(len(item[2]) for item in row), row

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
        size = 30
        lines = _wrap(draw, title, size, avail, "semibold")
        sub = _wrap(draw, data.get("subtitle"), 24, avail) \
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
        right = x + ROW_ICON - 4
        bottom = y + ROW_H - 4
        if item.get("died"):
            was, count = count, 0
        if was is not None and was != count:
            popup_canvas.diff_text(draw, right, bottom, was, count, size=38,
                                   max_width=ROW_ICON - 8)
        else:
            _portrait_count(draw, right, bottom, count, ROW_ICON - 8)

    def _draw_build_slot(self, canvas, draw, xy, slot):
        """Клетка строки построек: иконка, подпись и пустой квадрат.

        Подпись есть только у построенного: у пустой клетки это место
        оставлено коже, чтобы не читалось «здание без названия».
        """
        x, y = xy
        w, h = DWELL_ICON
        x += (BUILD_CELL - w) // 2 - 1
        popup_canvas.slot(draw, (x + 1, y), (w, h))
        built = bool(slot.get("built"))
        sprite = slot.get("icon")
        if sprite is not None and built:
            self._paste_building(canvas, sprite, (x + 2, y + 1))
        elif built:
            # постройка есть, а иконки для неё в атласе нет — клетка заметно
            # светлее пустой, чтобы «построено» не читалось как «не построено»
            draw.rectangle([x + 2, y + 1, x + w - 1, y + h - 1],
                           fill=(66, 50, 32))
        name = tr(slot.get("name"))
        if built and name:
            size = BUILD_LABEL_SIZE
            lines = _wrap(draw, name, size, BUILD_CELL - 4)
            for i, part in enumerate(lines):
                popup_canvas.text(draw, (x + 1 + w // 2,
                                         y + h + 2 + i * BUILD_LABEL_LINE),
                                  part, size=size, fill=TEXT,
                                  anchor="ma", stroke=1)

    def _draw_dwelling(self, canvas, draw, item, xy):
        """Прирост поверх здания, запас поверх портрета."""
        x, y = xy
        w, h = DWELL_ICON
        popup_canvas.slot(draw, (x + 1, y), (w, h))
        sprite = item.get("icon")
        if sprite is not None and item.get("built"):
            self._paste_building(canvas, sprite, (x + 2, y + 1))
        if not item.get("built"):
            return
        growth = item.get("growth")
        if growth is not None:
            # Прирост на самой постройке
            color = ADD if item.get("booster") else TEXT
            popup_canvas.text(draw, (x + DWELL_CELL // 2, y + h - 27),
                              "+%d" % growth, size=22, fill=color,
                              weight="semibold", anchor="ma", stroke=1)
        portrait = _hire_portrait(item.get("creature"), item.get("available"))
        if portrait is not None:
            py = y + h + 1
            canvas.paste(portrait, (x + (DWELL_CELL - portrait.width) // 2,
                                    py), portrait)
        available = item.get("available")
        if available is not None:
            width = portrait.width if portrait else DWELL_PORTRAIT
            _portrait_count(draw, x + (DWELL_CELL + width) // 2 - 2,
                            y + h + DWELL_PORTRAIT - 2, available, width - 4, size=22)

    @staticmethod
    def _paste_building(canvas, sprite, xy):
        """Заполняет внутреннюю область слота видимой частью спрайта."""
        bounds = sprite.getbbox()
        if bounds:
            width, height = DWELL_ICON
            icon = sprite.crop(bounds).resize((width - 2, height - 2), Image.Resampling.LANCZOS)
            canvas.paste(icon, xy, icon)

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
            canvas.paste(icon, (x + (REWARD_CELL - icon.width) // 2,
                                y + (REWARD_ICON - icon.height) // 2), icon)
        value = item.get("count")
        if value:
            size = 22
            while size > 8 and popup_fonts.font(size).getlength(str(value)) > REWARD_CELL - 4:
                size -= 1
            popup_canvas.text(draw, (x + REWARD_CELL // 2, y + REWARD_ICON + 1),
                              str(value), size=size, anchor="ma", stroke=1,
                              fill=item.get("color") or TEXT)

    def _fit_width(self, draw):
        """Сжать карточку до самого широкого блока в пределах текущей ширины."""
        inner = self.right - self.x
        widths = []
        for kind, data in self.blocks:
            if kind == "header":
                font = popup_fonts.font(30, "semibold")
                words = data["title"].split()
                title = font.getlength(data["title"])
                if data["effects"] and len(words) > 1:
                    title = min(max(font.getlength(" ".join(words[:i])),
                                    font.getlength(" ".join(words[i:])))
                                for i in range(1, len(words)))
                subtitle = popup_fonts.font(24).getlength(data["subtitle"] or "")
                effects = EFFECT_CELL * len(data["effects"])
                widths.append(HEADER_ICON + 8 + max(title, subtitle, effects))
            elif kind in ("grid", "icons"):
                step = ROW_CELL if kind == "grid" else REWARD_CELL
                label = popup_fonts.font(24).getlength(data["label"] or "")
                if data.get("right"):
                    label += 24 + popup_fonts.font(24).getlength(data["right"])
                widths.append(max(step * len(data["items"]), label))
            elif kind == "components":
                widths.append(len(data) * (REWARD_ICON + COMPONENT_GAP) - COMPONENT_GAP)
            elif kind == "skills":
                widths.append(inner)
            else:
                widths.append(popup_fonts.font(24).getlength(data["text"]))
        self.width = math.ceil(min(inner, max(widths))) + 2 * self.x
        self.right = self.width - self.x

    def image(self, *, fit_width=False):
        """Собрать картинку попапа; None — если подложки нет."""
        vertical_pad = self.x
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


def _portrait_count(draw, right, bottom, count, width, size=38):
    value = str(count)
    while size > 8 and popup_fonts.font(size, "semibold", number=True).getlength(value) > width:
        size -= 1
    popup_canvas.text(draw, (right, bottom), value, size=size, weight="semibold",
                      number=True, anchor="rb", stroke=2)


def _wrap(draw, value, size, width, weight="regular"):
    """Разбить строку по ширине (по словам, шрифтом нужного размера).

    `weight` обязателен тому же, каким строка будет нарисована: заголовок —
    semibold, и мерять его обычным шрифтом значит ошибиться на пару букв и
    оставить одну строку вместо двух.
    """
    return popup_fonts.wrap(popup_canvas.display_text(value), size, width, weight)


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
    if monster.get("level"):
        parts.append(tr("уровень %d") % monster["level"])
    if monster.get("power"):
        parts.append(tr("мощь %d") % monster["power"])
    card = Card().header(icon, monster_title(monster), " · ".join(parts),
                         count=monster.get("count"))
    return card.image()


RESOURCE_ORDER = ("wood", "mercury", "ore", "sulfur", "crystal", "gem", "gold")
STATUS_LABELS = {"morale": "боевой дух", "luck": "удача"}
LUCK_ICONS = {
    -3: "Luck-3_HotA.gif",
    -2: "Luck-2_HotA.gif",
    -1: "Luck-1_HotA.gif",
    1: "Luck.gif",
    2: "Luck+2.gif",
    3: "Luck+3.gif",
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
        for key, label in STATUS_LABELS.items():
            value = effect.get(prefix + key)
            if value:
                yield (tr(label) + (tr(" врага") if prefix else ""), value,
                       key, bool(prefix))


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
    """Горизонтальная полоса ячеек 82×93."""
    sheet = popup_canvas.sheet(os.path.join(popup_canvas.UI_DIR, filename))
    if sheet is None:
        return None
    return sheet.crop((index * 82, 0, (index + 1) * 82, 93))


def _status_icon(key, value):
    # При бонусе за пределами шкалы спрайта число в подписи остаётся точным.
    level = max(-3, min(3, value))
    if key == "morale":
        return _effect_tile("Imrl82.png", 3 + level)
    return popup_canvas.sheet(os.path.join(popup_canvas.UI_DIR, LUCK_ICONS[level]))


def _artifact_effect_icons(effect):
    icons = []
    for index, value in enumerate(effect.get("primary", ())):
        if value:
            icon = _effect_tile("Pskill.png", index)
            icons.append((icon, tr(ARTIFACT_STATS[index]), "%+d" % value, "primary"))
    for label, value, key, enemy in _status_effects(effect):
        icon = _status_icon(key, value)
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
    return card.image(fit_width=True)


def mine_image(mine, prev=None):
    resource = mine.get("resource")
    icon = (_effect_tile("Resour82.png", RESOURCE_ORDER.index(resource))
            if resource in RESOURCE_ORDER else None)
    if icon is None:
        icon = gm1anim.resource_icon(resource, HEADER_ICON)
    flag = popup_canvas.owner_flag(mine.get("owner"), 40)
    card = Card().header(icon, mine_title(mine), flag=flag)
    guards = mine.get("guards") or []
    rows = stack_diff(guards, None if prev is None else prev.get("guards"))
    if rows:
        card.grid(_diff_stack_items(rows), tr("гарнизон:"))
    if mine.get("abandoned"):
        card.line(tr("заброшена"), GONE)
    return card.image()


def dwelling_image(dwelling):
    cid = dwelling.get("creature")
    icon = gm1anim.creature_portrait(cid, HEADER_ICON)
    if icon is None:
        icon = gm1anim.creature_map_icon(cid, HEADER_ICON)
    name = tr(dwelling.get("creature_name")) or ""
    if dwelling.get("creature_level"):
        name = " · ".join(filter(None, (name, tr("уровень %d") % dwelling["creature_level"])))
    owner = dwelling.get("owner")
    flag = popup_canvas.owner_flag(owner, 40) if owner in gm1anim.PLAYER_NAMES else None
    available = dwelling.get("available")
    card = Card().header(_hire_portrait(icon, available), dwelling_title(dwelling),
                         name, flag=flag, count=available)
    return card.image()


def _hire_portrait(portrait, available):
    """Половинная непрозрачность у полностью выкупленного отряда."""
    if portrait is None or available != 0:
        return portrait
    faded = portrait.copy()
    faded.putalpha(portrait.getchannel("A").point(lambda alpha: alpha // 2))
    return faded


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
        power = bank.get("guards_ai")
        card.grid(_stack_items(guards), tr("Охрана"),
                  tr("Сила: %d") % power if power is not None else None)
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
    return card.image(fit_width=True)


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
