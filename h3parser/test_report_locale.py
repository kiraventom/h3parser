"""Regression tests for localizing an existing analysis cache."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from .cli import _save_days, main


class ReportLocaleTests(unittest.TestCase):
    def test_selects_language_when_reusing_cache(self):
        hero = dict(index=1, level=1, attack=1, defense=1, power=1,
                    knowledge=1, army_ai=10, eff=10, spellbook=False,
                    skills={}, equipment=[], inventory=[], spells=[])
        town = dict(type_name="Castle", type_ru="Замок", x=1, y=2, garrison_ai=0)
        first = dict(day=(1, 1, 1), map=dict(name="Карта"), players={
            0: dict(heroes=[hero], towns=[town], gold=0),
            1: dict(heroes=[], towns=[], gold=0),
        })
        second = deepcopy(first)
        second["day"] = (1, 1, 2)
        second["players"][0]["towns"].append(
            dict(type_name="Rampart", type_ru="Оплот", x=3, y=4, garrison_ai=0))
        second_hero = second["players"][0]["heroes"][0]
        second_hero["equipment"].append("Angelic Alliance")
        second_hero["skills"]["Mysticism"] = "Basic"

        with tempfile.TemporaryDirectory() as output:
            result = Path(output)
            cache = result / "days.json"
            _save_days(cache, [first, second])
            original_cache = cache.read_bytes()
            command = ["analyze", "unused", "-o", output]

            with patch.dict("os.environ", {"H3PARSER_LANG": "en"}), redirect_stdout(io.StringIO()) as stdout:
                main(command)
            self.assertIn("Using cache", stdout.getvalue())
            english = (result / "report.md").read_text(encoding="utf-8")
            self.assertIn("red (Castle)", english)
            self.assertIn("captured town Rampart", english)
            self.assertIn("gained: Angelic Alliance", english)
            self.assertIn("skill Mysticism = Basic", english)
            self.assertIn("Карта", english)
            chart = (result / "towns.svg").read_text(encoding="utf-8")
            self.assertIn("Towns by day", chart)
            self.assertIn("+Rampart", chart)
            self.assertIn("Angelic Alliance", chart)
            csv = (result / "days.csv").read_bytes()

            with patch.dict("os.environ", {"H3PARSER_LANG": "en"}), redirect_stdout(io.StringIO()) as stdout:
                main(command + ["--lang", "ru"])
            self.assertIn("Беру кэш", stdout.getvalue())
            russian = (result / "report.md").read_text(encoding="utf-8")
            self.assertIn("красный (Замок)", russian)
            self.assertIn("взят город Оплот", russian)
            self.assertIn("получено: Альянс Ангелов", russian)
            self.assertIn("навык Мистицизм = Базовый", russian)
            chart = (result / "towns.svg").read_text(encoding="utf-8")
            self.assertIn("Города по дням", chart)
            self.assertIn("+Оплот", chart)
            self.assertIn("Альянс Ангелов", chart)
            self.assertEqual(original_cache, cache.read_bytes())
            self.assertEqual(csv, (result / "days.csv").read_bytes())

            with patch.dict("os.environ", clear=True), redirect_stdout(io.StringIO()) as stdout:
                main(command)
            self.assertIn("Беру кэш", stdout.getvalue())
            original = (result / "report.md").read_text(encoding="utf-8")
            self.assertIn("получено: Angelic Alliance", original)

    def test_help_before_and_after_subcommand(self):
        for command in (["--lang", "en", "-h"], ["analyze", "--lang=en", "-h"]):
            with self.subTest(command=command), redirect_stdout(io.StringIO()) as stdout:
                with self.assertRaises(SystemExit) as exc:
                    main(command)
                self.assertEqual(0, exc.exception.code)
                self.assertIn("archive", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
