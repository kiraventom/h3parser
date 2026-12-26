"""Проверка каталогов переводов и смены языка отчёта на одном кэше."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


def table(name):
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


class TestLanguages(unittest.TestCase):
    def test_formats(self):
        for original, translation in table("ui_en.json").items():
            with self.subTest(original=original):
                pattern = r"%[0-9.]*[dfs]|\{\}"
                self.assertEqual(re.findall(pattern, original),
                                 re.findall(pattern, translation))

    def test_game_names(self):
        translated = table("game_ru.json")
        for filename in ("artifacts.json", "spells.json", "skills.json", "creatures.json"):
            for item in table(filename).values():
                self.assertIn(item["name"] if isinstance(item, dict) else item, translated)

    def test_report(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            command = [sys.executable, "-m", "h3parser.cli", "analyze",
                       "examples/saves/old", "-o", folder]

            def run(*options):
                result = subprocess.run(command + list(options), check=True,
                                        capture_output=True, cwd=ROOT, text=True)
                return (result.stdout, (out / "report.md").read_text(encoding="utf-8"),
                        (out / "towns.svg").read_text(encoding="utf-8"))

            def machine_data():
                return [(out / name).read_bytes() for name in ("days.csv", "days.json")]

            stdout, report, chart = run()
            self.assertIn("Свой игрок", stdout)
            self.assertIn("Переломные точки", report)
            self.assertIn("Города по дням", chart)
            raw = machine_data()
            stdout, report, chart = run("--lang", "en")
            self.assertIn("Using cache", stdout)
            self.assertIn("Turning points", report)
            self.assertIn("Towns per day", chart)
            self.assertEqual(raw, machine_data())


if __name__ == "__main__":
    unittest.main()
