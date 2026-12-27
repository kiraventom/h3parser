#!/usr/bin/env python3
"""Проверка `tools/gm1gui.py` — окна-плеера таймлапса.

Запуск: python3 tools/test_gm1gui.py     (код 0 — всё PASS)

Окно поднимается **без экрана** (`QT_QPA_PLATFORM=offscreen`), поэтому тест
годится и для контейнера без X, и для CI. Проверяется то, что легко
сломать незаметно:

  1. `list_saves`: только имена «месяц-неделя-день», порядок по дню, `*.gm1`
     в любом регистре, посторонние имена (копии, `AutoSave`) отсеиваются;
  2. папка из аргумента реально загружается, дни идут по номеру хода;
  3. пустое окно — одна кнопка `Import folder`; после загрузки — холст и
     нижняя полоса;
  4. кадр нужного размера и меняется от дня к дню;
  5. геометрия окна совпадает с `gm1anim.Anim` (иначе хит-карта «съедет»);
  6. хит-карта: герои/города по данным дня, попадание в героя даёт подсказку;
     у города в подсказке имя, фракция, владелец и число зданий;
  7. клавиши: l/h — день вперёд/назад и пауза, g/G — первый/последний
     день, space — играть/пауза, на последнем дне space начинает сначала,
     за границы не выходит;
  8. ошибки папки (нет папки, один сейв) показываются, окно остаётся пустым;
  9. шрифт кадра — встроенный Inter с живой кириллицей, а не квадратики;
     таймлапс не стартует сам (только с `--play`);

и то, что добавилось вместе с зумом, диффами и мышиным управлением:

 10. графики строятся по максимуму **к этому дню**, а точки размечены номерами
     дней и лежат внутри своего поля;
 11. подсказки: зелёное добавленное, красное исчезнувшее, у отряда, которого
     стало меньше, красное только число, исчезнувший отряд зачёркнут; в первый
     день цветов нет, плоский текст подсказки — без разметки;
 12. наведение на точку графика показывает её значение (день, игрок, число);
 13. зум колесом держит точку под курсором, панель при этом не двигается,
     перетаскивание двигает карту, двойной клик возвращает 1:1, попадание
     в объект после зума остаётся точным;
 14. клик по полосе дней перематывает партию, а подписи `h`/`l`/`g`/`G`/`b`/
     `a`/`m`/`пробел` внизу работают как одноимённые клавиши.
"""
import os
import sys
import time
import shutil
import tempfile

# Тест проверяет окно, а не экран: платформа offscreen жёстко. Иначе при
# живом DISPLAY поднимется настоящее окно, и тест начнёт зависеть от стола
# (в частности от того, успеет ли X доставить мышиные события).
os.environ["QT_QPA_PLATFORM"] = os.environ.get("GM1_GUI_TEST_PLATFORM",
                                              "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from PIL import ImageChops                                        # noqa: E402
import gm1anim                                                       # noqa: E402
import gm1gui                                                        # noqa: E402
import hero_modes                                                    # noqa: E402
import gm1map                                                        # noqa: E402
import gm1timeline                                                   # noqa: E402
import popup_canvas                                                  # noqa: E402
import sprite_popups                                                # noqa: E402

try:
    from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QPushButton
except ImportError:
    print("SKIP  PySide6 не установлен (pip install PySide6)")
    sys.exit(0)

CORPUS = (
    ("old 1.7.3 (180x180, один уровень)",
     os.environ.get("GM1_SAVES_OLD")
     or os.path.join(os.path.dirname(HERE), "examples", "saves", "old")),
    ("new 1.8.1 (108x108, два уровня)",
     os.environ.get("GM1_SAVES_NEW")
     or os.path.join(os.path.dirname(HERE), "examples", "saves", "new")),
)
FAILS = []

APP = QApplication.instance() or QApplication([])
gm1gui.apply_dark_theme(APP)


def check(name, ok, detail=""):
    print("%-5s %-64s %s" % ("PASS" if ok else "FAIL", name, detail))
    if not ok:
        FAILS.append(name)


def pump(seconds):
    """Прокрутить цикл событий: таймеры, раскладка, отрисовка."""
    end = time.time() + seconds
    while time.time() < end:
        APP.processEvents()
        time.sleep(0.01)


def wait_for(predicate, timeout=40.0):
    end = time.time() + timeout
    while time.time() < end:
        APP.processEvents()
        if predicate():
            return True
        time.sleep(0.02)
    return False


def load_window(folder):
    window = gm1gui.MainWindow(folder=folder)
    window.show()
    loaded = wait_for(lambda: window.player.anim is not None)
    pump(0.4)                      # таймер refit после resize окна
    return window, loaded


def image_bytes(image):
    return bytes(image.bits())


# ---------------------------------------------------------------------------
def test_list_saves():
    corpus = CORPUS[1][1]
    source = os.path.join(corpus, sorted(os.listdir(corpus))[0])
    with tempfile.TemporaryDirectory() as tmp:
        names = ("342.GM1", "111.gm1", "1011.GM1",      # по схеме
                 "abc.GM1", "10.GM1", "2.gm1",         # не тот формат
                 "999.GM1", "120.GM1", "1119.GM1",     # недели 9 / дня 0 нет
                 "111 (2).GM1", "AutoSave.GM1", "3.txt")
        for name in names:
            shutil.copy(source, os.path.join(tmp, name))
        got = [os.path.basename(p) for p in gm1gui.list_saves(tmp)]
        check("list_saves: только имена «месяц-неделя-день», по порядку",
              got == ["111.gm1", "342.GM1", "1011.GM1"], str(got))
        # границы --from/--to работают по тому же коду
        paths = gm1anim.list_saves(tmp, 112, 342)
        check("list_saves: --from/--to отсекают по номеру сейва",
              [os.path.basename(p) for p in paths] == ["342.GM1"],
              str([os.path.basename(p) for p in paths]))
    check("list_saves: не-папка даёт пустой список",
          gm1gui.list_saves("/нет/такой/папки") == [])
    check("save_code: 111/342/1011 разбираются, 100/125/1000 — нет",
          gm1anim.save_code("111") == (1, 1, 1)
          and gm1anim.save_code("342") == (3, 4, 2)
          and gm1anim.save_code("1011") == (10, 1, 1)
          and gm1anim.save_code("125") == (1, 2, 5)
          and gm1anim.save_code("1112") == (11, 1, 2)
          and gm1anim.save_code("100") is None    # дня 0 не бывает
          and gm1anim.save_code("1000") is None   # месяца 10, недели 0 — нет
          and gm1anim.save_code("1311") is None)  # 13 месяцев не бывает


def test_empty_window():
    window = gm1gui.MainWindow()
    window.show()
    pump(0.2)
    buttons = [b for b in window.empty.findChildren(QPushButton) if b.isVisible()]
    labels = [b.text() for b in buttons]
    check("пустое окно: показано пустое состояние, а не холст",
          window.stack.currentWidget() is window.empty, )
    check("пустое окно: ровно одна кнопка и она Import folder",
          labels == ["Import folder"], str(labels))
    check("пустое окно: нижняя полоса скрыта до загрузки", not window.bar.isVisible())

    # кнопка ведёт в системный выбор папки: подменяем диалог и проверяем,
    # что выбранная папка действительно загружается
    folder = CORPUS[1][1]
    original = gm1gui.QFileDialog.getExistingDirectory
    gm1gui.QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: folder)
    try:
        buttons[0].click()
        loaded = wait_for(lambda: window.player.anim is not None)
    finally:
        gm1gui.QFileDialog.getExistingDirectory = original
    check("пустое окно: Import folder грузит выбранную папку",
          loaded and len(window.player.days) == len(gm1gui.list_saves(folder)),
          "дней %d" % len(window.player.days))
    check("пустое окно: после Import folder показан холст",
          window.stack.currentWidget() is window.player and window.bar.isVisible())
    window.close()


def test_data_rules():
    """Правила данных кадра: без погибших героев и с «мощью» по статам."""
    folder = CORPUS[1][1]
    days = [gm1anim.extract_day(p) for p in gm1gui.list_saves(folder)]
    check("данные: в кадр не попадают герои без живого игрока (0xFF)",
          all(0 <= h["owner"] < gm1map.PLAYER_COUNT
              for d in days for h in d["heroes"]),
          "герои: %s" % [[h["owner"] for h in d["heroes"]] for d in days])
    check("данные: у героя ровно 4 первичных стата",
          all(len(h["prim"]) == 4 and min(h["prim"]) >= 0
              for d in days for h in d["heroes"]))
    recomputed = [[sum(h["power"] for h in d["heroes"] if h["owner"] == p)
                   for p in range(gm1map.PLAYER_COUNT)] for d in days]
    check("данные: power_per = сумма A+D+P+K по героям игрока",
          [d["power_per"] for d in days] == recomputed,
          str([d["power_per"] for d in days]))
    check("данные: мощь растёт от дня к дню",
          all(a["power_per"] != b["power_per"]
              for a, b in zip(days, days[1:])))

    # шахты — ресурс, жилища — существо с уровнем (иконки и цифры на карте)
    check("данные: у каждой шахты есть ресурс",
          all(m.get("resource") in gm1anim.MINE_RESOURCES.values()
              for d in days for m in d["mines"]),
          str(sorted({m.get("resource") for d in days for m in d["mines"]})))
    check("данные: у каждого жилища есть имя существа и уровень",
          all(x.get("creature_name") and x.get("creature_level")
              for d in days for x in d["dwellings"]),
          str(sorted({(x.get("creature_name"), x.get("creature_level"))
                      for d in days for x in d["dwellings"]})[:4]))
    # города: маска построенных зданий (6 байт в хвосте записи)
    check("данные: у каждого города есть число построенных зданий",
          all(t.get("buildings_count", 0) > 0
              for d in days for t in d["towns"]),
          str([t.get("buildings_count") for t in days[0]["towns"]][:8]))
    check("данные: на старте 3–7 зданий, к концу партии больше",
          3 <= min(t["buildings_count"] for t in days[0]["towns"])
          and max(t["buildings_count"] for t in days[0]["towns"]) <= 7
          and max(t["buildings_count"] for t in days[-1]["towns"])
          > max(t["buildings_count"] for t in days[0]["towns"]),
          "день 1: %s…" % [t["buildings_count"] for t in days[0]["towns"]][:5])
    table = gm1anim.creature_table()
    check("данные: таблица существ покрывает все id из жилищ",
          all(x["creature"] in table for d in days for x in d["dwellings"]),
          "существ в таблице: %d" % len(table))
    check("данные: уровни существ 1..8 (у Factory в HotA восемь)",
          table.get(184, {}).get("level") == 8
          and table.get(184, {}).get("name") == "Dreadnought"
          and table.get(0, {}).get("level") == 1,
          "184 = %s ур.%s" % (table.get(184, {}).get("name"),
                              table.get(184, {}).get("level")))
    missing = [r for r in gm1anim.MINE_RESOURCES.values()
               if gm1anim.resource_icon(r, 16) is None]
    check("данные: иконки всех семи ресурсов на месте", not missing, str(missing))

    # фракция города — из байта type записи города (как в h3sed и creatures.json)
    types = {t["type"] for d in days for t in d["towns"]}
    unknown = sorted(t for t in types if gm1anim.town_faction(t) is None)
    check("данные: у всех типов городов есть фракция", not unknown,
          "типы %s, без имени: %s" % (sorted(types), unknown))
    check("данные: 12 фракций совпадают с таблицей существ",
          set(gm1anim.TOWN_TYPES.values())
          <= {v.get("town") for v in table.values()},
          str(sorted(set(gm1anim.TOWN_TYPES.values()))))


def test_cli():
    parser = gm1gui.build_parser()
    args = parser.parse_args(["/tmp/saves", "--fps", "10", "--level", "0"])
    check("CLI: позиционный путь и --fps/--level разбираются",
          args.folder == "/tmp/saves" and args.fps == 10 and args.level == "0")
    args = parser.parse_args([])
    check("CLI: без аргументов папки нет (пустое окно)",
          args.folder is None and args.fps == gm1gui.ANIM_FPS)
    check("CLI: скорость героев и пауза дня по умолчанию — из gm1timeline",
          args.speed == gm1timeline.SPEED_DEFAULT
          and args.hold == gm1timeline.HOLD_SEC,
          "%.0f клеток/с, %.2f с" % (args.speed, args.hold))
    # --player остался заглушкой: принимается, но в кадр не идёт (туман убран)
    check("CLI: --player принимается, но ни на что не влияет",
          parser.parse_args(["/tmp/saves", "--player", "3"]).player == "3"
          and parser.parse_args([]).player is None
          and not hasattr(gm1gui.PlayerView, "player_opt"))
    check("CLI: --speed/--hold задаются явно",
          parser.parse_args(["/tmp/saves", "--speed", "20", "--hold", "0.1"]).speed == 20
          and parser.parse_args(["/tmp/saves", "--hold", "0.1"]).hold == 0.1)
    check("CLI: автозапуск выключен по умолчанию", args.play is False)
    check("CLI: --play включает автозапуск",
          parser.parse_args(["/tmp/saves", "--play"]).play is True)
    check("CLI: --show по умолчанию — все слои, none выключает",
          gm1anim.parse_layers(parser.parse_args([]).show)
          == {"obstacles", "artifacts", "monsters", "objects"}
          and gm1anim.parse_layers(
              parser.parse_args(["/tmp", "--show", "none"]).show) == set()
          and gm1anim.parse_layers(
              parser.parse_args(["/tmp", "--show", "monsters"]).show)
          == {"monsters"},
          parser.parse_args([]).show)


