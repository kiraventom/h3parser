"""h3parser — разбор серии сейвов Heroes of Might and Magic III (HotA).

Пакет подключает вендорные зависимости и наружу выставляет только то, что
нужно CLI и отчёту.

Порядок путей важен:
  * vendor/h3sed/src ставится в НАЧАЛО sys.path — это наш парсер сейвов;
  * vendor/stub ставится в КОНЕЦ sys.path — там заглушки polib и wxPython,
    они подхватываются только если настоящих пакетов нет.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

H3SED_SRC = os.path.join(ROOT, "vendor", "h3sed", "src")
STUB_DIR = os.path.join(ROOT, "vendor", "stub")

if os.path.isdir(H3SED_SRC) and H3SED_SRC not in sys.path:
    sys.path.insert(0, H3SED_SRC)
if os.path.isdir(STUB_DIR) and STUB_DIR not in sys.path:
    sys.path.append(STUB_DIR)

DATA_DIR = os.path.join(ROOT, "data")
AI_VALUES_PATH = os.path.join(DATA_DIR, "creature_ai.json")

__version__ = "1.0"
