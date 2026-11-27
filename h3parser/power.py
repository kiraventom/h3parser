"""Модель силы: AI value армии + боевые множители от ПЕРВИЧНЫХ статов героя.

Идея: AI value показывает, сколько «стоит» стек, но не учитывает, что армией
управляет герой с атакой 40 и защитой 38. Множители взяты из формул урона
HoMM3 (каждый пункт разницы атаки/защиты — 5 % урона), только вместо
конкретного противника подставляется «эталонный» стек REF/REF.

    урон = базовый × M_atk
    M_atk = 1 + 0.05·(A − REF)         при A ≥ REF, кап ×3
          = 1 + 0.025·(A − REF)        при A < REF, пол 0.3
    живучесть = M_def
    M_def = 1 / (1 − 0.025·(D − REF))   при D ≥ REF, кап ×3.33 (пол 0.3)
          = 1 / (1 − 0.05·(D − REF))    при D < REF

Вторичные навыки и сила магии сознательно не входят: на Jebus Outcast боевая
магия урезана (нет Имплозии, Слоу, Хаста, Цепной молнии), и Power/Knowledge
почти не превращаются в урон. Гарнизоны городов считаются как чистый AI value —
в них нет героя.
"""
import json
import os

DEFAULT_AI = 300          # на случай незнакомого имени существа
REF = 15                  # эталонный стек: 15 атаки / 15 защиты


class CreatureValues:
    """Справочник AI value по имени существа."""

    def __init__(self, path=None):
        self.values = {}
        self.unknown = set()
        if path and os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                self.values = {k.lower(): v for k, v in json.load(fh).items()}

    def ai(self, name):
        if not name:
            return 0
        val = self.values.get(name.lower())
        if val is None:
            self.unknown.add(name)
            return DEFAULT_AI
        return val

    def army(self, army):
        """Список [{'name','count'}] -> суммарный AI value."""
        total = 0
        for unit in army or []:
            if not unit:
                continue
            total += (unit.get("count") or 0) * self.ai(unit.get("name"))
        return total


def atk_mult(attack, ref=REF):
    diff = (attack or 0) - ref
    if diff >= 0:
        return min(1 + 0.05 * diff, 3.0)
    return max(1 + 0.025 * diff, 0.3)


def def_mult(defense, ref=REF):
    diff = (defense or 0) - ref
    if diff >= 0:
        return 1.0 / max(1 - 0.025 * diff, 0.3)
    return 1.0 / (1 - 0.05 * diff)


def hero_eff(army_ai, attack, defense, ref=REF):
    return army_ai * atk_mult(attack, ref) * def_mult(defense, ref)


def describe(attack, defense, ref=REF):
    """Строка вида 'x2.35 atk, x2.67 def, итого x6.3' — для отчёта."""
    return (f"×{atk_mult(attack, ref):.2f} atk, ×{def_mult(defense, ref):.2f} def, "
            f"итого ×{atk_mult(attack, ref) * def_mult(defense, ref):.2f}")
