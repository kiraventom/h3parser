#!/usr/bin/env python3
"""Общая основа спрайтовых попапов: подложка «как в игре» и мелкие помощники.

Окно героя (`hero_window`) и остальные попапы (`sprite_popups`) рисуются одним
и тем же Pillow-ом и делят один набор примитивов: подпись с обводкой, пара
«старое → новое», иконка в слоте, бейдж с числом, таблица иконок. Здесь же
лежит подложка попапа — 9-slice из игровой рамки и кожаная текстура внутри.

Откуда подложка (`data/popup_ui/`, собирает шаг `popup_ui` в `gen_sprites.py`):

  * `frame.png` — `Recq320.png` с вики (страница `Extracted/UI/Back`,
    320×320): угол с золотым орнаментом на синей полосе 20×20, сама полоса
    14 px. Края у неё однородные, поэтому тянутся и тайлятся;
  * `fill.png` — `Diboxbck.png` оттуда же (256×256, кожа из диалогового окна
    игры). Проверено, что она бесшовная: разрыв на стыке 7.0 при среднем
    шаге текстуры 6.9, то есть шва не видно;
  * `popup_ui.json` — геометрия 9-slice (`corner`, `border`, `tint`).

Центр затемняется до тона рамки (`tint` ≈ 0.72): интерьер `Recq320` —
(41,21,16), у `Diboxbck` — (76,49,27), иначе светлая кожа спорит с тёмным
обрамлением.

Ничего из этого в рантайме не обязательно: если файлов нет, `background`
возвращает None, и вызывающий показывает прежнюю текстовую подсказку.
"""
import json
import os

from PIL import Image, ImageChops, ImageEnhance

import gm1anim

UI_DIR = os.path.join(gm1anim.DATA_DIR, "popup_ui")
UI_JSON = os.path.join(UI_DIR, "popup_ui.json")
FRAME_PATH = os.path.join(UI_DIR, "frame.png")
FILL_PATH = os.path.join(UI_DIR, "fill.png")

# Геометрия по умолчанию — та же, что записывает в json шаг `popup_ui`.
DEFAULT_CORNER = 20
DEFAULT_BORDER = 14
DEFAULT_TINT = 0.72

#: Сторона слота куклы/иконки в окне героя и в попапах (как в игре).
CELL = 44

TEXT = gm1anim.TEXT
DIM = gm1anim.DIM_TEXT
BADGE_BG = (26, 20, 16)
#: Углубление слота: тёмная заливка и тонкая светлая рамка.
SLOT_BG = (24, 19, 15)
SLOT_EDGE = (104, 86, 52)
#: Дифф с прошлым днём: прирост — зелёный, потеря — красный (как в игре).
ADD = (110, 230, 120)
GONE = (240, 100, 100)

_META = {}
_IMAGES = {}
_BACKGROUNDS = {}


