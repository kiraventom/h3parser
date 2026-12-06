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
     таймлапс не стартует сам (только с `--play`).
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

import gm1anim                                                       # noqa: E402
import gm1gui                                                        # noqa: E402
import gm1map                                                        # noqa: E402
import gm1timeline                                                   # noqa: E402

try:
    from PySide6.QtCore import QPoint, Qt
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
    check("CLI: --show по умолчанию — оба слоя, none выключает",
          gm1anim.parse_layers(parser.parse_args([]).show)
          == {"artifacts", "monsters"}
          and gm1anim.parse_layers(
              parser.parse_args(["/tmp", "--show", "none"]).show) == set()
          and gm1anim.parse_layers(
              parser.parse_args(["/tmp", "--show", "monsters"]).show)
          == {"monsters"},
          parser.parse_args([]).show)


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
        point = hero["rect"].center()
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
            point = item["rect"].center()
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
    towns_of_day = [t for t in day["towns"] if t["z"] in shown
                    and t["x"] < size and t["y"] < size]
    want_faction = gm1anim.town_faction(towns_of_day[0]["type"])
    check("%s: у города в подсказке есть фракция" % label,
          town is not None and "фракция: %s" % want_faction in town["text"],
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

    # --- геометрия подсветки --------------------------------------------
    # прямоугольники хит-карты строятся ровно по тем же формулам, что и значки
    # в gm1anim: центр и радиус должны совпадать, иначе обводка «уезжает»
    scale = player.anim.scale
    hero_item = [h for h in hot if h["kind"] == "hero"][0]
    hero_center = hero_item["rect"].center()
    lvl0 = player.anim.shown[0]
    day_hero = [h for h in day["heroes"] if h["z"] == lvl0][0]
    ox0 = 0
    want = QPoint(ox0 + day_hero["x"] * scale + scale // 2,
                  player.anim.header_h + day_hero["y"] * scale + scale // 2)
    check("%s: обводка героя совпадает с центром значка" % label,
          abs(hero_center.x() - want.x()) <= 1
          and abs(hero_center.y() - want.y()) <= 1,
          "подсветка %s, значок %s" % (hero_center, want))
    check("%s: размер обводки героя = радиусу кружка" % label,
          hero_item["rect"].width() == 2 * max(3, int(scale * 1.6)),
          "%d px при scale %d" % (hero_item["rect"].width(), scale))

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
    check("%s: End — последний день и пауза" % label,
          player.idx == len(player.days) - 1 and not player.playing,
          "idx %d из %d" % (player.idx, len(player.days)))
    QTest.keyClick(window, Qt.Key.Key_Space)
    APP.processEvents()
    check("%s: space на последнем дне начинает сначала и играет" % label,
          player.playing and player.idx == 0,
          "idx %d, playing %s" % (player.idx, player.playing))
    QTest.keyClick(window, Qt.Key.Key_Space)
    APP.processEvents()
    check("%s: space ставит на паузу" % label, not player.playing)
    player.set_index(1)
    player.play()
    pump(0.05)
    QTest.keyClick(window, Qt.Key.Key_H)
    APP.processEvents()
    check("%s: h во время проигрывания ставит на паузу" % label,
          not player.playing and player.idx == 1,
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

    # --- играем по-настоящему: таймер двигает позицию ---------------------
    player.set_index(0)
    player.play()
    pump(0.4)
    moved = player.pos > 0.0
    player.pause()
    check("[%s] проигрывание двигает ленту" % label, moved,
          "позиция %.3f" % player.pos)
    window.close()
    pump(0.1)


def main():
    print("PySide6: %s, QPA: %s" % (__import__("PySide6").__version__,
                                    os.environ.get("QT_QPA_PLATFORM")))
    test_list_saves()
    test_fonts()
    test_data_rules()
    test_cli()
    test_empty_window()
    test_autoplay()
    test_errors()
    for label, folder in CORPUS:
        if not os.path.isdir(folder):
            print("FAIL  %s: нет корпуса %s" % (label, folder))
            FAILS.append(label)
            continue
        test_corpus(label, folder)
        test_animation(label, folder)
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