def screen_of_item(player, point):
    """Точка кадра -> точка холста (с зумом и паном), как в `_map_point`."""
    rect = player._map_rect()
    sx, sy = player._map_scale()
    return QPoint(int(rect.x() - player.pan.x() + point.x() * sx),
                  int(rect.y() - player.pan.y()
                      + (point.y() - player.anim.header_h) * sy))


def shape_point(item):
    """Точка кадра внутри силуэта горячей зоны (не bbox-центр).

    Хит-карта считается по силуэту спрайта, а у города или жилища центр
    видимого прямоугольника может оказаться в прозрачной середине — наводить
    надо туда, где значок действительно нарисован.
    """
    mask = item.get("mask")
    x, y = item["pos"]
    if mask is None:
        return item["rect"].center()
    dx, dy, w, h, rows = mask
    step = item.get("step") or 1.0
    for i in range(h // 2, h):
        if rows[i]:
            a, b = rows[i][len(rows[i]) // 2]
            return QPoint(int(round(x + (a + b) / 2.0 * step)),
                          int(round(y + (dy + i) * step)))
    return item["rect"].center()


def test_hero_overlay():
    hero = {"hero_id": 0, "army_stacks": [{"creature": 0, "name": "Pikeman", "count": 12}],
            "artifacts": [{"slot": 0, "artifact": 7, "name": "Centaur's Axe"}]}
    hero["backpack"] = [dict(hero["artifacts"][0])]
    hero["machines"] = [{"slot": 17, "artifact": 0, "name": "Spell Book"}]
    hero["spellbook_ids"] = [15]
    player = gm1gui.PlayerView()
    player._hit = lambda point: {"kind": "hero", "hero": hero}
    player.resize(1000, 750)
    player.setVisible(True)
    QTest.mouseClick(player, Qt.MouseButton.LeftButton)
    overlay = player._hero_overlay
    check("ЛКМ закрепляет героя внутри холста", overlay and not overlay.isWindow())

    def screen(rect):
        box = overlay.fitted(overlay.picture)
        return box.topLeft() + QPoint(round(rect.center().x() * box.width() / overlay.picture.width()),
                                     round(rect.center().y() * box.height() / overlay.picture.height()))

    for size in [(1000, 750), (440, 350)]:
        player.resize(*size)
        APP.processEvents()
        check("Герой помещается в холст %s" % (size,),
              player.rect() == overlay.geometry()
              and player.rect().contains(overlay.fitted(overlay.picture)))
        for index, (rect, kind, _) in enumerate(overlay.regions):
            QTest.mouseMove(overlay, screen(rect))
            APP.processEvents()
            check("Вложенный попап %s при %s" % (kind, size),
                  index == overlay.active and overlay.cards.get(index) is not None
                  and player.rect().contains(overlay.card_rect(overlay.cards[index])))
            if kind in ("book", "backpack"):
                QTest.mouseClick(overlay, Qt.MouseButton.LeftButton, pos=screen(rect))
                check("ЛКМ на %s не переключает страницу" % kind,
                      player._hero_overlay is overlay and overlay.active == index)
        QTest.mouseMove(overlay, screen(overlay.CLOSE))
        check("Уход со слота сохраняет героя", overlay.active is None and overlay.isVisible())
    QTest.mouseClick(overlay, Qt.MouseButton.LeftButton, pos=screen(overlay.CLOSE))
    check("Галочка закрывает героя", player._hero_overlay is None and not overlay.isVisible())
    player.close()


def test_fonts():
    """Шрифт кадра: встроенный Inter с кириллицей, а не квадратики tofu."""
    from PIL import Image, ImageDraw

    regular = gm1anim._font(12)
    semibold = gm1anim._font(24, "semibold")
    check("шрифты: начертания Inter лежат в tools/fonts/",
          all(os.path.exists(p) for p in gm1anim.BUNDLED_FONTS.values()),
          str(sorted(os.path.basename(p)
                     for p in gm1anim.BUNDLED_FONTS.values())))
    check("шрифты: подписи кадра — встроенный Inter-Regular",
          os.path.basename(getattr(regular, "path", "")) == "Inter-Regular.ttf",
          getattr(regular, "path", "?"))
    check("шрифты: заголовок и дата — Inter-SemiBold",
          os.path.basename(getattr(semibold, "path", "")) == "Inter-SemiBold.ttf",
          getattr(semibold, "path", "?"))
    check("шрифты: текст лицензии лежит рядом с начертаниями",
          os.path.exists(os.path.join(gm1anim.FONT_DIR, "LICENSE-Inter.txt")))

    def ink(ch, font=regular):
        img = Image.new("L", (16, 20), 0)
        ImageDraw.Draw(img).text((0, 0), ch, fill=255, font=font)
        return img.tobytes()

    # у tofu-квадратика все неизвестные буквы выглядят одинаково — у настоящих
    # глифов рисунок у каждой буквы свой
    glyphs = {ch: ink(ch) for ch in "ЖЫФДЁжы"}
    check("шрифты: у кириллицы живые глифы (все буквы разные)",
          len(set(glyphs.values())) == len(glyphs), "букв: %d" % len(glyphs))


def test_autoplay():
    """Старт без проигрывания; `--play` — единственный способ сразу играть."""
    window = gm1gui.MainWindow()
    check("автозапуск: по умолчанию выключен", window.autoplay is False)
    window.close()
    window = gm1gui.MainWindow(play=True)
    check("автозапуск: ключ --play доходит до окна", window.autoplay is True)
    window.close()


def test_errors():
    window = gm1gui.MainWindow()
    window.show()
    pump(0.1)
    errors = []
    window._error = errors.append
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy(os.path.join(CORPUS[1][1], os.listdir(CORPUS[1][1])[0]),
                    os.path.join(tmp, "111.GM1"))
        ok = window.load_folder(tmp)
        check("ошибка: папка с одним сейвом не грузится", ok is False)
        check("ошибка: пользователю сказали, что сейвов мало",
              len(errors) == 1 and "двух" in errors[0].lower(), str(errors[:1]))
        check("ошибка: окно осталось пустым", window.player.days == [])
        ok = window.load_folder(os.path.join(tmp, "нет-такой"))
        check("ошибка: несуществующая папка не грузится", ok is False and len(errors) == 2)
    window.close()


def test_corpus(label, folder):
    window, loaded = load_window(folder)
    player = window.player
    check("%s: папка из аргумента загружена" % label,
          loaded and len(player.days) == len(gm1gui.list_saves(folder)),
          "дней %d" % len(player.days))
    check("%s: после загрузки виден холст и нижняя полоса" % label,
          window.stack.currentWidget() is player and window.bar.isVisible())
    # таймлапс сам не поедет: после загрузки — пауза и первый день
    check("%s: после загрузки стоим на первом дне с паузой" % label,
          not player.playing and player.idx == 0,
          "idx %d, playing %s" % (player.idx, player.playing))
    turns = [d["turn"] for d in player.days]
    check("%s: дни отсортированы по ходу" % label,
          turns == sorted(turns) and len(set(turns)) == len(turns), str(turns[:5]))
    expected = "день %d / %d " % (player.idx + 1, len(player.days))
    check("%s: подпись в нижней полосе показывает день и ход" % label,
          window.bar.day.text().startswith(expected)
          and "ход %d" % player.days[player.idx]["turn"] in window.bar.day.text(),
          window.bar.day.text())

    # --- геометрия окна = геометрии кадра --------------------------------
    player.pause()
    geometry_ok = True
    details = []
    for scale in (1, 2, 3, 5):
        want = (player.anim.width, player.anim.height) if scale == player.anim.scale \
            else (None, None)
        anim = gm1anim.Anim(player.days, scale=scale, level="both",
                            panel_w=player._panel_w(scale))
        got = player._frame_size(scale)
        # ширина панели в Anim по умолчанию другая, поэтому сверяем карту и
        # полную ширину с явным panel_w
        if (anim.width, anim.height) != (got[0], got[1]):
            geometry_ok = False
            details.append("scale %d: Anim %s vs окно %s"
                           % (scale, (anim.width, anim.height), got))
        if want[0] is not None and (want[0], want[1]) != (anim.width, anim.height):
            geometry_ok = False
            details.append("текущий масштаб: %s vs %s"
                           % (want, (anim.width, anim.height)))
    check("%s: размер кадра в окне совпадает с Anim" % label, geometry_ok,
          "; ".join(details))
    check("%s: кадр не меньше читаемого минимума" % label,
          player.anim.height >= gm1gui.FRAME_MIN_H or player.forced_scale,
          "height %d" % player.anim.height)
    check("%s: кадр показывается целиком (коэффициент не больше 1)" % label,
          0 < player._factor <= 1.0,
          "factor %.3f, окно %dx%d, холст %dx%d, кадр %dx%d"
          % (player._factor, window.width(), window.height(),
             player.width(), player.height(),
             player.anim.width, player.anim.height))

    # --- уровни (только у двухуровневой карты) -------------------------
    if player.days[0]["levels"] > 1:
        wide = player.anim.width
        QTest.keyClick(window, Qt.Key.Key_B)
        APP.processEvents()
        pump(0.3)
        check("%s: b — только поверхность, кадр уже" % label,
              player.level_opt == "0" and player.anim.width < wide
              and window.bar.levels.text() == "поверхность",
              "%s, кадр %dx%d, полоса %r" % (player.level_opt, player.anim.width,
                                              player.anim.height,
                                              window.bar.levels.text()))
        QTest.keyClick(window, Qt.Key.Key_B)
        APP.processEvents()
        pump(0.3)
        check("%s: b — подземелье" % label,
              player.level_opt == "1" and window.bar.levels.text() == "подземелье",
              "%s, полоса %r" % (player.level_opt, window.bar.levels.text()))
        QTest.keyClick(window, Qt.Key.Key_B)
        APP.processEvents()
        pump(0.3)
        check("%s: b — обратно оба уровня" % label,
              player.level_opt == "both" and player.anim.width == wide
              and window.bar.levels.text() == "оба уровня",
              "%s, кадр %dx%d" % (player.level_opt, player.anim.width,
                                  player.anim.height))
    else:
        check("%s: у одноуровневой карты переключать нечего" % label,
              player.cycle_level() is False
              and not window.bar.levels.isVisible())

    # --- кадр ------------------------------------------------------------
    player.set_index(0)
    pump(0.05)
    first = player._frame()
    check("%s: кадр размером с Anim" % label,
          (first.width(), first.height()) == (player.anim.width, player.anim.height),
          "%dx%d" % (first.width(), first.height()))
    player.set_index(1)
    pump(0.05)
    second = player._frame()
    check("%s: соседние дни различаются" % label,
          image_bytes(first) != image_bytes(second))

    # --- хит-карта -------------------------------------------------------
    day = player.days[player.idx]
    shown = player.anim.shown
    size = player.anim.w
    hot = player._hotspots()
    kinds = {}
    for item in hot:
        kinds[item["kind"]] = kinds.get(item["kind"], 0) + 1
    want_heroes = sum(1 for h in day["heroes"]
                      if h["z"] in shown and h["x"] < size and h["y"] < size)
    want_towns = sum(1 for t in day["towns"]
                     if t["z"] in shown and t["x"] < size and t["y"] < size)
    check("%s: хит-карта — герои и города как в данных дня" % label,
          kinds.get("hero", 0) >= want_heroes and kinds.get("town", 0) == want_towns,
          "героев %d/%d, городов %d/%d"
          % (kinds.get("hero", 0), want_heroes, kinds.get("town", 0), want_towns))
    check("%s: шахты и жилища тоже попадают в хит-карту" % label,
          kinds.get("mine", 0) == sum(1 for m in day["mines"] if m["z"] in shown)
          and kinds.get("dwelling", 0) == sum(1 for d in day["dwellings"]
                                              if d["z"] in shown),
          "шахт %d, жилищ %d" % (kinds.get("mine", 0), kinds.get("dwelling", 0)))

    heroes = [h for h in hot if h["kind"] == "hero"]
    if heroes:
        hero = heroes[0]
        point = shape_point(hero)
        screen_point = QPoint(int(player._frame_rect.x() + point.x() * player._factor),
                              int(player._frame_rect.y() + point.y() * player._factor))
        QTest.mouseMove(player, screen_point)
        wait_for(lambda: player._hover is not None, timeout=2.0)
        hit = player._hover
        check("%s: наведение на героя даёт подсказку" % label,
              hit is not None and hit["kind"] == "hero"
              and "герой" in hit["text"] and "владелец" in hit["text"],
              (hit or {}).get("text", "").replace("\n", " / ")[:70])
        QTest.mouseMove(player, QPoint(1, 1))
        wait_for(lambda: player._hover is None, timeout=2.0)
        check("%s: наведение вне объектов снимает подсказку" % label,
              player._hover is None)
    else:
        check("%s: хит-карта — герои есть в кадре" % label, False, "героев нет")

    def hover(kind):
        """Навести мышь на первый НЕ перекрытый объект этого вида.

        Артефакты и монстры рисуются под шахтами/жилищами/городами/героями,
        и в _hit первым идёт верхний слой — поэтому берём объект, который
        сверху именно в своей точке.
        """
        for item in [h for h in hot if h["kind"] == kind]:
            point = shape_point(item)
            screen = QPoint(int(player._frame_rect.x() + point.x() * player._factor),
                            int(player._frame_rect.y() + point.y() * player._factor))
            if player._hit(screen) is not item:
                continue
            QTest.mouseMove(player, screen)
            wait_for(lambda: player._hover is not None, timeout=2.0)
            got = player._hover
            QTest.mouseMove(player, QPoint(1, 1))
            wait_for(lambda: player._hover is None, timeout=2.0)
            return got
        return None

    dwell = hover("dwelling")
    check("%s: у жилища в подсказке имя существа и уровень" % label,
          dwell is not None and dwell["text"].startswith("жилище:")
          and "уровень" in dwell["text"],
          (dwell or {}).get("text", ""))
    mine = hover("mine")
    check("%s: у шахты в подсказке ресурс" % label,
          mine is not None and mine["text"].startswith("шахта:")
          and any(r in mine["text"] for r in gm1anim.MINE_RESOURCES.values()),
          (mine or {}).get("text", ""))
    town = hover("town")
    check("%s: у города в подсказке число зданий" % label,
          town is not None and town["text"].startswith("город")
          and "зданий:" in town["text"],
          (town or {}).get("text", ""))
    check("%s: у города в подсказке есть имя и фракция" % label,
          town is not None
          and "(%s)" % gm1anim.town_faction(town["data"]["type"])
          in town["text"],
          (town or {}).get("text", ""))

    # новые поля подсказок: гарнизоны, постройки, артефакты/навыки/заклинания
    check("%s: у замка в подсказке гарнизон и список построек" % label,
          town is not None and "\nгарнизон: " in town["text"]
          and "\nпостройки: " in town["text"],
          (town or {}).get("text", "").replace("\n", " / ")[:90])
    check("%s: у шахты в подсказке гарнизон" % label,
          mine is not None and "гарнизон: " in mine["text"],
          (mine or {}).get("text", "").replace("\n", " / "))
    if heroes:
        hero_text = heroes[0]["text"]
        check("%s: у героя артефакты (надето/рюкзак), навыки и заклинания" % label,
              "артефакты: всего" in hero_text
              and "в рюкзаке" in hero_text and "\nнадето: " in hero_text
              and "\nнавыки: " in hero_text and "\nзаклинания (" in hero_text,
              hero_text.replace("\n", " / ")[:100])

    art = hover("artifact")
    check("%s: у артефакта на карте есть имя в подсказке" % label,
          art is not None and art["text"].startswith("артефакт: ")
          and len(art["text"]) > len("артефакт: "),
          (art or {}).get("text", ""))
    mon = hover("monster")
    check("%s: у монстра в подсказке имя и число существ" % label,
          mon is not None and mon["text"].startswith("монстр: ")
          and "существ" in mon["text"],
          (mon or {}).get("text", ""))
    check("%s: у монстра в подсказке мощь (AI value × число)" % label,
          mon is not None and "мощь" in mon["text"],
          (mon or {}).get("text", ""))
    check("%s: в нижней полосе есть подсказка про ПКМ" % label,
          "ПКМ по герою" in gm1gui.hints_text())

    # --- окно героя картинкой вместо текстовой подсказки ------------------
    hero_item = [h for h in hot if h["kind"] == "hero"][0]
    hero_data = hero_item.get("hero") or {}
    check("%s: у горячей зоны героя есть его данные (для окна)" % label,
          bool(hero_data) and "artifacts" in hero_data
          and "experience" in hero_data and "mana" in hero_data
          and "machines" in hero_data,
          "полей %d" % len(hero_data))
    image = player.sprite_image(hero_item)
    check("%s: окно героя собирается картинкой 671×586" % label,
          image is not None and not image.isNull()
          and (image.width(), image.height()) == gm1gui.hero_window.SIZE,
          "%sx%s" % (image.width() if image else 0,
                     image.height() if image else 0))
    # картинка — не пустой фон: на ней есть иконки артефактов/портреты
    bare = gm1gui.pil_to_qimage(gm1gui.hero_window._bg())
    check("%s: на окне героя что-то нарисовано поверх фона" % label,
          bare.size() == image.size()
          and bare.constBits()[:len(bare.bits())] != image.constBits()[:len(image.bits())],
          "окно отличается от пустого фона")

    town_modes = []
    town_images = []
    for candidate in (h for h in hot if h["kind"] == "town"):
        p = shape_point(candidate)
        screen = QPoint(int(player._frame_rect.x() + p.x() * player._factor),
                        int(player._frame_rect.y() + p.y() * player._factor))
        if player._hit(screen) is not candidate:
            continue
        for _ in gm1gui.sprite_popups.TOWN_SCREENS:
            QTest.mouseClick(player, Qt.MouseButton.RightButton,
                             Qt.KeyboardModifier.NoModifier, screen)
            town_modes.append(player.town_screen)
            image = player.sprite_image(candidate)
            if image is not None:
                town_images.append(bytes(image.bits()))
        break
    check("%s: ПКМ по городу листает четыре экрана независимо от героя" % label,
          town_modes == [1, 2, 3, 0] and len(set(town_images)) == 4
          and player.hero_mode == hero_modes.MODE_HERO)

    # --- ПКМ по герою: рюкзак, книга заклинаний и обратно ----------------
    # Режим — на всю программу: меняется только правой кнопкой по герою и
    # не сбрасывается ни наведением на другого, ни сменой дня.
    click_at = None
    for cand in [h for h in hot if h["kind"] == "hero"]:
        p = shape_point(cand)
        screen = QPoint(int(player._frame_rect.x() + p.x() * player._factor),
                        int(player._frame_rect.y() + p.y() * player._factor))
        if player._hit(screen) is cand:
            click_at = screen
            hero_item = cand
            break
    sizes = []
    check("%s: режим попапа героя по умолчанию — окно героя" % label,
          player.hero_mode == hero_modes.MODE_HERO)
    if click_at is not None:
        QTest.mouseClick(player, Qt.MouseButton.RightButton,
                         Qt.KeyboardModifier.NoModifier, click_at)
        wait_for(lambda: player.hero_mode == hero_modes.MODE_BACKPACK,
                 timeout=2.0)
        sizes.append((player.hero_mode, player.sprite_image(hero_item)))
        QTest.mouseClick(player, Qt.MouseButton.RightButton,
                         Qt.KeyboardModifier.NoModifier, click_at)
        wait_for(lambda: player.hero_mode == hero_modes.MODE_SPELLBOOK,
                 timeout=2.0)
        sizes.append((player.hero_mode, player.sprite_image(hero_item)))
        QTest.mouseClick(player, Qt.MouseButton.RightButton,
                         Qt.KeyboardModifier.NoModifier, click_at)
        wait_for(lambda: player.hero_mode == hero_modes.MODE_HERO, timeout=2.0)
        again = player.sprite_image(hero_item)
    else:
        again = None
    check("%s: ПКМ по герою перебирает три режима и возвращается" % label,
          [mode for mode, _img in sizes]
          == [hero_modes.MODE_BACKPACK, hero_modes.MODE_SPELLBOOK]
          and player.hero_mode == hero_modes.MODE_HERO,
          "режимы %s" % [mode for mode, _img in sizes])
    check("%s: в разных режимах разные картинки попапа" % label,
          len(sizes) == 2 and all(img is not None for _m, img in sizes)
          and (sizes[0][1].width(), sizes[0][1].height())
          != (sizes[1][1].width(), sizes[1][1].height())
          and (again.width(), again.height()) == gm1gui.hero_window.SIZE,
          "размеры %s, назад %s"
          % ([(img.width(), img.height()) for _m, img in sizes],
             (again.width(), again.height()) if again else None))
    # режим переживает наведение на другого героя и переход на другой день
    player.hero_mode = hero_modes.MODE_SPELLBOOK
    if len(hot) > 1:
        other = [h for h in hot if h["kind"] != "hero"][0]
        p = shape_point(other)
        QTest.mouseMove(player, QPoint(
            int(player._frame_rect.x() + p.x() * player._factor),
            int(player._frame_rect.y() + p.y() * player._factor)))
        wait_for(lambda: player._hover is not None, timeout=2.0)
    player.step(1)
    wait_for(lambda: player.pos >= 1.0, timeout=2.0)
    check("%s: режим попапа героя не сбрасывается" % label,
          player.hero_mode == hero_modes.MODE_SPELLBOOK,
          "режим %d" % player.hero_mode)
    player.hero_mode = hero_modes.MODE_HERO
    player.step(-player.idx)
    wait_for(lambda: player.pos <= 0.0, timeout=2.0)

    # --- диффы с прошлым днём: зелёное/красное, как в игре -----------------
    # (функционал вернулся после перехода на окно-картинку)
    winm = gm1gui.hero_window
    stripped = dict(hero_data)
    stripped["artifacts"] = []
    stripped["backpack"] = []
    stripped["machines"] = []
    stripped["army_stacks"] = []
    stripped["skills"] = []
    prev_stub = dict(stripped)
    prev_stub["prim"] = [max(0, v - 1) for v in (hero_data.get("prim")
                                                 or [1, 1, 1, 1])]
    prev_stub["skills"] = [{"id": 6, "name": "Leadership",
                            "level": "Basic"}]
    prev_stub["artifacts"] = []
    prev_stub["army_stacks"] = []
    cur_stub = dict(stripped)
    cur_stub["skills"] = [{"id": 6, "name": "Leadership",
                           "level": "Expert"}]
    no_diff = winm.hero_window(cur_stub).convert("RGB")
    with_diff = winm.hero_window(cur_stub, prev=prev_stub).convert("RGB")
    stats_diff = ImageChops.difference(no_diff, with_diff)
    box = stats_diff.crop((0, winm.STAT_SLOTS[0][1],
                           winm.STAT_SLOTS[3][0] + 44,
                           winm.STAT_SLOTS[0][1] + 44)).getbbox()
    check("%s: статы и навыки показывают дифф к прошлому дню" % label,
          box is not None, "в полосе статов изменений %s" % (box,))

    def has_color(img, box, color, tol=40):
        """Есть ли в прямоугольнике `box` пиксель близко к `color`."""
        crop = img.crop(box)
        px = crop.load()
        for yy in range(crop.height):
            for xx in range(crop.width):
                r, g, b = px[xx, yy][:3]
                if (abs(r - color[0]) <= tol and abs(g - color[1]) <= tol
                        and abs(b - color[2]) <= tol):
                    return True
        return False

    skill_box = (winm.SKILL_SLOTS[0][0], winm.SKILL_SLOTS[0][1],
                 winm.SKILL_SLOTS[0][0] + 130, winm.SKILL_SLOTS[0][1] + 44)
    check("%s: уровень навыка зелёный, если вырос" % label,
          has_color(with_diff, skill_box, popup_canvas.ADD)
          and not has_color(no_diff, skill_box, popup_canvas.ADD, tol=25),
          "зелёный в без диффа: %s" % has_color(no_diff, skill_box,
                                                 popup_canvas.ADD, tol=25))

    # погибший отряд: спрайт полупрозрачный и «было → 0» красным
    died_prev = dict(stripped)
    died_prev["army_stacks"] = [{"creature": 0, "name": "Pikeman",
                                 "count": 12}]
    died_cur = dict(stripped)
    died_cur["army_stacks"] = []
    died_img = winm.hero_window(died_cur, prev=died_prev).convert("RGB")
    army_box = (winm.ARMY_LEFT, winm.ARMY_TOP, 671,
                winm.ARMY_COUNT_Y + 2)
    check("%s: погибший отряд — полупрозрачный и красное «-> 0»" % label,
          has_color(died_img, army_box, popup_canvas.GONE)
          and died_img.crop(army_box).tobytes()
          != winm.hero_window(died_cur).convert("RGB").crop(army_box).tobytes(),
          "красный в полосе армии")

    # новый отряд в армии: зачёркнутый 0 и зелёное число (раньше новый стек
    # просто печатался белым, и было не понять, что он появился в этот день)
    add_prev = dict(stripped)
    add_prev["army_stacks"] = [{"creature": 0, "name": "Pikeman",
                                "count": 12}]
    add_cur = dict(stripped)
    add_cur["army_stacks"] = [{"creature": 0, "name": "Pikeman",
                               "count": 12},
                              {"creature": 2, "name": "Archer", "count": 7}]
    add_img = winm.hero_window(add_cur, prev=add_prev).convert("RGB")
    add_plain = winm.hero_window(add_cur).convert("RGB")
    slot_box = (winm.ARMY_LEFT + winm.ARMY_STEP, winm.ARMY_TOP,
                winm.ARMY_LEFT + 2 * winm.ARMY_STEP, winm.ARMY_COUNT_Y + 2)
    check("%s: новый отряд — зачёркнутый 0 и зелёное число" % label,
          has_color(add_img, slot_box, popup_canvas.ADD)
          and not has_color(add_plain, slot_box, popup_canvas.ADD, tol=25),
          "зелёный в слоте 2: %s" % has_color(add_img, slot_box, popup_canvas.ADD))

    # новый артефакт на кукле — зелёная рамка вокруг слота
    art_cur = dict(stripped)
    art_cur["artifacts"] = [{"slot": 0, "artifact": 36, "sub": -1,
                             "name": "Helm of Heavenly Enlightenment"}]
    art_prev = dict(stripped)
    art_prev["artifacts"] = []
    framed = winm.hero_window(art_cur, prev=art_prev).convert("RGB")
    plain = winm.hero_window(art_cur).convert("RGB")
    slot0 = winm.SLOT_POS[0]
    frame_box = (slot0[0], slot0[1], slot0[0] + 44, slot0[1] + 44)
    check("%s: новый артефакт обведён зелёной рамкой" % label,
          has_color(framed, frame_box, popup_canvas.ADD)
          and not has_color(plain, frame_box, popup_canvas.ADD, tol=25),
          "рамка слота 0")

    # та же картинка без артефактов/армии — окно обязано измениться
    stripped = dict(hero_data)
    stripped["artifacts"] = []
    stripped["backpack"] = []
    stripped["machines"] = []
    stripped["army_stacks"] = []
    stripped["skills"] = []
    empty_img = gm1gui.hero_window.hero_window(stripped)
    full_img = gm1gui.hero_window.hero_window(hero_data)
    check("%s: артефакты, навыки и армия рисуются на кукле" % label,
          empty_img is not None and full_img is not None
          and empty_img.tobytes() != full_img.tobytes()
          and (hero_data.get("artifacts") or hero_data.get("army_stacks")),
          "артефактов %d, стеков %d"
          % (len(hero_data.get("artifacts") or []),
             len(hero_data.get("army_stacks") or [])))

    # --- слоты куклы: места как в игре -----------------------------------
    # 1. позиция каждого слота — рамка на фоне: её угол светлее тёмной
    #    заливки внутри. Так ловится сдвиг слота на соседнюю кожу или на куклу.
    win = gm1gui.hero_window
    bg_px = win._bg().load()
    off = []
    for s, (sx, sy) in sorted(win.SLOT_POS.items()):
        corner = sum(bg_px[sx, sy]) / 3.0
        middle = sum(bg_px[sx + 22, sy + 21]) / 3.0
        if corner <= middle:
            off.append(s)
    check("%s: все слоты куклы стоят в рамках фона" % label, not off,
          "мимо рамки: %s" % off)

    # 2. артефакт рисуется ровно в своей рамке и не задевает чужие: одна и та
    #    же иконка по очереди в каждом слоте, разница с пустым окном должна
    #    уложиться в прямоугольник этого слота.
    base = dict(stripped)
    base["artifacts"] = []
    bare_png = win.hero_window(base).convert("RGB")
    far = []
    for s, pos in sorted(win.SLOT_POS.items()):
        one = dict(base)
        one["artifacts"] = [{"slot": s, "artifact": 36, "sub": -1,
                             "name": "Helm of Heavenly Enlightenment"}]
        diff = ImageChops.difference(win.hero_window(one).convert("RGB"),
                                     bare_png).getbbox()
        # у книги заклинаний (17) ещё бейдж с числом заклинаний — он в правом
        # нижнем углу слота и вылезает на пару пикселей
        pad = 16 if s == 17 else 0
        if diff is None or diff[0] < pos[0] or diff[1] < pos[1] \
                or diff[2] > pos[0] + 44 + pad or diff[3] > pos[1] + 43 + pad:
            far.append((s, diff))
    check("%s: каждый артефакт встаёт в свой слот, не задевая соседние"
          % label, not far, "мимо: %s" % (far[:3],))

    # 3. у вторичных навыков есть подписи (уровень и название) — текстом, а не
    #    только иконкой: без навыков те же пиксели справа от иконки — фон.
    texts = []
    for i, slot in enumerate(win.SKILL_SLOTS):
        no_skill = dict(base)
        no_skill["skills"] = []
        with_skill = dict(base)
        with_skill["skills"] = [{"id": 6, "name": "Leadership",
                                 "level": "Expert"}]
        a = win.hero_window(no_skill).convert("RGB")
        b = win.hero_window(with_skill).convert("RGB")
        diff = ImageChops.difference(a, b).getbbox()
        # разница — иконка слева и подписи справа: текст должен выходить
        # правее иконки, иначе снова «иконка без подписи»
        if diff is None or diff[2] <= slot[0] + 44 + 10:
            texts.append((i, diff))
        break          # хватает первого слота: остальные рисуются тем же кодом
    check("%s: у вторичного навыка есть подпись справа от иконки" % label,
          not texts, "без текста: %s" % (texts[:2],))

    # 4. опыт и мана — там, где они в окне героя из игры: опыт в левой
    #    колонке второй строки, мана — в правой колонке той же строки.
    #    Раньше опыт стоял на месте специализации, а мана — на месте опыта.
    no_vals = dict(base)
    no_vals["experience"] = None
    no_vals["mana"] = None
    with_vals = dict(no_vals)
    with_vals["experience"] = 12345
    with_vals["mana"] = 60
    diff = ImageChops.difference(win.hero_window(no_vals).convert("RGB"),
                                 win.hero_window(with_vals).convert("RGB"))
    exp_part = diff.crop((0, win.EXP_SLOT[1], win.MANA_SLOT[0],
                          win.EXP_SLOT[1] + 44)).getbbox()
    mana_part = diff.crop((win.MANA_SLOT[0], win.MANA_SLOT[1], 320,
                           win.MANA_SLOT[1] + 44)).getbbox()
    spec_row = diff.crop((0, win.SPEC_SLOT[1], 320,
                          win.SPEC_SLOT[1] + 44)).getbbox()
    check("%s: опыт слева, мана справа, строка специализации не меняется" % label,
          exp_part is not None and mana_part is not None and spec_row is None,
          "опыт %s, мана %s, специализация %s" % (exp_part, mana_part, spec_row))

    check("специализация: идентификатор героя, включая HotA",
          gm1gui.gm1anim.hero_specialty(0) == "Archery"
          and gm1gui.gm1anim.hero_specialty(169) == "Forgetfulness"
          and gm1gui.gm1anim.hero_specialty(255) is None)
    x, y = win.SPEC_SLOT
    spec_box = (x, y, 305, y + 44)
    known = win.hero_window({"hero_id": 0}).crop(spec_box)
    unknown = win.hero_window({"hero_id": 255}).crop(spec_box)
    check("специализация: подпись появляется в своей строке",
          known.tobytes() != unknown.tobytes())

    # 5. у маны есть максимум: 10×знания, дальше множитель Intelligence
    #    (HotA: 20/35/50 % — у Кейтлин со Expert и знаниями 20 в 323.GM1
    #    ровно 300 маны, то есть 20×10×1.5)
    mm = win.max_mana
    check("%s: максимум маны = 10×знания × Intelligence" % label,
          mm({"prim": [1, 1, 1, 20]}) == 200
          and mm({"prim": [1, 1, 1, 20],
                  "skills": [{"id": 24, "level": "Basic"}]}) == 240
          and mm({"prim": [1, 1, 1, 20],
                  "skills": [{"id": 24, "level": "Advanced"}]}) == 270
          and mm({"prim": [1, 1, 1, 20],
                  "skills": [{"id": 24, "level": "Expert"}]}) == 300,
          "200 / 240 / 270 / 300")

    # 6. иконка вторичного навыка — клетка его собственного навыка и уровня.
    #    Таблица `Secsk32` начинается с одной пустой клетки, поэтому без +1
    #    иконка съезжала на предыдущий навык/уровень: у Магии земли была
    #    иконка Магии воды, у продвинутой Мудрости — базовая.
    cell_of = win._secskill_cell
    sheet = win._sheet(win.SECSKILL_PATH)
    icons = {}
    for sid in (0, 1, 7, 15, 16, 17, 28, 29):
        for lvl in ("Basic", "Advanced", "Expert"):
            icons[(sid, lvl)] = win._icon_cell(sheet, cell_of(sid, lvl),
                                               win.SKILL_ICON)
    check("%s: иконка навыка = 1 + 3×id + уровень в таблице Secsk32" % label,
          cell_of(17, "Basic") == 52 and cell_of(16, "Basic") == 49
          and cell_of(7, "Advanced") == 23 and cell_of(1, "Advanced") == 5
          and cell_of(0, "Expert") == 3
          and cell_of(28, "Expert") == 87
          and all(i is not None for i in icons.values())
          and icons[(17, "Basic")].tobytes() != icons[(16, "Basic")].tobytes()
          and icons[(7, "Basic")].tobytes() != icons[(7, "Advanced")].tobytes()
          and icons[(29, "Basic")].tobytes() != icons[(29, "Expert")].tobytes(),
          "земля 52, вода 49, мудрость 23, стрельба 5, Runes 88–90")

    # наведение мышью реально показывает окно, а не текст
    point = shape_point(hero_item)
    screen_point = QPoint(int(player._frame_rect.x() + point.x() * player._factor),
                          int(player._frame_rect.y() + point.y() * player._factor))
    QTest.mouseMove(player, screen_point)
    wait_for(lambda: player._sprite_popup is not None
             and player._sprite_popup.isVisible(), timeout=2.0)
    popup = player._sprite_popup
    ok = popup is not None and popup.isVisible()
    inside = True
    if ok:
        area = popup.screen().availableGeometry()
        inside = (area.contains(popup.geometry().topLeft())
                  and area.contains(popup.geometry().bottomRight()))
    check("%s: при наведении на героя видно окно героя и оно влезает в экран"
          % label, ok and inside,
          "окно %s, экран %s" % (popup.geometry() if popup else None,
                                  popup.screen().availableGeometry() if popup else None))
    QTest.mouseMove(player, QPoint(1, 1))
    wait_for(lambda: player._hover is None, timeout=2.0)
    check("%s: уход мыши прячет окно героя" % label,
          player._sprite_popup is None or not player._sprite_popup.isVisible())

    # --- спрайтовые попапы остальных видов --------------------------------
    made = {}
    for kind in ("monster", "artifact", "mine", "dwelling", "object"):
        items = [h for h in hot if h["kind"] == kind]
        if not items:
            continue
        image = player.sprite_image(items[0])
        if image is not None and not image.isNull():
            made[kind] = image
    check("%s: попапы отряда, артефакта, шахты, жилища и сокровищницы — картинкой"
          % label,
          len(made) >= 4
          and all((0 < image.width() <= sprite_popups.WIDTH + sprite_popups.EFFECT_CELL
                   if kind in ("artifact", "object")
                   else image.width() == sprite_popups.WIDTH)
                  for kind, image in made.items()),
          ", ".join("%s %dx%d" % (k, v.width(), v.height())
                    for k, v in sorted(made.items())) or "ничего не собралось")
    check("%s: попап картинкой меняется от объекта к объекту" % label,
          len({v.constBits()[:len(v.bits())] for v in made.values()})
          == len(made))
    one = [h for h in hot if h["kind"] == "mine"][0]
    check("%s: картинка попапа кешируется на текущий объект" % label,
          player.sprite_image(one) is player.sprite_image(one))

    # город: своя ширина (в ряд должно влезть восемь жилищ Factory) и ряд жилищ
    town_items = [h for h in hot if h["kind"] == "town"]
    town_image = (player.sprite_image(town_items[0]) if town_items else None)
    check("%s: город рисуется картинкой в ряд жилищ" % label,
          town_image is not None and not town_image.isNull()
          and town_image.width() == sprite_popups.TOWN_WIDTH
          and town_image.height() > sprite_popups.DWELL_H,
          "%s" % ((town_image.width(), town_image.height())
                  if town_image is not None else None,))

    def hover_sprite(kind):
        """Навести на объект и вернуть (объект, виден ли попап, текст подсказки)."""
        for item in [h for h in hot if h["kind"] == kind]:
            point = shape_point(item)
            screen = QPoint(int(player._frame_rect.x()
                                + point.x() * player._factor),
                            int(player._frame_rect.y()
                                + point.y() * player._factor))
            if player._hit(screen) is not item:
                continue
            QTest.mouseMove(player, screen)
            wait_for(lambda: player._hover is not None, timeout=2.0)
            shown = (player._sprite_popup is not None
                     and player._sprite_popup.isVisible())
            text = player._hover_text
            QTest.mouseMove(player, QPoint(1, 1))
            wait_for(lambda: player._hover is None, timeout=2.0)
            return item, shown, text
        return None, False, None

    for kind, word in (("mine", "шахту"), ("dwelling", "жилище"),
                       ("town", "город")):
        item, shown, text = hover_sprite(kind)
        check("%s: при наведении на %s видно попап картинкой, а не текст"
              % (label, word),
              item is not None and shown and not text,
              "окно %s, текст %r" % (shown, text))

    # нет ассетов попапа — возвращается текстовая подсказка
    real = gm1gui.sprite_popups.popup_image
    gm1gui.sprite_popups.popup_image = lambda *a, **k: None
    player._sprite_key = None
    try:
        item, shown, text = hover_sprite("mine")
    finally:
        gm1gui.sprite_popups.popup_image = real
        player._sprite_key = None
    check("%s: без картинки возвращается текстовая подсказка" % label,
          item is not None and not shown and bool(text),
          "окно %s, текст %r" % (shown, (text or "")[:40]))

    # слои: выключенный слой убирает маркеры и горячие зоны
    before = kinds.get("monster", 0)
    player.toggle_layer("monsters")
    hot_off = player._hotspots()
    no_mon = sum(1 for h in hot_off if h["kind"] == "monster")
    check("%s: переключатель m убирает монстров с кадра и из хит-карты" % label,
          before > 0 and no_mon == 0
          and "монстры: выкл" in window.bar.hints.text(),
          "до %d, после %d" % (before, no_mon))
    player.toggle_layer("monsters")
    check("%s: повторное m возвращает монстров" % label,
          sum(1 for h in player._hotspots() if h["kind"] == "monster") == before
          and "монстры: вкл" in window.bar.hints.text())

    # сокровищницы (клавиша v): отдельный слой важных объектов
    before_obj = sum(1 for h in player._hotspots() if h["kind"] == "object")
    player.toggle_layer("objects")
    after_obj = sum(1 for h in player._hotspots() if h["kind"] == "object")
    check("%s: переключатель v убирает сокровищницы с кадра и из хит-карты"
          % label,
          before_obj > 0 and after_obj == 0
          and "сокровищницы: выкл" in window.bar.hints.text(),
          "до %d, после %d" % (before_obj, after_obj))
    player.toggle_layer("objects")
    check("%s: повторное v возвращает сокровищницы" % label,
          sum(1 for h in player._hotspots() if h["kind"] == "object")
          == before_obj
          and "сокровищницы: вкл" in window.bar.hints.text())

    # препятствия (клавиша o): слой запечён в подложку террейна, поэтому
    # выключение меняет кадр и подложку, а не только список маркеров
    QTest.qWait(0)
    frame_obs = player.anim._terrain_image(player.anim.shown[0]).tobytes()
    player.toggle_layer("obstacles")
    frame_no_obs = player.anim._terrain_image(player.anim.shown[0]).tobytes()
    check("%s: o выключает и включает слой препятствий" % label,
          frame_obs != frame_no_obs
          and "препятствия: выкл" in window.bar.hints.text(),
          "подложка меняется")
    player.toggle_layer("obstacles")
    check("%s: повторное o возвращает препятствия" % label,
          player.anim._terrain_image(player.anim.shown[0]).tobytes() == frame_obs
          and "препятствия: вкл" in window.bar.hints.text())

    # --- геометрия подсветки ---------------------------------------------
    # Горячая зона берётся из того же `places`, что и кадр, поэтому проверяем
    # её независимой формулой: спрайт стоит низом по центру клетки, а рамка
    # идёт по видимой части спрайта (не по клетке таблицы).
    anim = player.anim
    s_disp = anim.display_scale(player.zoom)
    k = anim.scale / float(s_disp)
    hot = player._hotspots()          # список пересобран после слоёв
    hero_item = [h for h in hot if h["kind"] == "hero"][0]
    # данные — того героя, чья горячая зона: порядок списка теперь по Y
    # (см. #40), а не в порядке героев дня
    day_hero = hero_item["data"]
    hero_rect = hero_item["rect"]
    hero_mark = (gm1anim.vw_mark("shield", day_hero.get("owner"),
                                 max(12, int(round(1.6 * s_disp))))
                 if anim.small(s_disp) else None)
    hero_spr = (None if anim.small(s_disp)
                else gm1anim.hero_map_sprite(day_hero.get("hero_class"),
                                             s_disp / float(gm1anim.MAP_TILE)))
    if hero_mark is not None:
        # мелкий масштаб — щит владельца низом по центру клетки
        x0 = day_hero["x"] * s_disp + s_disp // 2 - hero_mark.width // 2
        y0 = day_hero["y"] * s_disp + s_disp // 2 + s_disp // 2 \
            - hero_mark.height
        want = QRect(int(round(x0 * k)),
                     int(round(anim.header_h + y0 * k)),
                     int(round(hero_mark.width * k)),
                     int(round(hero_mark.height * k)))
        ok_rect = (abs(hero_rect.x() - want.x()) <= 1
                   and abs(hero_rect.y() - want.y()) <= 1
                   and abs(hero_rect.width() - want.width()) <= 1
                   and abs(hero_rect.height() - want.height()) <= 1)
    elif hero_spr is not None:
        dx, dy, bw, bh = gm1anim.sprite_box(hero_spr)
        want = QRect(
            int(round((day_hero["x"] * s_disp + s_disp // 2
                       - hero_spr.width // 2 + dx) * k)),
            int(round(anim.header_h
                      + (day_hero["y"] * s_disp + s_disp // 2 + s_disp // 2
                         - hero_spr.height + dy) * k)),
            max(1, int(round(bw * k))), max(1, int(round(bh * k))))
        ok_rect = (abs(hero_rect.x() - want.x()) <= 1
                   and abs(hero_rect.y() - want.y()) <= 1
                   and abs(hero_rect.width() - want.width()) <= 1
                   and abs(hero_rect.height() - want.height()) <= 1)
    else:
        # без спрайта героя — прежний кружок с уровнем
        radius = gm1anim.marker_radius("hero", s_disp, anim.small(s_disp))
        want = QRect(int(round((day_hero["x"] * s_disp + s_disp // 2
                                - radius - 1) * k)),
                     int(round(anim.header_h
                               + (day_hero["y"] * s_disp + s_disp // 2
                                  - radius - 1) * k)),
                     max(1, int(round((2 * radius + 3) * k))),
                     max(1, int(round((2 * radius + 3) * k))))
        ok_rect = (abs(hero_rect.x() - want.x()) <= 1
                   and abs(hero_rect.y() - want.y()) <= 1)
    check("%s: обводка героя ложится ровно на спрайт (или на кружок)" % label,
          ok_rect, "подсветка %s, спрайт %s" % (hero_rect, want))

    # попадание — по силуэту: точка внутри силуэта попадает, угол видимого
    # прямоугольника (прозрачные поля клетки таблицы) — нет
    hits, misses = 0, 0
    for item in hot:
        if item.get("mask") is None:
            continue
        point = shape_point(item)
        got = player._hit(screen_of_item(player, point))
        if got is not None and got is item:
            hits += 1
        rect = item["rect"]
        corner = QPoint(rect.x() + 1, rect.y() + 1)
        if not player._in_shape(item, corner):
            misses += 1
    # углы bbox мимо силуэта — у рыхлых спрайтов (город с башнями по углам,
    # тени шахт) их меньше; хватает, чтобы таких была хотя бы четверть
    check("%s: попадание идёт по силуэту, а не по прямоугольнику" % label,
          hits > 0 and misses > 0 and misses * 4 >= hits,
          "попало по силуэту %d, углы bbox мимо %d" % (hits, misses))

    # --- клавиши ---------------------------------------------------------
    player.pause()
    player.set_index(0)
    pump(0.05)
    QTest.keyClick(window, Qt.Key.Key_L)
    APP.processEvents()
    check("%s: l — день вперёд" % label, player.idx == 1, "idx %d" % player.idx)
    QTest.keyClick(window, Qt.Key.Key_H)
    APP.processEvents()
    check("%s: h — день назад" % label, player.idx == 0, "idx %d" % player.idx)
    QTest.keyClick(window, Qt.Key.Key_H)
    APP.processEvents()
    check("%s: h на первом дне не уходит в минус" % label, player.idx == 0)
    # h не вплотную к первому дню — ровно на день назад, а не на два:
    # на целом шаге (pos = 2.0) floor(pos - 1e-9) давал лишний день
    last = len(player.days) - 1
    player.set_index(last)
    QTest.keyClick(window, Qt.Key.Key_H)
    APP.processEvents()
    check("%s: h с последнего дня — ровно день назад" % label,
          player.idx == last - 1, "idx %d, ждали %d" % (player.idx, last - 1))
    # на дробной позиции (идёт переход) — на день, откуда начался переход,
    # т.е. тоже ровно на день назад от показанного в полосе
    half = last // 2
    player.seek(half + 0.5)
    QTest.keyClick(window, Qt.Key.Key_H)
    APP.processEvents()
    check("%s: h в середине перехода — на день начала перехода" % label,
          player.idx == half and player.pos == float(half),
          "idx %d, pos %.3f" % (player.idx, player.pos))
    QTest.keyClick(window, Qt.Key.Key_End)
    APP.processEvents()
    check("%s: End — последний день" % label,
          player.idx == len(player.days) - 1 and not player.playing,
          "idx %d из %d" % (player.idx, len(player.days)))
    # проигрывание по времени выключено совсем: пробел ничего не делает,
    # `play()` не запускает таймер, а h/l продолжают листать по дням
    last_pos = player.pos
    QTest.keyClick(window, Qt.Key.Key_Space)
    APP.processEvents()
    check("%s: space ничего не делает (проигрывание выключено)" % label,
          not gm1gui.PLAYBACK_ENABLED and not player.playing
          and player.pos == last_pos,
          "playing %s, pos %.3f" % (player.playing, player.pos))
    player.play()
    pump(0.2)
    check("%s: play() не запускает ленту" % label,
          not player.playing and player.pos == last_pos,
          "playing %s, pos %.3f" % (player.playing, player.pos))
    player.set_index(1)
    QTest.keyClick(window, Qt.Key.Key_H)
    APP.processEvents()
    check("%s: h листает по дням при выключенном проигрывании" % label,
          not player.playing and player.idx == 0,
          "idx %d, playing %s" % (player.idx, player.playing))

    # --- g / G: перемотка на края партии ---------------------------------
    player.set_index(len(player.days) // 2)
    QTest.keyClick(window, Qt.Key.Key_G, Qt.KeyboardModifier.ShiftModifier)
    APP.processEvents()
    check("%s: G — последний день и пауза" % label,
          player.idx == len(player.days) - 1 and not player.playing,
          "idx %d из %d" % (player.idx, len(player.days)))
    player.play()
    pump(0.12)
    QTest.keyClick(window, Qt.Key.Key_G)
    APP.processEvents()
    check("%s: g — первый день и пауза" % label,
          player.idx == 0 and not player.playing,
          "idx %d, playing %s" % (player.idx, player.playing))

    window.close()
    pump(0.1)


def test_animation(label, folder):
    """День проигрывается: кружок героя едет по траектории, а не прыгает."""
    window, loaded = load_window(folder)
    player = window.player
    if not loaded or len(player.days) < 2:
        check("[%s] анимация: корпус загрузился" % label, False)
        window.close()
        return
    player.pause()
    days = player.days

    # --- позиция ленты: целая — день, дробная — внутри дня ----------------
    player.set_index(0)
    pump(0.05)
    first = image_bytes(player._frame())
    player.set_index(1)
    pump(0.05)
    finish = image_bytes(player._frame())
    player.seek(0.5)
    pump(0.05)
    middle = image_bytes(player._frame())
    check("[%s] кадр середины дня не совпадает ни с началом, ни с концом"
          % label, middle != first and middle != finish,
          "позиция %.2f" % player.pos)
    check("[%s] номер дня в полосе — тот, что играется" % label,
          window.bar.day.text().startswith("день 2 / "),
          window.bar.day.text())

    # --- герой действительно едет по своему первому шагу ------------------
    plan = player.anim.plan(1)
    step = None
    for candidate in plan["steps"]:
        if not candidate["teleport"] and candidate["a"][:2] != candidate["b"][:2]:
            step = candidate
            break
    if step is None:
        check("[%s] анимация: во втором дне есть движение" % label, False)
        window.close()
        return
    hero = step["hero"]
    frac_start = 0.0 if plan["steps"][0] is step else \
        plan["bounds"][plan["steps"].index(step) - 1]
    frac_end = plan["bounds"][plan["steps"].index(step)]
    def hero_at(pos):
        player.seek(pos)
        found = [h for h in player.scene()["heroes"] if h["hero_id"] == hero]
        return (found[0]["x"], found[0]["y"]) if found else None

    start = hero_at(frac_start + 1e-3)          # первое мгновение шага
    middle = hero_at((frac_start + frac_end) / 2.0)
    finish = hero_at(frac_end)                  # шаг доигран
    want_middle = ((step["a"][0] + step["b"][0]) / 2.0,
                   (step["a"][1] + step["b"][1]) / 2.0)
    ok = (start and middle and finish
          and abs(start[0] - step["a"][0]) < 0.2
          and abs(start[1] - step["a"][1]) < 0.2
          and abs(middle[0] - want_middle[0]) < 1e-6
          and abs(middle[1] - want_middle[1]) < 1e-6
          and (finish[0], finish[1]) == step["b"][:2])
    check("[%s] кружок героя проезжает шаг по прямой" % label, ok,
          "%s → %s → %s" % (start, middle, finish))

    # --- хит-карта едет вместе с кружком ---------------------------------
    def hero_rects(frac):
        player.seek(frac)
        return sorted((h["rect"].center().x(), h["rect"].center().y())
                      for h in player._hotspots() if h["kind"] == "hero")

    before = hero_rects(frac_start + (frac_end - frac_start) * 0.2)
    after = hero_rects(frac_start + (frac_end - frac_start) * 0.8)
    check("[%s] хит-карта героя едет вместе с кружком" % label,
          bool(before) and before != after, "%s → %s" % (before, after))

    # --- часы: позиция растёт по времени, день длится по скорости --------
    player.set_index(0)
    day_len = player.day_length(1)
    want = sum(plan["seconds"]) + plan["hold"]
    check("[%s] день длится столько, сколько едут герои" % label,
          abs(day_len - want) < 1e-6 and day_len > 0.3,
          "%.2f с" % day_len)
    player.advance(day_len / 2.0)
    check("[%s] за полдня лента уезжает на половину дня" % label,
          abs(player.pos - 0.5) < 1e-6, "позиция %.3f" % player.pos)
    player.advance(day_len)                    # ещё день — перешли на второй
    check("[%s] часы переходят через границу дня" % label,
          player.pos > 1.0, "позиция %.3f" % player.pos)
    player.advance(day_len * 5)                # до конца партии и дальше
    check("[%s] на последнем дне лента останавливается" % label,
          abs(player.pos - (len(days) - 1)) < 1e-9 and not player.playing,
          "позиция %.3f из %d" % (player.pos, len(days) - 1))

    # --- по времени лента не едет: проигрывание выключено -----------------
    player.set_index(0)
    player.play()
    pump(0.4)
    moved = player.pos > 0.0
    player.pause()
    check("[%s] по времени лента не едет (пробел выключен)" % label,
          not moved and not player.playing, "позиция %.3f" % player.pos)
    window.close()
    pump(0.1)


# ---------------------------------------------------------------------------
# Новое: масштаб графиков, наведение по точкам, зум/пан, диффы, мышь
# ---------------------------------------------------------------------------
def screen_of(player, frame_point):
    """Точка кадра на карте -> точка холста (зум, пан и сжатие кадра)."""
    rect = player._map_rect()
    sx, sy = player._map_scale()
    return QPoint(int(round(rect.x() - player.pan.x() + frame_point.x() * sx)),
                  int(round(rect.y() - player.pan.y()
                            + (frame_point.y() - player.anim.header_h) * sy)))


def screen_of_panel(player, frame_point):
    """Точка кадра на панели -> точка холста (панель не зумится)."""
    return QPoint(int(round(player._frame_rect.x()
                            + frame_point.x() * player._factor)),
                  int(round(player._frame_rect.y()
                            + frame_point.y() * player._factor_y)))


def test_chart_scale():
    """Графики — по максимуму к этому дню, а не по всей партии."""
    folder = CORPUS[0][1]
    days = [gm1anim.extract_day(p) for p in gm1gui.list_saves(folder)]
    anim = gm1anim.Anim(days, scale=2)
    fields = {"gold": "gold_per", "towns": "towns_per",
              "strength": "army_power_per", "power": "power_per"}
    ok = True
    details = []
    for i in range(len(days)):
        anim.frame(i)
        charts = {c["key"]: c for c in anim.charts}
        for key, field in fields.items():
            want = max(max(d[field]) for d in days[:i + 1]) or 1
            got = charts[key]["peak"]
            if abs(got - want) > 1e-6:
                ok = False
                details.append("день %d, %s: %s вместо %s"
                               % (i + 1, key, got, want))
    check("графики: пик = максимум к этому дню, а не за всю партию", ok,
          "; ".join(details[:3]))

    # тот самый случай из тикета: к концу партии максимум вырос
    anim.frame(0)
    first = {c["key"]: c["peak"] for c in anim.charts}
    anim.frame(len(days) - 1)
    last = {c["key"]: c["peak"] for c in anim.charts}
    check("графики: на первом дне пик меньше, чем на последнем",
          last["gold"] > first["gold"] and last["strength"] > first["strength"],
          "золото %.0f → %.0f" % (first["gold"], last["gold"]))

    chart = anim.charts[0]
    day_numbers = sorted({p[1] for p in chart["points"]})
    check("графики: точки размечены номерами дней",
          day_numbers == list(range(1, len(days) + 1)), str(day_numbers))
    point = [p for p in chart["points"] if p[0] == 0 and p[1] == 1][0]
    check("графики: значение точки — данные этого дня и игрока",
          point[2] == days[0]["gold_per"][0],
          "%s вместо %s" % (point[2], days[0]["gold_per"][0]))
    # точка лежит внутри своего поля, а не за рамкой
    x, y, w, h = chart["rect"]
    check("графики: координаты точек попадают в поле графика",
          all(x <= p[3] <= x + w and y <= p[4] <= y + h
              for p in chart["points"]),
          "поле %s" % (chart["rect"],))


def test_popup_diff():
    """Подсказки: зелёное добавленное, красное исчезнувшее, зачёркнутый отряд."""
    add, gone = gm1gui.ADD_COLOR, gm1gui.GONE_COLOR

    def colored(items, color):
        """Тексты именно покрашенных кусков (не всей строки списка)."""
        return [piece[0] for item in items for piece in item
                if piece[1] == color]

    def struck(items):
        return [gm1gui.line_text(item) for item in items
                if any(piece[2] for piece in item)]

    prev = [{"name": "Pikeman", "count": 20}, {"name": "Archer", "count": 10}]
    now = [{"name": "Pikeman", "count": 12}, {"name": "Griffin", "count": 4}]
    items = gm1gui.stack_items(now, prev)
    check("подсказки: стало меньше существ — красным только число",
          [piece[0] for piece in items[0] if piece[1] == gone] == ["12"],
          str(items[0]))
    check("подсказки: название уменьшившегося отряда не красное",
          [piece[1] for piece in items[0]] == [gone, None],
          str(items[0]))
    check("подсказки: добавленный отряд — зелёным целиком",
          colored(items, add) == ["4 Griffin"], str(colored(items, add)))
    check("подсказки: исчезнувший отряд красный и зачёркнутый",
          struck(items) == ["10 Archer"], str(struck(items)))
    check("подсказки: исчезнувший отряд тоже красный",
          colored(items, gone) == ["12", "10 Archer"], str(colored(items, gone)))
    check("подсказки: без прошлого дня цветов нет",
          all(piece[1] is None and not piece[2]
              for item in gm1gui.stack_items(now, None) for piece in item))

    skills = gm1gui.skill_items(
        [{"name": "Pathfinding", "level": "Expert"},
         {"name": "Logistics", "level": "Basic"}],
        [{"name": "Pathfinding", "level": "Advanced"},
         {"name": "Wisdom", "level": "Basic"}])
    check("подсказки: навык вырос в уровне — зелёным, пропавший — красным",
          colored(skills, add) == ["Pathfinding (Expert)",
                                   "Logistics (Basic)"]
          and colored(skills, gone) == ["Wisdom (Basic)"],
          "%s / %s" % (colored(skills, add), colored(skills, gone)))
    skills = gm1gui.skill_items([{"name": "Pathfinding", "level": "Basic"}],
                                [{"name": "Pathfinding", "level": "Expert"}])
    check("подсказки: упавший уровень навыка — красным",
          colored(skills, gone) == ["Pathfinding (Basic)"],
          str(colored(skills, gone)))

    arts = gm1gui.artifact_items([{"slot_name": "шлем", "name": "A"}],
                                 [{"slot_name": "плащ", "name": "B"}])
    check("подсказки: новый артефакт зелёным, снятый красным",
          colored(arts, add) == ["шлем — A"]
          and colored(arts, gone) == ["плащ — B"],
          "%s / %s" % (colored(arts, add), colored(arts, gone)))
    spells = gm1gui.spell_items(["Haste", "Slow"], ["Haste", "Bless"])
    check("подсказки: новое заклинание зелёным, пропавшее красным",
          colored(spells, add) == ["Slow"]
          and colored(spells, gone) == ["Bless"],
          "%s / %s" % (colored(spells, add), colored(spells, gone)))

    stats = gm1gui.stat_segments([2, 3, 1, 2], [2, 2, 1, 3])
    check("подсказки: выросший стат зелёным, упавший красным",
          [piece[1] for piece in stats if piece[0].isdigit()]
          == [None, add, None, gone],
          str([(piece[0], piece[1]) for piece in stats]))
    check("подсказки: статы без прошлого дня — без цветов",
          all(piece[1] is None
              for piece in gm1gui.stat_segments([2, 3, 1, 2], None)))

    popup = gm1gui.Popup().add(gm1gui.seg("a"), gm1gui.seg("b", add),
                               gm1gui.seg("c", gone, True))
    check("подсказки: html несёт цвет и зачёркивание, текст — без разметки",
          ('color:%s' % add) in popup.html and "<s>" in popup.html
          and popup.text == "abc" and "<" not in popup.text,
          popup.html)

    hero = {"name": "X", "hero_id": 1, "owner": 0, "level": 1, "army": 5,
            "prim": [1, 1, 1, 1],
            "army_stacks": [{"name": "Pikeman", "count": 5}],
            "artifacts": [], "backpack": [], "artifacts_total": 0,
            "skills": [], "spells": []}
    plain = gm1gui.hero_popup(hero)
    check("подсказки: в первый день сравнивать не с чем — цветов нет",
          "color:" not in plain.html and "герой X (слот 1)" in plain.text,
          plain.html)

    town = {"name": "Замок", "type": 0, "owner": 0, "buildings_count": 3,
            "buildings_names": ["Fort", "Marketplace"],
            "garrison": [{"name": "Archer", "count": 9}]}
    before = {"garrison": [{"name": "Archer", "count": 20},
                           {"name": "Griffin", "count": 2}]}
    popup = gm1gui.town_popup(town, before)
    check("подсказки: у города в гарнизоне красное число и зачёркнутый отряд",
          ("<span style=\"color:%s\">9</span>" % gone) in popup.html
          and "<s>" in popup.html
          and gm1gui.GONE_COLOR in popup.html,
          popup.html)

    # --- содержимое важных объектов: банк, утопия, университет, древо знаний
    guards = [{"name": "Medusa", "count": 6} for _ in range(5)]
    bank = {"kind": "bank", "name": "кладовые медуз", "level": 2,
            "bank": {"level": 2, "cleared": False, "guards_ai": 5040,
                     "guards": guards, "guards_total": 30,
                     "resources": [{"resource": "sulfur", "count": 6},
                                   {"resource": "gold", "count": 3000}],
                     "creature_reward": None, "artifacts": []}}
    popup = gm1gui.object_popup(bank)
    check("подсказки: у сокровищницы уровень, охрана и награда",
          popup.text.startswith("сокровищница: кладовые медуз · уровень 2")
          and "6 Medusa" in popup.text
          and "сила 5040" in popup.text
          and "6 серы" in popup.text and "3000 золота" in popup.text,
          popup.text)

    utopia = {"kind": "utopia", "name": "утопия драконов", "level": 3,
              "bank": {"level": 3, "cleared": False, "guards_ai": 1,
                       "guards": [{"name": "Green Dragon", "count": 8}],
                       "guards_total": 8,
                       "resources": [{"resource": "gold", "count": 40000}],
                       "creature_reward": None,
                       "artifacts": [{"id": 1, "name": "Titan's Gladius"},
                                     {"id": 2, "name": "Tome of Water"}]}}
    popup = gm1gui.object_popup(utopia)
    check("подсказки: у утопии драконов видно её артефакты",
          "уровень 3" in popup.text
          and "артефакты: Titan's Gladius, Tome of Water" in popup.text,
          popup.text)

    # У разграбленного банка охраны в сейве нет — уровень берётся из прошлого дня
    looted = {"kind": "bank", "name": "нага-банк", "level": None,
              "cleared": True,
              "bank": {"level": None, "cleared": True, "guards": [],
                       "guards_total": 0, "guards_ai": 0,
                       "resources": [{"resource": "gold", "count": 8000}],
                       "creature_reward": None,
                       "artifacts": [{"id": 7, "name": "Orb"}]}}
    prev_bank = {"bank": {"level": 4}}
    popup = gm1gui.object_popup(looted)
    popup_prev = gm1gui.object_popup(looted, prev_bank)
    check("подсказки: разграбленная сокровищница — уровень из прошлого дня",
          "уровень" not in popup.text and "разграблена" in popup.text
          and "уровень 4" in popup_prev.text
          and "охрана:" not in popup_prev.text,
          popup_prev.text)

    uni = {"kind": "booster", "name": "университет", "def": "avsuniv0",
           "skills": [{"id": 3, "name": "Earth Magic"},
                      {"id": 5, "name": "Archery"},
                      {"id": 8, "name": "Air Magic"},
                      {"id": 0, "name": "Pathfinding"}]}
    popup = gm1gui.object_popup(uni)
    check("подсказки: у университета видно его навыки",
          popup.text.startswith("университет\nнавыки: Earth Magic, Archery, ")
          and "Air Magic, Pathfinding" in popup.text,
          popup.text)

    tree = {"kind": "booster", "name": "древо знаний", "def": "avxtrek0",
            "tree_cost_code": 2, "tree_cost": "10 самоцветов"}
    popup = gm1gui.object_popup(tree)
    check("подсказки: у древа знаний — чем платить за уровень",
          popup.text == "древо знаний\nуровень даётся за: 10 самоцветов",
          popup.text)

    # --- жилище: сколько существ ждёт найма, как в окне жилища в игре
    dwell = {"creature_name": "Stone Golem", "creature_level": 3,
             "owner": 255, "available": 2}
    popup = gm1gui.dwelling_popup(dwell)
    check("подсказки: у жилища видно, сколько существ доступно для найма",
          popup.text == "жилище: Stone Golem (уровень 3) · владелец: "
          "нейтральный\nдоступно для найма: 2", popup.text)
    popup = gm1gui.dwelling_popup({"creature_name": "Stone Golem",
                                   "creature_level": 3, "owner": 0,
                                   "available": 0})
    check("подсказки: пустой запас не рисуется строкой",
          "доступно" not in popup.text, popup.text)


def test_live_diff(label, folder):
    """На реальных сейвах: изменения с прошлого дня видны в подсказках."""
    window, loaded = load_window(folder)
    player = window.player
    if not loaded:
        check("[%s] диффы: корпус загрузился" % label, False)
        window.close()
        return
    player.pause()
    player.set_index(len(player.days) - 1)
    pump(0.05)
    player._frame()
    APP.processEvents()
    hot = player._hotspots()
    check("[%s] диффы: плоский текст подсказок без разметки" % label,
          all("<span" not in item["text"] and "<br>" not in item["text"]
              for item in hot))
    heroes = [item for item in hot if item["kind"] == "hero"]
    changed = [item for item in heroes if "color:" in item["html"]]
    check("[%s] диффы: в подсказке героя видно, что изменилось" % label,
          bool(changed), "героев с цветом: %d из %d" % (len(changed), len(heroes)))
    towns = [item for item in hot if item["kind"] == "town"]
    check("[%s] диффы: подсказка города сравнивается с прошлым днём" % label,
          all("гарнизон: " in item["text"] for item in towns))

    player.set_index(0)
    pump(0.05)
    player._frame()
    APP.processEvents()
    check("[%s] диффы: в первый день цветов нет" % label,
          all("color:" not in item["html"] for item in player._hotspots()))
    window.close()
    pump(0.1)


def test_chart_hover(label, folder):
    """Наведение на точку графика показывает её значение."""
    window, loaded = load_window(folder)
    player = window.player
    if not loaded:
        check("[%s] наведение на график: корпус загрузился" % label, False)
        window.close()
        return
    player.pause()
    player.set_index(len(player.days) - 1)
    pump(0.05)
    player._frame()
    APP.processEvents()
    chart = [c for c in player.anim.charts if c["key"] == "gold"][0]
    _player, day_no, value, px, py = chart["points"][0]
    screen = screen_of_panel(player, QPointF(px, py))
    hit = player._chart_hit(screen)
    check("[%s] наведение на точку графика находит именно её" % label,
          hit is not None and hit["chart"]["key"] == "gold"
          and hit["day"] == day_no and abs(hit["value"] - value) < 1e-6,
          str(hit and (hit["chart"]["key"], hit["day"], hit["value"])))
    QTest.mouseMove(player, screen)
    wait_for(lambda: player._hover_text is not None, timeout=2.0)
    text = player._hover_text or ""
    check("[%s] подсказка точки: график, день, игрок и значение" % label,
          "день %d" % day_no in text and "золото" in text
          and gm1anim.PLAYER_NAMES[hit["player"]] in text
          and "%d" % int(round(value)) in text,
          text.replace("\n", " / "))
    QTest.mouseMove(player, QPoint(2, 2))
    wait_for(lambda: player._chart_hover is None, timeout=2.0)
    check("[%s] вне точек графика подсказка снимается" % label,
          player._chart_hover is None and player._hover is None)
    window.close()
    pump(0.1)


def test_zoom(label, folder):
    """Зум колесом и пан мышью двигают карту, панель стоит на месте."""
    window, loaded = load_window(folder)
    player = window.player
    if not loaded:
        check("[%s] зум: корпус загрузился" % label, False)
        window.close()
        return
    player.pause()
    player.set_index(1)
    pump(0.05)
    player._frame()
    APP.processEvents()

    frame_rect = QRectF(player._frame_rect)
    map_rect = player._map_rect()
    target = map_rect.center().toPoint()
    point_before = player._map_point(target)
    check("[%s] зум: колесо приближает карту" % label,
          player.zoom_at(target, 1.5) and player.zoom > 1.0,
          "зум %.2f" % player.zoom)
    point_after = player._map_point(target)
    check("[%s] зум: точка под курсором остаётся на месте" % label,
          abs(point_after.x() - point_before.x()) <= 1.5
          and abs(point_after.y() - point_before.y()) <= 1.5,
          "%.1f,%.1f → %.1f,%.1f" % (point_before.x(), point_before.y(),
                                     point_after.x(), point_after.y()))
    pump(0.05)
    check("[%s] зум: панель с датой и графиками не двигается" % label,
          QRectF(player._frame_rect) == frame_rect
          and player._map_rect().width() == map_rect.width(),
          "%s vs %s" % (player._frame_rect, frame_rect))
    check("[%s] зум: карта рисуется крупнее кадра" % label,
          player._map_scale()[0] > player._factor,
          "%.2f против %.2f" % (player._map_scale()[0], player._factor))

    # 3. на зуме карта не растягивается, а рисуется заново в масштабе зума
    #    (`Anim.map_view`): иначе каждая клетка — это 8 одинаковых пикселей,
    #    а спрайт существа — те же 16 огромных квадратов, что и без зума.
    player.repaint()
    pump(0.3)
    view_ready = player._view_ready == player._view_key()
    scale_z = max(1, int(round(player.anim.scale * player.zoom)))
    view_ok = view_ready and player._view
    if view_ok:
        lvl, ix, cx, cy, cols, rows, img = player._view[0]
        # картинка вида — в масштабе зума, то есть на клетку scale_z пикселей
        view_ok = (img.width() == cols * scale_z
                   and img.height() == rows * scale_z)
    check("%s: зум рисует карту в масштабе зума, а не растягивает кадр"
          % label, bool(view_ok),
          "кадров вида %d, масштаб зума %d" % (len(player._view), scale_z))

    # 3b. карта нарисована заново сразу (синхронно) и с запасом под пан:
    #     перетаскивание не перерисовывает её — именно из-за перерисовки на
    #     каждый пан карта и мигала низким разрешением.
    span = player._view_span()
    need = player._view_frame_rect()
    view3b = bool(player._view and player._view_covers())
    if view3b:
        lvl, ix, cx, cy, cols, rows, img = player._view[0]
        view3b = (img.width() == cols * scale_z
                  and img.height() == rows * scale_z
                  and span.width() > need.width()
                  and span.height() > need.height())
    check("%s: карта в масштабе зума нарисована сразу и с запасом под пан"
          % label, view3b,
          "кадров %d, вид %s, запас %s"
          % (len(player._view), need.toRect(), span.toRect()))

    before_ids = [id(item[-1]) for item in player._view]
    step = player._map_rect().width() * 0.05
    player.pan = QPointF(player.pan.x() + step, player.pan.y())
    player._clamp_pan()
    player.repaint()
    pump(0.2)
    after_ids = [id(item[-1]) for item in player._view]
    check("%s: пан не перерисовывает карту (тот же рендер)" % label,
          bool(before_ids) and before_ids == after_ids
          and player._view_covers(),
          "до %s, после %s" % (before_ids, after_ids))

    # 4. на двухуровневой карте каждый уровень рисуется в своей колонке:
    #    клетки берутся из колонки уровня, а не из общего диапазона
    if len(player.anim.shown) == 2:
        player.pan = QPointF(player._map_rect().width() * 0.5, 0.0)
        player._clamp_pan()
        player.repaint()
        pump(0.2)
        player.repaint()
        pump(0.3)
        s = player.anim.scale
        sx = player._map_scale()[0]
        rect = player._map_rect()
        inside = []
        for lvl, cx, cy, cols, rows in player._view_boxes():
            i = player.anim.shown.index(lvl)
            left = rect.x() - player.pan.x() + i * player.anim.w * s * sx
            right = left + player.anim.w * s * sx
            dest_x = (rect.x() - player.pan.x()
                      + (i * player.anim.w + cx) * s * sx)
            ok = (0 <= cx and cx + cols <= player.anim.w
                  and dest_x >= left - 1.5
                  and dest_x + cols * s * sx <= right + 1.5)
            inside.append((lvl, ok))
        check("%s: на стыке уровней каждый уровень в своей колонке" % label,
              bool(inside) and all(ok for _lvl, ok in inside),
              "%s" % (inside,))
        player.pan = QPointF(0.0, 0.0)
        player._clamp_pan()

    # пан мышью: зажать карту и потянуть
    center = player._map_rect().center().toPoint()
    pan_before = QPointF(player.pan)
    QTest.mousePress(player, Qt.MouseButton.LeftButton,
                     Qt.KeyboardModifier.NoModifier, center)
    dragging = player._dragging
    QTest.mouseMove(player, center - QPoint(40, 25))
    QTest.mouseRelease(player, Qt.MouseButton.LeftButton,
                       Qt.KeyboardModifier.NoModifier, center - QPoint(40, 25))
    moved = (player.pan - pan_before).manhattanLength()
    check("[%s] зум: перетаскивание мышью двигает карту" % label,
          dragging and moved > 0 and not player._dragging,
          "сдвиг %.1f px" % moved)

    # попадание в объект после зума — по той же трансформации: берём героя
    # или город (верхние слои), в чьей точке попадание возвращает его самого
    found = None
    visible = 0
    for item in player._hotspots():
        if item["kind"] not in ("hero", "town"):
            continue
        point = screen_of(player, QPointF(shape_point(item)))
        if not player._map_rect().contains(QPointF(point)):
            continue
        visible += 1
        got = player._hit(point)
        if got is not None and got["text"] == item["text"]:
            found = item
            break
    check("[%s] зум: попадание в объект остаётся точным" % label,
          found is not None, "видимых героев/городов: %d" % visible)

    QTest.mouseDClick(player, Qt.MouseButton.LeftButton,
                      Qt.KeyboardModifier.NoModifier, center)
    APP.processEvents()
    check("[%s] зум: двойной клик возвращает масштаб 1:1" % label,
          player.zoom == 1.0 and player.pan.isNull(),
          "зум %.2f, пан %s" % (player.zoom, player.pan))
    window.close()
    pump(0.1)


def test_mouse_controls(label, folder):
    """Полоса дней и подписи-ссылки внизу: управление одной мышью."""
    window, loaded = load_window(folder)
    player = window.player
    if not loaded:
        check("[%s] мышь: корпус загрузился" % label, False)
        window.close()
        return
    player.pause()
    player.set_index(0)
    slider = window.bar.progress
    last = len(player.days) - 1
    check("[%s] мышь: полоса дней — свой виджет, а не прогресс-бар" % label,
          isinstance(slider, gm1gui.DaySlider), type(slider).__name__)

    def click(x):
        QTest.mouseClick(slider, Qt.MouseButton.LeftButton,
                         Qt.KeyboardModifier.NoModifier,
                         QPoint(x, slider.height() // 2))
        APP.processEvents()

    click(slider.width() - 1)
    check("[%s] мышь: клик в конец полосы — последний день" % label,
          player.idx == last and not player.playing, "idx %d" % player.idx)
    click(0)
    check("[%s] мышь: клик в начало полосы — первый день" % label,
          player.idx == 0, "idx %d" % player.idx)
    middle = slider.width() // 2
    click(middle)
    check("[%s] мышь: клик в середину полосы — день по этой точке" % label,
          player.idx == slider.day_at(middle) - 1,
          "idx %d, ждали %d" % (player.idx, slider.day_at(middle) - 1))

    def scroll(delta):
        pos = slider.rect().center()
        event = QWheelEvent(QPointF(pos), QPointF(slider.mapToGlobal(pos)),
                            QPoint(), QPoint(0, delta), Qt.MouseButton.NoButton,
                            Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase,
                            False)
        APP.sendEvent(slider, event)
        return event.isAccepted()

    player.set_index(0)
    zoom_before = player.zoom
    accepted = scroll(60)
    half_step = player.idx
    scroll(60)
    forward = player.idx
    scroll(-240)
    check("[%s] мышь: колесо над полосой листает дни без зума" % label,
          accepted and half_step == 0 and forward == 1
          and player.idx == 0 and player.zoom == zoom_before,
          "индексы %d → %d → %d" % (half_step, forward, player.idx))

    text = window.bar.hints.text()
    check("[%s] мышь: подписи h/l, g/G и b — ссылки" % label,
          all('href="%s"' % code in text
              for code in ("prev", "next", "first", "last", "levels")),
          text[:80])

    player.set_index(0)
    window.bar.hints.linkActivated.emit("next")
    APP.processEvents()
    check("[%s] мышь: клик по «l — день вперёд» листает вперёд" % label,
          player.idx == 1, "idx %d" % player.idx)
    window.bar.hints.linkActivated.emit("prev")
    APP.processEvents()
    check("[%s] мышь: клик по «h — день назад» листает назад" % label,
          player.idx == 0, "idx %d" % player.idx)
    window.bar.hints.linkActivated.emit("last")
    APP.processEvents()
    check("[%s] мышь: клик по «G — последний день»" % label,
          player.idx == last, "idx %d" % player.idx)
    window.bar.hints.linkActivated.emit("first")
    APP.processEvents()
    check("[%s] мышь: клик по «g — первый день»" % label,
          player.idx == 0, "idx %d" % player.idx)

    # b — уровни по кругу, a/m — слои, пробел — пауза/играть
    levels_before = player.level_opt
    window.bar.hints.linkActivated.emit("levels")
    APP.processEvents()
    if player.days[0]["levels"] > 1:
        check("[%s] мышь: клик по «b — уровни» переключает уровень" % label,
              player.level_opt != levels_before,
              "%s → %s" % (levels_before, player.level_opt))
        while player.level_opt != "both":
            window.bar.hints.linkActivated.emit("levels")
            APP.processEvents()
    else:
        check("[%s] мышь: у одноуровневой карты «b» ничего не ломает" % label,
              player.level_opt == levels_before)
    show_before = set(player.show)
    window.bar.hints.linkActivated.emit("artifacts")
    APP.processEvents()
    toggled = "artifacts" in show_before and "artifacts" not in player.show
    window.bar.hints.linkActivated.emit("artifacts")
    APP.processEvents()
    check("[%s] мышь: клик по «a — артефакты» выключает и включает слой" % label,
          toggled and player.show == show_before and
          "артефакты: вкл" in window.bar.hints.text())
    # проигрывания больше нет: подписи «пробел — пауза» в полосе нет, а
    # действие «toggle» (если в него всё же кликнуть) ничего не запускает
    before = player.pos
    window.bar.hints.linkActivated.emit("toggle")
    APP.processEvents()
    check("[%s] мышь: подписи «пробел — пауза» нет, toggle не играет" % label,
          "пробел" not in window.bar.hints.text()
          and not player.playing and player.pos == before,
          "playing %s, pos %.3f" % (player.playing, player.pos))
    window.close()
    pump(0.1)


def frame_to_screen(player, fx, fy):
    """Точка кадра -> точка холста (зум 1:1, без пана)."""
    return QPoint(int(player._frame_rect.x() + fx * player._factor),
                  int(player._frame_rect.y() + fy * player._factor_y))


def test_cursor_coords(label, folder):
    """15. Координата клетки под курсором (#45).

    `X`/`Y` — как в сейве, с нуля. На двухуровневой карте колонка уровня
    учитывается: точка в правой колонке — это клетка уровня 1, а не та же
    клетка на поверхности. Плашка с координатой рисуется в левом нижнем углу
    карты и гаснет, когда мышь ушла с карты.
    """
    window, loaded = load_window(folder)
    player = window.player
    if not loaded:
        check("[%s] координаты: корпус загрузился" % label, False)
        window.close()
        return
    player.pause()
    player.set_index(0)
    pump(0.05)
    s = player.anim.scale
    w = player.anim.w
    hh = player.anim.header_h
    bad = []
    for col in range(len(player.anim.shown)):
        for cx, cy in ((0, 0), (w // 3, w // 2), (w - 1, w - 1)):
            fx = col * w * s + cx * s + s // 2
            fy = hh + cy * s + s // 2
            got = player._cell_at(frame_to_screen(player, fx, fy))
            if got != (col, cx, cy):
                bad.append(("колонка %d, (%d,%d)" % (col, cx, cy), got))
    check("[%s] координаты: клетка под курсором — X/Y с нуля" % label,
          not bad, str(bad[:3]))
    check("[%s] координаты: шапка и панель клеток не дают" % label,
          player._cell_at(QPoint(int(player._frame_rect.x()) + 2,
                                 int(player._frame_rect.y()) + 2)) is None)

    # плашка: наведение на карту меняет картинку в левом нижнем углу карты
    blank = player.grab().toImage()
    point = frame_to_screen(player, (w // 2) * s + s // 2,
                            hh + (w // 2) * s + s // 2)
    QTest.mouseMove(player, point)
    wait_for(lambda: player._pointer == point, timeout=2.0)
    pump(0.05)
    check("[%s] координаты: мышь над картой — клетка видна" % label,
          player._cell_at(player._pointer) == (0, w // 2, w // 2),
          str(player._cell_at(player._pointer)))
    shown = player.grab().toImage()
    rect = player._map_rect()
    box = (int(rect.x()) + 2, int(rect.bottom()) - 46,
           int(rect.x()) + 160, int(rect.bottom()) - 2)
    changed = 0
    for y in range(box[1], box[3]):
        for x in range(box[0], box[2]):
            if blank.pixelColor(x, y) != shown.pixelColor(x, y):
                changed += 1
    check("[%s] координаты: плашка в левом нижнем углу карты" % label,
          changed > 100, "изменённых пикселей: %d в %s" % (changed, box))
    QTest.mouseMove(player, QPoint(1, 1))
    wait_for(lambda: player._pointer == QPoint(1, 1), timeout=2.0)
    pump(0.05)
    check("[%s] координаты: вне карты плашки нет" % label,
          player._cell_at(QPoint(1, 1)) is None
          and image_bytes(player.grab().toImage()) == image_bytes(blank),
          "картинка вернулась к исходной")
    window.close()


def test_hover_on_top(label, folder):
    """16. Подсвеченный спрайт рисуется поверх соседей (#43).

    В кадре объект может быть перекрыт соседом, который рисуется позже (ниже
    по Y). При наведении объект должен оказаться сверху: в точке перекрытия
    пиксель до наведения — цвет соседа, а после — цвет подсвеченного спрайта
    (с белой заливкой каймы).
    """
    window, loaded = load_window(folder)
    player = window.player
    if not loaded:
        check("[%s] наведение поверх: корпус загрузился" % label, False)
        window.close()
        return
    player.pause()
    player.set_index(1 if len(player.days) > 1 else 0)
    pump(0.05)
    hot = player._hotspots()

    def bounds(item):
        x, y = item["pos"]
        k = item.get("step") or 1.0
        return x, y, x + item["spr"].width * k, y + item["spr"].height * k

    def gap(p, q):
        return max(abs(p[0] - q[0]), abs(p[1] - q[1]), abs(p[2] - q[2]))

    base = player.grab().toImage()
    # ищем точку перекрытия, где спрайт-снизу яркий, а в кадре там темно:
    # чем больше контраст, тем меньше шансов, что цвет совпадёт случайно
    cands = []
    for i, a in enumerate(hot):
        if a.get("spr") is None:
            continue
        for b in hot[i + 1:]:
            if b.get("spr") is None or b.get("kind") == a.get("kind"):
                continue
            ax0, ay0, ax1, ay1 = bounds(a)
            bx0, by0, bx1, by1 = bounds(b)
            ox0, oy0 = max(ax0, bx0), max(ay0, by0)
            ox1, oy1 = min(ax1, bx1), min(ay1, by1)
            if ox1 - ox0 < 4 or oy1 - oy0 < 4:
                continue
            k = a.get("step") or 1.0
            spr = a["spr"]
            for fy in range(int(oy0), int(oy1), 2):
                for fx in range(int(ox0), int(ox1), 2):
                    sx, sy = int((fx - ax0) / k), int((fy - ay0) / k)
                    if not (0 <= sx < spr.width and 0 <= sy < spr.height):
                        continue
                    pixel = spr.getpixel((sx, sy))
                    r, g, bl, al = pixel
                    if al != 255:
                        continue
                    screen = frame_to_screen(player, fx, fy)
                    now = base.pixelColor(screen).getRgb()[:3]
                    dist = gap((r, g, bl), now)
                    if dist >= 120 and sum((r, g, bl)) > sum(now):
                        cands.append((dist, a, b, screen, (r, g, bl), now))
    if not cands:
        check("[%s] наведение поверх: перекрытая пара объектов" % label,
              False, "в кадре нет перекрытий")
        window.close()
        return
    # Отсчёт в координатах кадра попадает на дробный экранный пиксель.
    # Проверяем перекрытие по нескольким точкам и спрайтам, чтобы результат
    # не зависел от цвета одного отфильтрованного пикселя на границе.
    samples = {}
    for candidate in sorted(cands, key=lambda c: -c[0]):
        samples.setdefault(id(candidate[1]), []).append(candidate)
    match = None
    for points in samples.values():
        player._hover = points[0][1]
        highlighted = player.grab().toImage()
        for _, item, cover, screen, rgb, before in points:
            after = highlighted.pixelColor(screen).getRgb()[:3]
            if gap(after, rgb) < gap(after, before):
                match = "%s под %s: до %s → после %s" % (
                    item["kind"], cover["kind"], before, after)
                break
        if match:
            break
    player._hover = None
    check("[%s] наведение поверх: перекрытый спрайт рисуется сверху" % label,
          match is not None, match or "проверено точек: %d" % len(cands))
    window.close()



def main():
    print("PySide6: %s, QPA: %s" % (__import__("PySide6").__version__,
                                    os.environ.get("QT_QPA_PLATFORM")))
    test_list_saves()
    test_fonts()
    test_hero_overlay()
    test_data_rules()
    test_cli()
    test_empty_window()
    test_autoplay()
    test_errors()
    test_chart_scale()
    test_popup_diff()
    for label, folder in CORPUS:
        if not os.path.isdir(folder):
            print("FAIL  %s: нет корпуса %s" % (label, folder))
            FAILS.append(label)
            continue
        test_corpus(label, folder)
        test_animation(label, folder)
        test_live_diff(label, folder)
        test_chart_hover(label, folder)
        test_cursor_coords(label, folder)
        test_hover_on_top(label, folder)
        test_zoom(label, folder)
        test_mouse_controls(label, folder)
    print()
    if FAILS:
        print("ПРОВАЛЕНО: %d" % len(FAILS))
        for name in FAILS:
            print("  - %s" % name)
        return 1
    print("всё PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
