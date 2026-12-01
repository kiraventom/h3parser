#!/usr/bin/env python3
"""gm1gui — окно-плеер таймлапса партии HoMM3/HotA по папке с сейвами `.GM1`/`.GM2`.

Вид окна — тот же кадр, что в ролике `tools/gm1anim.py`: шапка с названием
карты, две карты уровней, справа панель с датой, счётчиками по игрокам и
тремя графиками. Кадр по-прежнему рисует `gm1anim` (Pillow), а окно, клавиши,
выбор папки и хит-карта — Qt (`PySide6`).

Что умеет:

  * пустое окно с единственной кнопкой **Import folder** — системный выбор
    папки; либо папка сразу из аргумента командной строки;
  * таймлапс стартует **на паузе** на первом дне (автозапуск — флаг `--play`);
  * день **проигрывается**, а не просто переключается: герои едут между
    точками траектории по прямой (`gm1timeline`), по очереди хода —
    красный → синий → коричневый → зелёный; значки городов, шахт и жилищ
    перекрашиваются и побеждённые герои исчезают в тот момент, когда кружок
    героя приезжает в их точку, а выбывший игрок теряет шахты и жилища
    только после потери последнего города и гибели героев;
  * **пробел** — пауза/играть, **h** / **l** — день назад/вперёд (шаг всегда
    ставит на паузу, как в плеере), **g** — первый день, **G** — последний
    (`Home` / `End` делают то же самое);
  * снизу тонкая полоса: «день N / M», прогресс партии, состояние, клавиши;
  * наведение на героя, город, шахту или жилище подсвечивает объект и
    показывает подсказку. Горячие зоны строятся из тех же данных и той же
    геометрии, что и кадр, поэтому попадание точное и масштаб не важен, —
    это заготовка под клики/выделение героев без переписывания рендера.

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

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gm1anim                                                    # noqa: E402
import gm1timeline                                                # noqa: E402

from PySide6.QtCore import (QPoint, QPointF, QRect, QRectF, QSize, Qt,
                            QThread, QTimer, Signal)
from PySide6.QtGui import (QColor, QImage, QKeySequence, QPainter, QPalette,
                           QPen, QPolygonF, QShortcut)
from PySide6.QtWidgets import (QApplication, QFileDialog, QHBoxLayout, QLabel,
                               QMainWindow, QMessageBox, QProgressBar,
                               QPushButton, QStackedWidget, QToolTip,
                               QVBoxLayout, QWidget)

BG = gm1anim.BG
PANEL_BG = gm1anim.PANEL_BG
TEXT = gm1anim.TEXT
DIM = gm1anim.DIM_TEXT

BAR_H = 28
HINTS = ("пробел — пауза · h / l — день назад / вперёд · "
         "g / G — первый / последний день · b — уровни")

# Сколько кадров в секунду перерисовывать и с какой скоростью едут герои.
# `--fps` теперь именно кадры: день состоит из шагов, а не из одного кадра.
ANIM_FPS = 25
DAY_SPEED = gm1timeline.SPEED_DEFAULT      # клеток в секунду
DAY_HOLD = gm1timeline.HOLD_SEC            # пауза на итоговом кадре дня


def hints_text(show=("artifacts", "monsters")):
    """Подсказка внизу + состояние слоёв (a — артефакты, m — монстры)."""
    show = set(show or ())
    return (HINTS + " · a — артефакты: %s · m — монстры: %s"
            % ("вкл" if "artifacts" in show else "выкл",
               "вкл" if "monsters" in show else "выкл"))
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


def owner_name(owner):
    return gm1anim.PLAYER_NAMES.get(owner, "нейтральный")


def stacks_text(stacks):
    """[{'name','count'}] -> '64 Nymph, 9 Sea Witch'; пусто — 'пусто'."""
    if not stacks:
        return "пусто"
    return ", ".join("%d %s" % (s.get("count") or 0, s.get("name"))
                     for s in stacks)


def wrapped(prefix, items, width=76):
    """Длинный список в одну строку с переносом по словам и отступом."""
    body = ", ".join(str(x) for x in items if x)
    if not body:
        return prefix + "—"
    lines = textwrap.wrap(body, width=width, initial_indent=prefix,
                          subsequent_indent=" " * len(prefix))
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 3. Кадр и хит-карта
# ---------------------------------------------------------------------------
class PlayerView(QWidget):
    """Холст: рисует кадр gm1anim, слушает клавиши, считает горячие зоны."""

    indexChanged = Signal()
    playStateChanged = Signal()
    layersChanged = Signal()

    def __init__(self, fps=ANIM_FPS, level="both", scale=None,
                 speed=DAY_SPEED, hold=DAY_HOLD, show=None, parent=None):
        super().__init__(parent)
        self.fps = max(1, int(fps))
        self.level_opt = level
        self.forced_scale = scale
        self.speed = float(speed)
        self.hold = float(hold)
        self.show = set(show if show is not None
                        else ("artifacts", "monsters"))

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
        self._hover = None
        self._hover_text = None
        # куда лёг кадр в холсте и с каким коэффициентом (окно может быть
        # меньше кадра — тогда кадр показывается уменьшенным)
        self._frame_rect = QRect(0, 0, 0, 0)
        self._factor = 1.0
        self._factor_y = 1.0

        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumSize(320, 200)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._refit_timer = QTimer(self)
        self._refit_timer.setSingleShot(True)
        self._refit_timer.setInterval(120)          # не пересобирать Anim на каждый пиксель drag
        self._refit_timer.timeout.connect(self._refit)

    # --- данные ------------------------------------------------------------
    def set_days(self, days):
        self.days = days
        self.pos = 0.0
        self.anim = None
        self._hover = None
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
                                 show=self.show)
        self._qimg = None
        self._qimg_pos = None
        self._hot = []
        self._hot_pos = None
        self._hover = None
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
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
        if factor < 1.0:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.drawImage(self._frame_rect, img)
        if self._hover is not None:
            # Подсветка рисуется в координатах кадра через трансформацию холста:
            # никаких ручных пересчётов и усечений, поэтому она всегда сидит
            # ровно на объекте (в т.ч. при уменьшенном кадре).
            painter.save()
            painter.translate(x, y)
            painter.scale(self._factor, self._factor_y)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            pen = QPen(QColor(255, 255, 255), 2)
            pen.setCosmetic(True)                 # толщина — в экранных px
            painter.setPen(pen)
            painter.setBrush(QColor(255, 255, 255, 20))   # только чтобы значок «вспыхнул», цифра остаётся читаемой
            # обводка — на 2 экранных px наружу от значка: так видно и цвет
            # владельца, и саму подсветку, а не белое кольцо поверх красного
            pad = 2.0 / max(self._factor, 0.01)
            rect = QRectF(self._hover["rect"]).adjusted(-pad, -pad, pad, pad)
            shape = self._hover.get("shape", "rect")
            if shape == "circle":
                painter.drawEllipse(rect)
            elif shape == "diamond":
                cx, cy = rect.center().x(), rect.center().y()
                r = rect.width() / 2.0
                painter.drawPolygon(QPolygonF([
                    QPointF(cx, cy - r), QPointF(cx + r, cy),
                    QPointF(cx, cy + r), QPointF(cx - r, cy)]))
            else:
                painter.drawRoundedRect(rect, 3, 3)
            painter.restore()

    # --- горячие зоны ------------------------------------------------------
    def _hotspots(self):
        """Объекты текущей сцены в координатах кадра: (rect, текст, кто).

        Берутся координаты из той же сцены, что рисует gm1anim, поэтому
        во время анимации подсветка едет вместе с кружком героя.
        """
        if self.anim is None:
            return []
        if self._hot_pos == self.pos and self._hot is not None:
            return self._hot
        day = self.anim.scene_at(self.pos)
        s = self.anim.scale
        w = self.anim.w
        hh = self.anim.header_h
        hot = []

        def cell(v):
            # ровно то же округление, что в gm1anim._draw_map: подсветка
            # должна ложиться на значок даже на дробной координате
            return int(round(v * s)) + s // 2

        def cells_rect(ox, cx, cy, half_cells):
            # ровно тот же прямоугольник, что рисует gm1anim (без своего pad):
            # подсветка должна ложиться ровно на объект
            x0 = ox + (cx - half_cells) * s
            y0 = hh + (cy - half_cells) * s
            side = (2 * half_cells + 1) * s
            return QRect(x0, y0, side, side)

        def dot_rect(ox, cx, cy, radius):
            cxx = ox + cell(cx)
            cyy = hh + cell(cy)
            return QRect(cxx - radius, cyy - radius, 2 * radius, 2 * radius)

        for li, lvl in enumerate(self.anim.shown):
            ox = li * w * s
            if "artifacts" in self.anim.show:
                for a in day["artifacts"]:
                    if a["z"] != lvl or a["x"] >= w or a["y"] >= w:
                        continue
                    hot.append({"kind": "artifact", "shape": "circle",
                                "rect": dot_rect(ox, a["x"], a["y"],
                                                 max(2, int(round(s * 0.95)))),
                                "text": "артефакт: %s" % a["name"]})
            if "monsters" in self.anim.show:
                for a in day["monsters"]:
                    if a["z"] != lvl or a["x"] >= w or a["y"] >= w:
                        continue
                    text = "монстр: %s" % a["name"]
                    if a.get("count"):
                        text += " · %d существ" % a["count"]
                    if a.get("level"):
                        text += " · уровень %d" % a["level"]
                    hot.append({"kind": "monster", "shape": "circle",
                                "rect": dot_rect(ox, a["x"], a["y"],
                                                 max(2, int(round(s * 0.95)))),
                                "text": text})
            for m in day["mines"]:
                if m["z"] != lvl or m["x"] >= w or m["y"] >= w:
                    continue
                text = ("шахта: %s · владелец: %s\nгарнизон: %s"
                        % (m.get("resource") or "?", owner_name(m["owner"]),
                           stacks_text(m.get("guards"))))
                if m.get("abandoned"):
                    text += " · заброшена"
                hot.append({"kind": "mine", "shape": "circle",
                            "rect": dot_rect(ox, m["x"], m["y"],
                                             max(2, int(round(s * 1.15)))),
                            "text": text})
            for d in day["dwellings"]:
                if d["z"] != lvl or d["x"] >= w or d["y"] >= w:
                    continue
                name = d.get("creature_name")
                level = d.get("creature_level")
                if name and level:
                    text = "жилище: %s (уровень %d) · владелец: %s" % (
                        name, level, owner_name(d["owner"]))
                elif name:
                    text = "жилище: %s · владелец: %s" % (
                        name, owner_name(d["owner"]))
                else:
                    text = "жилище · владелец: %s" % owner_name(d["owner"])
                hot.append({"kind": "dwelling", "shape": "diamond",
                            "rect": dot_rect(ox, d["x"], d["y"],
                                             max(2, int(round(s * 1.15)))),
                            "text": text})
            for t in day["towns"]:
                if t["z"] != lvl or t["x"] >= w or t["y"] >= w:
                    continue
                name = (t["name"] or "").strip()
                text = "город%s" % ((": " + name) if name else "")
                faction = gm1anim.town_faction(t.get("type"))
                if faction:
                    text += " · фракция: %s" % faction
                text += " · владелец: %s" % owner_name(t["owner"])
                if t.get("buildings_count"):
                    text += " · зданий: %d" % t["buildings_count"]
                text += "\nгарнизон: %s" % stacks_text(t.get("garrison"))
                text += "\n" + wrapped("постройки: ", t.get("buildings_names") or [])
                hot.append({"kind": "town", "shape": "rect",
                            "rect": cells_rect(ox, t["x"], t["y"], 1),
                            "text": text})
            for h in day["heroes"]:
                if h["z"] != lvl or h["x"] >= w or h["y"] >= w:
                    continue
                name = (h["name"] or "").strip() or "без имени"
                prim = h.get("prim") or [0, 0, 0, 0]
                lines = [
                    "герой %s (слот %d)" % (name, h["hero_id"]),
                    "владелец: %s · уровень %d · армия %d"
                    % (owner_name(h["owner"]), h["level"], h["army"]),
                    "статы A/D/P/K: %d/%d/%d/%d · мощь %d"
                    % (prim[0], prim[1], prim[2], prim[3], sum(prim)),
                    wrapped("армия: ", ["%d %s" % (s["count"], s["name"])
                                            for s in h.get("army_stacks") or []]),
                    "артефакты: всего %d (надето %d, в рюкзаке %d)"
                    % (h.get("artifacts_total", 0), len(h.get("artifacts") or []),
                       len(h.get("backpack") or [])),
                    wrapped("надето: ", ["%s — %s" % (a["slot_name"], a["name"])
                                             for a in h.get("artifacts") or []]),
                    wrapped("навыки: ", ["%s (%s)" % (s["name"], s["level"])
                                             for s in h.get("skills") or []]),
                    wrapped("заклинания (%d): " % len(h.get("spells") or []),
                            h.get("spells") or []),
                ]
                text = "\n".join(lines)
                hot.append({"kind": "hero", "shape": "circle",
                            "rect": dot_rect(ox, h["x"], h["y"], max(3, int(s * 1.6))),
                            "text": text})
        self._hot = hot
        self._hot_pos = self.pos
        return hot

    def _hit(self, pt):
        """Точка холста -> объект кадра (учитывая уменьшение кадра в окне)."""
        if self.anim is None:
            return None
        rect = self._frame_rect
        if not rect.contains(pt):
            return None
        factor = self._factor or 1.0
        fx = (pt.x() - rect.x()) / factor
        fy = (pt.y() - rect.y()) / factor
        point = QPoint(int(fx), int(fy))
        if not (0 <= point.x() < self.anim.width and 0 <= point.y() < self.anim.height):
            return None
        for item in reversed(self._hotspots()):         # герои поверх городов
            # допуск 2 px: прямоугольники ровно по значку, но тыкать в 6-пиксельный
            # кружок мышью иначе слишком трудно
            if item["rect"].adjusted(-2, -2, 2, 2).contains(point):
                return item
        return None

    def mouseMoveEvent(self, event):
        pt = event.position().toPoint()
        item = self._hit(pt)
        if item is not self._hover:
            self._hover = item
            self.update()
        text = item["text"] if item else None
        if text != self._hover_text:
            self._hover_text = text
            if text:
                QToolTip.showText(event.globalPosition().toPoint(), text, self)
            else:
                QToolTip.hideText()
        event.accept()

    def leaveEvent(self, event):
        self._hover = None
        self._hover_text = None
        self.update()
        super().leaveEvent(event)

    # --- проигрывание ------------------------------------------------------
    def set_index(self, idx):
        """Встать на день `idx` целиком (то же, что раньше: шаг по дням)."""
        if self.anim is None:
            return
        idx = max(0, min(len(self.days) - 1, int(idx)))
        if float(idx) != self.pos:
            self.pos = float(idx)
            self._hover = None
            self.update()
        self.indexChanged.emit()

    def seek(self, pos):
        """Встать на дробную позицию ленты (нужно тестам и будущей перемотке)."""
        if self.anim is None:
            return
        last = len(self.days) - 1
        pos = max(0.0, min(float(last), float(pos)))
        if pos != self.pos:
            self.pos = pos
            self._hover = None
            self.update()
        self.indexChanged.emit()

    def day_length(self, day_no):
        """Сколько секунд длится проигрывание дня `day_no`."""
        if self.anim is None:
            return 0.0
        return self.anim.day_seconds(day_no)

    def play(self):
        if self.anim is None or self.playing:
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
        """Включить/выключить слой карты: artifacts или monsters."""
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

        title = QLabel("Таймлапс партии HoMM3")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("color: #ebebf0; font-size: 22px;")

        subtitle = QLabel("нужна папка с сейвами .GM1/.GM2 — по файлу на день")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setWordWrap(True)
        subtitle.setStyleSheet("color: #9696a4; font-size: 13px;")

        self.button = QPushButton("Import folder")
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

        hint = QLabel("…или запусти с путём к папке: "
                      "python3 tools/gm1gui.py /путь/к/сейвам")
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


class BottomBar(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(BAR_H)
        self.setStyleSheet("background: #202026;")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 10, 0)
        layout.setSpacing(12)

        self.day = QLabel("")
        self.day.setStyleSheet("color: #ebebf0; font-size: 12px;")

        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(4)
        self.progress.setStyleSheet(
            "QProgressBar { border: none; background: #33333c;"
            " border-radius: 2px; }"
            "QProgressBar::chunk { background: #5b8dd0; border-radius: 2px; }")

        self.levels = QLabel("")
        self.levels.setStyleSheet("color: #9a9aa8; font-size: 12px;")

        self.state = QLabel("")
        self.state.setStyleSheet("color: #9a9aa8; font-size: 12px;")

        self.hints = QLabel(hints_text())
        # длинная подсказка не должна раздувать минимальную ширину окна:
        # иначе Qt растягивает окно и масштаб карты выбирается иначе
        self.hints.setWordWrap(True)
        self.hints.setStyleSheet("color: #6f6f7c; font-size: 11px;")

        layout.addWidget(self.day)
        layout.addWidget(self.progress, 1)
        layout.addWidget(self.levels)
        layout.addWidget(self.state)
        layout.addWidget(self.hints)

    def set_layers(self, show):
        """Показать в подсказке, какие слои маркеров включены."""
        self.hints.setText(hints_text(show))

    def set_state(self, idx, total, turn, playing, levels=None):
        self.day.setText("день %d / %d · ход %d" % (idx, total, turn))
        self.progress.setMaximum(max(1, total))
        self.progress.setValue(idx)
        self.state.setText("играет" if playing else "пауза")
        self.levels.setText(LEVEL_TITLES.get(levels, "") if levels else "")
        self.levels.setVisible(bool(levels))


# ---------------------------------------------------------------------------
# 5. Главное окно
# ---------------------------------------------------------------------------
class MainWindow(QMainWindow):
    def __init__(self, folder=None, fps=ANIM_FPS, level="both",
                 scale=None, play=False, speed=DAY_SPEED, hold=DAY_HOLD,
                 show=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Таймлапс HoMM3")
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
        self.bar.hide()

        self.loader = None
        self.autoplay = bool(play)
        self.empty.importRequested.connect(self.pick_folder)
        self.player.indexChanged.connect(self._sync_bar)
        self.player.playStateChanged.connect(self._sync_bar)
        self.player.layersChanged.connect(self._sync_layers)
        self.bar.set_layers(self.player.show)

        self._shortcut("Space", self.player.toggle)
        self._shortcut("H", lambda: self.player.step(-1))
        self._shortcut("L", lambda: self.player.step(1))
        self._shortcut("B", self.player.cycle_level)
        self._shortcut("A", lambda: self.player.toggle_layer("artifacts"))
        self._shortcut("M", lambda: self.player.toggle_layer("monsters"))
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
            self, "Папка с сейвами .GM1/.GM2", start,
            QFileDialog.Option.ShowDirsOnly)
        if folder:
            self.load_folder(folder)

    def load_folder(self, folder):
        folder = os.path.abspath(os.path.expanduser(folder))
        if not os.path.isdir(folder):
            self._error("Папки нет:\n%s" % folder)
            return False
        paths = list_saves(folder)
        if len(paths) < 2:
            self._error("В папке %s меньше двух сейвов .GM1/.GM2 — таймлапс "
                        "строить не из чего.\n\nБерутся только файлы по схеме "
                        "«месяц-неделя-день»: 111.GM1 (месяц 1, неделя 1, "
                        "день 1), 342.GM1, а для 10–12-го месяца — "
                        "1011.GM1; остальные имена пропускаются." % folder)
            return False

        if self.loader is not None and self.loader.isRunning():
            self.loader.cancel()
            self.loader.wait(5000)

        self.empty.set_busy("Читаю сейвы 0 / %d" % len(paths))
        self.stack.setCurrentWidget(self.empty)
        self.bar.hide()

        self.loader = Loader(folder, self)
        self.loader.progress.connect(self._on_progress)
        self.loader.loaded.connect(self._on_loaded)
        self.loader.failed.connect(self._on_failed)
        self.loader.start()
        return True

    def _on_progress(self, done, total):
        self.empty.set_busy("Читаю сейвы %d / %d" % (done, total))

    def _on_failed(self, text):
        self.empty.set_busy(None)
        self._error("Не удалось разобрать сейвы:\n\n%s" % text.strip()[-800:])

    def _on_loaded(self, days):
        self.empty.set_busy(None)
        if len(days) < 2:
            self._error("Прочитано меньше двух дней — таймлапса не будет.")
            return
        shapes = {(d["map_size"], d["levels"]) for d in days}
        if len(shapes) > 1:
            self._error("В папке сейвы с разных карт (%s) — положи сейвы "
                        "одной партии." % ", ".join(
                            "%d×%d/уровней %d" % (w, w, lv)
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
        self.setWindowTitle("Таймлапс HoMM3 — %s · %d дней" %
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
        QMessageBox.critical(self, "Таймлапс HoMM3", text)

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
        description="Плеер таймлапса партии HoMM3/HotA по папке с .GM1/.GM2")
    ap.add_argument("folder", nargs="?",
                    help="папка с сейвами .GM1/.GM2 (если не указана — пустое окно)")
    ap.add_argument("--fps", type=int, default=ANIM_FPS,
                    help="кадров в секунду при проигрывании, то есть как "
                         "часто перерисовывается кадр (по умолчанию %d)"
                         % ANIM_FPS)
    ap.add_argument("--speed", type=float, default=DAY_SPEED,
                    help="скорость героев в клетках за секунду (по умолчанию "
                         "%.0f): от неё зависит, сколько длится день" % DAY_SPEED)
    ap.add_argument("--hold", type=float, default=DAY_HOLD,
                    help="пауза на итоговом кадре дня, секунд (по умолчанию "
                         "%.2f)" % DAY_HOLD)
    ap.add_argument("--level", default="both", choices=["0", "1", "both"],
                    help="какие уровни карты показывать")
    ap.add_argument("--player", default=None, metavar="all|0..7",
                    help="оставлен для совместимости и ни на что не влияет: "
                         "тумана войны в кадре больше нет")
    ap.add_argument("--scale", type=int, default=None,
                    help="пикселей на клетку (по умолчанию — по размеру окна)")
    ap.add_argument("--play", action="store_true",
                    help="начать проигрывание сразу (по умолчанию — пауза "
                         "на первом дне)")
    ap.add_argument("--show", default="artifacts,monsters",
                    help="слои маркеров на карте через запятую: "
                         "artifacts, monsters; none — выключить оба")
    return ap


def main(argv=None):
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
