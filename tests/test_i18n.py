import unittest
from datetime import date

from i18n import CATALOGS, build_messages, day_label, normalize_language


class TestI18n(unittest.TestCase):
    def test_catalogs_have_same_keys(self):
        self.assertEqual(set(CATALOGS["fr"]), set(CATALOGS["en"]))
        for key, value in CATALOGS["fr"].items():
            self.assertTrue(value, f"clé vide: {key}")

    def test_normalize_language(self):
        self.assertEqual(normalize_language(None), "fr")
        self.assertEqual(normalize_language(""), "fr")
        self.assertEqual(normalize_language("FR"), "fr")
        self.assertEqual(normalize_language("fr_FR.UTF-8"), "fr")
        self.assertEqual(normalize_language("en-US"), "en")
        self.assertEqual(normalize_language("de_DE"), "fr")

    def test_build_messages_catalog_and_overrides(self):
        fr = build_messages("fr")
        self.assertEqual(fr["navigable"], "navigable")
        self.assertEqual(fr["confort"], "confort")
        self.assertEqual(fr["optimal"], "optimal")
        self.assertEqual(fr["not_reached"], "non atteint")

        en = build_messages("en")
        self.assertEqual(en["title"], "Navigation windows")
        self.assertEqual(en["confort"], "comfortable")
        self.assertEqual(en["hm"], "HW")

        custom = build_messages("en", {"navigable": "sailable", "optimal": "TOP", "extra": "extra"})
        self.assertEqual(custom["navigable"], "sailable")
        self.assertEqual(custom["optimal"], "TOP")
        # les clés non surchargées restent celles du catalogue
        self.assertEqual(custom["title"], "Navigation windows")
        # surcharge inconnue conservée
        self.assertEqual(custom["extra"], "extra")

    def test_day_label_is_deterministic_for_supported_languages(self):
        day = date(2026, 12, 21)
        self.assertEqual(day_label(day, "fr"), "Lundi 21 Décembre")
        self.assertEqual(day_label(day, "en"), "Monday 21 December")
        self.assertEqual(day_label(day, "fr_FR.UTF-8"), "Lundi 21 Décembre")


if __name__ == "__main__":
    unittest.main()
