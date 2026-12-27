"""Regression checks for the two display languages and canonical game data."""
import json
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from h3parser.i18n import language, set_language, tr  # noqa: E402
import sprite_popups as cards  # noqa: E402


def table(name):
    return json.loads((ROOT / "data" / (name + ".json")).read_text(encoding="utf-8"))


class Localization(unittest.TestCase):
    def setUp(self):
        self.addCleanup(set_language, language())

    def test_names_and_formats(self):
        translations = table("translations")
        for group in ("artifacts", "creatures", "skills", "spells", "hero_specialties"):
            for item in table(group).values():
                self.assertIn(item["name"] if isinstance(item, dict) else item, translations)
        labels = table("ui_en")
        for ru, en in labels.items():
            tokens = r"%[+.0-9]*[dsf]"
            self.assertEqual(re.findall(tokens, ru), re.findall(tokens, en), ru)
        for effect in table("artifact_effects").values():
            for line in effect.get("text", []):
                self.assertIn(line, labels)

    def test_same_objects_in_both_languages(self):
        town = {"name": "Ардон", "faction": "Factory"}
        monster = {"name": "Pikeman"}
        set_language("ru")
        self.assertEqual(cards.town_title(town), "Ардон (Фабрика)")
        self.assertEqual(cards.monster_title(monster), "Копейщик")
        self.assertEqual(cards.dwelling_title({"creature": 110}), "Пруд гидр")
        self.assertEqual(cards.mine_title({"resource": "wood"}), "Лесопилка")
        self.assertEqual(cards.mine_owner_line(255), "владелец: нет")
        self.assertEqual(tr("Cannon"), "Пушка")
        set_language("en")
        self.assertEqual(cards.town_title(town), "Ardon (Factory)")
        self.assertEqual(cards.monster_title(monster), "Pikeman")
        self.assertEqual(cards.dwelling_title({"creature": 110}), "Hydra Pond")
        self.assertEqual(cards.mine_title({"resource": "wood"}), "Sawmill")
        self.assertEqual(cards.owner_name(0), "Red")
        self.assertEqual(tr("Мой Ардон"), "Мой Ардон")
        self.assertEqual(monster["name"], "Pikeman")
        set_language(None)
        self.assertEqual(cards.monster_title(monster), "Pikeman")


if __name__ == "__main__":
    unittest.main()