def meta():
    """Геометрия подложки из `popup_ui.json` (по умолчанию — встроенная)."""
    if "meta" not in _META:
        data = {}
        try:
            with open(UI_JSON, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            data = {}
        _META["meta"] = {
            "corner": int(data.get("corner") or DEFAULT_CORNER),
            "border": int(data.get("border") or DEFAULT_BORDER),
            "tint": float(data.get("tint") or DEFAULT_TINT),
        }
    return _META["meta"]


def _open(path):
    """Картинка подложки (кеш на процесс); None, если файла нет."""
    if path not in _IMAGES:
        try:
            _IMAGES[path] = Image.open(path).convert("RGBA")
        except OSError:
            _IMAGES[path] = None
    return _IMAGES[path]


def frame_image():
    """Рамка попапа (320×320, из неё берётся 9-slice)."""
    return _open(FRAME_PATH)


def fill_image():
    """Кожаная текстура центра, затемнённая до тона рамки."""
    if "fill" not in _IMAGES:
        img = _open(FILL_PATH)
        if img is not None:
            tint = meta()["tint"]
            if tint < 1.0:
                img = ImageEnhance.Brightness(img).enhance(tint)
        _IMAGES["fill"] = img
    return _IMAGES["fill"]


def _tile(img, width, height):
    """Замостить прямоугольник картинкой (тайл 1:1, без масштабирования)."""
    out = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    for y in range(0, height, img.height):
        for x in range(0, width, img.width):
            out.paste(img, (x, y))
    return out


def _tile_h(img, width):
    out = Image.new("RGBA", (width, img.height), (0, 0, 0, 0))
    for x in range(0, width, img.width):
        out.paste(img, (x, 0))
    return out


def _tile_v(img, height):
    out = Image.new("RGBA", (img.width, height), (0, 0, 0, 0))
    for y in range(0, height, img.height):
        out.paste(img, (0, y))
    return out


def background(width, height):
    """Подложка попапа нужного размера (RGBA) или None, если рамки нет.

    Рисуется 9-slice'ом: кожаный центр тайлингом, четыре однородные полосы
    рамки и четыре угла с орнаментом. Результат кешируется по размеру —
    попапы одного вида имеют один и тот же размер, а мышь ходит по карте
    часто.
    """
    width, height = int(width), int(height)
    key = (width, height)
    if key in _BACKGROUNDS:
        return _BACKGROUNDS[key]
    frame = frame_image()
    fill = fill_image()
    if frame is None or fill is None or width <= 2 or height <= 2:
        _BACKGROUNDS[key] = None
        return None
    geom = meta()
    corner, border = geom["corner"], geom["border"]
    fw, fh = frame.size
    corner = min(corner, width // 2, height // 2, fw // 2, fh // 2)
    border = min(border, corner)
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    canvas.paste(_tile(fill, width - 2 * border, height - 2 * border),
                 (border, border))
    canvas.paste(_tile_h(frame.crop((corner, 0, fw - corner, border)),
                         width - 2 * corner), (corner, 0))
    canvas.paste(_tile_h(frame.crop((corner, fh - border, fw - corner, fh)),
                         width - 2 * corner), (corner, height - border))
    canvas.paste(_tile_v(frame.crop((0, corner, border, fh - corner)),
                         height - 2 * corner), (0, corner))
    canvas.paste(_tile_v(frame.crop((fw - border, corner, fw, fh - corner)),
                         height - 2 * corner), (width - border, corner))
    canvas.paste(frame.crop((0, 0, corner, corner)), (0, 0))
    canvas.paste(frame.crop((fw - corner, 0, fw, corner)), (width - corner, 0))
    canvas.paste(frame.crop((0, fh - corner, corner, fh)), (0, height - corner))
    canvas.paste(frame.crop((fw - corner, fh - corner, fw, fh)),
                 (width - corner, height - corner))
    if len(_BACKGROUNDS) > 32:
        _BACKGROUNDS.clear()
    _BACKGROUNDS[key] = canvas
    return canvas


def inner_rect(width, height):
    """Прямоугольник, свободный от рамки: (x0, y0, x1, y1)."""
    border = meta()["border"]
    return (border, border, width - border, height - border)


def recolor_blue(img):
    """Синие заливки шаблона фона -> тёмно-коричневые той же светлоты.

    В шаблонах с вики синим закрашены заглушки (фигура куклы, пустые слоты):
    в живой игре на их месте кожа. Сделано масками PIL, а не попиксельно:
    на 671×586 пиксельный цикл занимает ~190 мс, а маски — ~10 мс.
    """
    r, g, b = img.split()
    mask = ImageChops.darker(
        b.point(lambda v: 255 if v > 55 else 0),
        ImageChops.darker(
            ImageChops.subtract(b, r).point(lambda v: 255 if v > 25 else 0),
            ImageChops.subtract(b, g).point(lambda v: 255 if v > 10 else 0)))
    src = ImageChops.lighter(ImageChops.lighter(r, g), b)
    brown = Image.merge("RGB", (src.point(lambda v: min(255, int(v * 0.66))),
                                src.point(lambda v: min(255, int(v * 0.44))),
                                src.point(lambda v: min(255, int(v * 0.30)))))
    return Image.composite(brown, img, mask)


def sheet(path):
    """Таблица иконок (pskill/secskill и пр.) — один раз на процесс."""
    cache = sheet.__dict__
    if path not in cache:
        try:
            cache[path] = Image.open(path).convert("RGBA")
        except OSError:
            cache[path] = None
    return cache[path]


def icon_cell(sheet_img, index, size, count=None):
    """Клетка `index` (32×32) из таблицы иконок, вписанная в квадрат `size`."""
    if sheet_img is None or index is None or index < 0:
        return None
    cell = 32
    total = sheet_img.width // cell
    if count is not None:
        total = min(total, count)
    if index >= total:
        return None
    icon = sheet_img.crop((index * cell, 0, (index + 1) * cell, cell))
    if icon.getbbox() is None:
        return None
    return icon.resize((size, size), Image.LANCZOS)


def fit(img, box, crisp=False):
    """Вписать картинку в прямоугольник `box` с сохранением пропорций."""
    if img is None:
        return None
    max_w, max_h = box
    if img.width <= max_w and img.height <= max_h:
        return img
    k = min(max_w / float(img.width), max_h / float(img.height))
    size = (max(1, int(round(img.width * k))),
            max(1, int(round(img.height * k))))
    return img.resize(size, Image.NEAREST if crisp else Image.LANCZOS)


def text(draw, xy, value, size=13, fill=TEXT, weight="regular", anchor=None,
         stroke=2):
    """Подпись с тёмной обводкой: читается и на коже, и на золоте."""
    draw.text(xy, value, font=gm1anim._font(size, weight), fill=fill,
              anchor=anchor, stroke_width=stroke, stroke_fill=(12, 8, 6))


def diff_text(draw, right, bottom, old, new, size=12, arrow="→",
              max_width=None):
    """Пара «старое → новое»: старое зачёркнуто и тусклое, новое цветное.

    Цвет — зелёный при приросте и красный при уменьшении (в том числе при
    потере отряда: там новое число — 0).
    """
    color = ADD if new > old else GONE
    limit = (CELL - 6) if max_width is None else max_width
    font = gm1anim._font(size, "semibold")
    while size > 8:
        font = gm1anim._font(size, "semibold")
        w_old = draw.textlength(str(old), font=font)
        w_arr = draw.textlength(arrow, font=font)
        w_new = draw.textlength(str(new), font=font)
        if w_old + w_arr + w_new <= limit:
            break
        size -= 1
    font = gm1anim._font(size, "semibold")
    w_old = draw.textlength(str(old), font=font)
    w_arr = draw.textlength(arrow, font=font)
    x = right - (w_old + w_arr
                 + draw.textlength(str(new), font=font))
    y = bottom - font.size - 1
    draw.text((x, y), str(old), font=font, fill=DIM,
              stroke_width=1, stroke_fill=(12, 8, 6))
    mid = y + font.size * 0.55
    draw.line([(x, mid), (x + w_old, mid)], fill=DIM, width=1)
    draw.text((x + w_old, y), arrow, font=font, fill=color,
              stroke_width=1, stroke_fill=(12, 8, 6))
    draw.text((x + w_old + w_arr, y), str(new), font=font, fill=color,
              stroke_width=1, stroke_fill=(12, 8, 6))


def paste(canvas, icon, slot, cell=CELL):
    """Вставить иконку по центру слота (slot — левый верхний угол слота)."""
    if icon is None:
        return False
    x = slot[0] + (cell - icon.width) // 2
    y = slot[1] + (cell - icon.height) // 2
    canvas.paste(icon, (x, y), icon)
    return True


def badge(canvas, draw, xy, value, size=11):
    """Маленькая плашка с числом (число в книге заклинаний, «+N» рюкзака)."""
    font = gm1anim._font(size)
    box = draw.textbbox((0, 0), value, font=font)
    w, h = box[2] - box[0] + 4, box[3] - box[1] + 2
    draw.rectangle([xy[0], xy[1], xy[0] + w, xy[1] + h], fill=BADGE_BG,
                   outline=(120, 100, 60))
    draw.text((xy[0] + 2 - box[0], xy[1] + 1 - box[1]), value, font=font,
              fill=TEXT)


def slot(draw, xy, size):
    """Углубление под иконку: тёмная заливка и тонкая светлая рамка."""
    w, h = size if isinstance(size, tuple) else (size, size)
    x, y = xy
    draw.rectangle([x, y, x + w - 1, y + h - 1], fill=SLOT_BG,
                   outline=SLOT_EDGE)
    draw.line([(x, y), (x + w - 1, y)], fill=(58, 46, 30))
    draw.line([(x, y), (x, y + h - 1)], fill=(58, 46, 30))


def separator(draw, x0, x1, y):
    """Тонкая золотая линия между шапкой и содержимым попапа."""
    draw.line([(x0, y), (x1, y)], fill=(96, 78, 44))
    draw.line([(x0, y + 1), (x1, y + 1)], fill=(52, 40, 26))


def owner_flag(owner, size):
    """Значок флага владельца в цвете игрока (ничейный — серый).

    Берётся из той же таблицы `vwmarks`, что и значки мелкого масштаба на
    карте: там девять наборов — восемь игроков и нейтральный.
    """
    return gm1anim.vw_mark("flag", owner, size)
