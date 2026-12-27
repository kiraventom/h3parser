"""Шрифты игровых карточек. FNT не содержит таблицы соответствия Unicode."""
from functools import lru_cache
import os
from pathlib import Path
import struct
import zlib

from PIL import Image, ImageFilter

import gm1anim
from h3parser.i18n import language

FONT_ROOT = Path(__file__).resolve().parent / "fonts"


MAX_FONT = 4128 + 256 * 64 * 64


def _read_lod(directory, name):
    """Ищем одну запись в H3bitmap.lod. Читаем только каталог и нужный FNT."""
    path = next(p for p in directory.iterdir() if p.name.lower() == "h3bitmap.lod")
    with path.open("rb") as stream:
        header = stream.read(92)
        if len(header) != 92 or header[:4] != b"LOD\0":
            return b""
        count = struct.unpack_from("<I", header, 8)[0]
        if count > 100_000:
            return b""
        target = (name + ".fnt").lower().encode("ascii")
        for _ in range(count):
            entry = stream.read(32)
            if len(entry) != 32:
                break
            key, offset, size, _, packed = struct.unpack("<16sIIII", entry)
            if key.split(b"\0", 1)[0].lower() != target:
                continue
            if not 4128 <= size <= MAX_FONT or packed > MAX_FONT * 2:
                break
            stream.seek(offset)
            data = stream.read(packed or size)
            if packed:
                decoder = zlib.decompressobj()
                data = decoder.decompress(data, size + 1)
                if not decoder.eof:
                    break
            return data if len(data) == size else b""
    return b""


@lru_cache(maxsize=9)
def _load(directory, name, lod=False):
    """32 байта заголовка, 256 троек метрик, 256 смещений, растры."""
    try:
        if lod:
            data = _read_lod(directory, name)
        else:
            path = next(p for p in directory.iterdir()
                        if p.name.upper() == name + ".FNT")
            with path.open("rb") as stream:
                data = stream.read(MAX_FONT)
        if len(data) < 4128 or not 1 <= data[5] <= 64:
            return None
        height = data[5]
        glyphs = {}
        for i in range(256):
            left, width, right = struct.unpack_from("<iii", data, 32 + 12*i)
            if not width:
                continue
            offset = 4128 + struct.unpack_from("<I", data, 3104 + 4*i)[0]
            end = offset + width * height
            if (not 0 < width <= 64 or end > len(data)
                    or not -64 <= left <= 64 or not -64 <= right <= 64):
                return None
            # 1 — тень, её заменяет общая обводка карточки.
            mask = Image.frombytes("L", (width, height), data[offset:end])
            mask = mask.point([0, 0] + [255] * 254)
            advance = left + width + right
            if advance > 0 and (i == 32 or mask.getbbox()):
                glyphs[i] = left, advance, mask
        return height, glyphs
    except (OSError, StopIteration, zlib.error):
        return None


class BitmapFont:
    """Замеры и рисунок используют один шаг пера, округление в конце строки."""

    def __init__(self, face, size, fallback, encoding):
        self.height, self.glyphs = face
        self.size = size
        self.fallback = fallback
        self.encoding = encoding

    def _line(self, value):
        try:
            return [self.glyphs[i] for i in value.encode(self.encoding)]
        except (UnicodeEncodeError, KeyError):
            return None

    def _width(self, line):
        return round(sum(step for _, step, _ in line) * self.size / self.height)

    def getlength(self, value):
        line = self._line(value)
        return self._width(line) if line else self.fallback.getlength(value)

    def mask(self, value):
        line = self._line(value)
        if not line:
            return None
        pen = 0
        width = self._width(line)
        if not width:
            return None
        raw = Image.new("L", (sum(step for _, step, _ in line), self.height))
        for left, step, glyph in line:
            raw.paste(255, (pen + left, 0), glyph)
            pen += step
        if self.size == self.height:
            return raw
        return raw.resize((width, self.size), Image.Resampling.LANCZOS
                          if self.size < self.height else Image.Resampling.NEAREST)

    def getbbox(self, value):
        mask = self.mask(value)
        if mask is None:
            return self.fallback.getbbox(value)
        return mask.getbbox() or (0, 0, mask.width, 0)


def font(size, weight="regular", number=False):
    lang = os.getenv("H3_FONT_LANG") or language() or "ru"
    return _font(size, weight, number, lang, os.getenv("H3_FONT_DIR"),
                 os.getenv("H3_GAME_DIR"))


@lru_cache(maxsize=64)
def _font(size, weight, number, lang, directory, game):
    fallback = gm1anim._font(size, weight)
    english = lang == "en"
    name = "TIMES08R" if number else "BIGFONT" if size >= 15 else "SMALFONT"
    if directory:
        face = _load(Path(directory), name)
    elif game:
        face = None
        if not english:
            face = _load(Path(game) / "_HD3_Data/Common/Rus.Fonts", name)
        if not face:
            face = _load(Path(game) / "Data", name, lod=True)
            english = True
    else:
        face = _load(FONT_ROOT / ("en" if english else "ru"), name)
    if face:
        return BitmapFont(face, size, fallback, "ascii" if english else "cp1251")
    return fallback


def paint(draw, xy, value, face, fill, anchor=None, stroke=0):
    outline = (12, 8, 6)
    if isinstance(face, BitmapFont):
        mask = face.mask(value)
        if mask is not None:
            horizontal, vertical = anchor or "la"
            _, top, _, bottom = mask.getbbox() or (0, 0, mask.width, mask.height)
            x = xy[0] - {"l": 0, "m": mask.width / 2, "r": mask.width}[horizontal]
            y = xy[1] - {"a": 0, "t": top, "m": (top + bottom) / 2,
                         "s": bottom, "b": bottom}[vertical]
            x, y = round(x), round(y)
            if stroke:
                border = Image.new("L", (mask.width + 2, mask.height + 2))
                border.paste(mask, (1, 1))
                draw.bitmap((x - 1, y - 1), border.filter(ImageFilter.MaxFilter(3)),
                            fill=outline)
            draw.bitmap((x, y), mask, fill=fill)
            return
        face = face.fallback
    draw.text(xy, value, font=face, fill=fill, anchor=anchor,
              stroke_width=stroke, stroke_fill=outline)


def wrap(value, size, width, weight="regular"):
    """Перенос по словам, а для одного слишком длинного слова — по буквам."""
    face = font(size, weight)
    lines = []
    current = ""
    for word in str(value).split():
        probe = current + " " + word if current else word
        if face.getlength(probe) <= width:
            current = probe
            continue
        if current:
            lines.append(current)
        current = ""
        for char in word:
            if current and face.getlength(current + char) > width:
                lines.append(current)
                current = ""
            current += char
    if current:
        lines.append(current)
    return lines or [""]
