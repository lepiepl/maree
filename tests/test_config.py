import tempfile
import unittest
from pathlib import Path

from maree import build_settings, load_config, parse_args


class TestConfig(unittest.TestCase):
    def test_load_and_build_defaults(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "config.toml"
            p.write_text("""
[shom]
harbor = "ILES_DU_SALUT"
utc_offset = -3
days = 5
start_date = "2026-12-20"

[tide]
thresholds_meters = [2.0, 2.5, 3.0]
daylight_only = true

[location]
latitude = 5.22
longitude = -52.78
timezone = "America/Cayenne"

[[outputs]]
format = "jsonc"
file = "out.jsonc"
""", encoding="utf-8")
            cfg = load_config(p)
            args = parse_args(["--config", str(p)])
            s = build_settings(cfg, args)
            self.assertEqual(s["harbor"], "ILES_DU_SALUT")
            self.assertEqual(s["days"], 5)
            self.assertEqual(s["thresholds_m"], [2.0, 2.5, 3.0])
            self.assertEqual(s["timezone"], "America/Cayenne")
            self.assertEqual(s["start_date"].isoformat(), "2026-12-20")
            self.assertEqual(s["min_navigable_minutes"], 60)
            self.assertEqual(s["language"], "fr")
            self.assertEqual(s["message_overrides"], {})
            self.assertEqual(len(s["outputs"]), 2 if False else 1)

    def test_cli_overrides(self):
        cfg = {
            "shom": {"harbor": "X", "days": 5, "utc_offset": -3, "start_date": "2026-12-20"},
            "tide": {"thresholds_meters": [2.0, 2.5, 3.0]},
            "location": {},
            "outputs": [{"format": "json", "file": "o.json"}],
        }
        args = parse_args(["--days", "3", "--harbor", "Y", "--threshold", "1.5,2.0"])
        s = build_settings(cfg, args)
        self.assertEqual(s["days"], 3)
        self.assertEqual(s["harbor"], "Y")
        self.assertEqual(s["thresholds_m"], [1.5, 2.0])

    def test_legacy_single_threshold(self):
        cfg = {
            "shom": {"harbor": "X", "days": 5, "utc_offset": -3, "start_date": "2026-12-20"},
            "tide": {"threshold_meters": 2.0},
            "location": {},
            "outputs": [{"format": "json", "file": "o.json"}],
        }
        args = parse_args([])
        s = build_settings(cfg, args)
        self.assertEqual(s["thresholds_m"], [2.0])

    def test_min_duration_language_and_messages(self):
        cfg = {
            "shom": {"harbor": "X", "days": 5, "utc_offset": -3, "start_date": "2026-12-20"},
            "tide": {"thresholds_meters": [2.0], "min_navigable_minutes": 90},
            "display": {
                "language": "en",
                "messages": {"navigable": "sailable", "confort": "good", "optimal": "best"},
            },
            "location": {},
            "outputs": [{"format": "json", "file": "o.json"}],
        }
        s = build_settings(cfg, parse_args([]))
        self.assertEqual(s["min_navigable_minutes"], 90)
        self.assertEqual(s["language"], "en")
        self.assertEqual(s["message_overrides"]["optimal"], "best")

    def test_invalid_min_duration(self):
        cfg = {
            "shom": {"harbor": "X", "days": 5, "utc_offset": -3, "start_date": "2026-12-20"},
            "tide": {"min_navigable_minutes": 0},
            "location": {},
            "outputs": [{"format": "json", "file": "o.json"}],
        }
        with self.assertRaises(ValueError):
            build_settings(cfg, parse_args([]))

    def test_invalid_messages_table(self):
        cfg = {
            "shom": {"harbor": "X", "days": 5, "utc_offset": -3, "start_date": "2026-12-20"},
            "display": {"messages": {"navigable": 42}},
            "location": {},
            "outputs": [{"format": "json", "file": "o.json"}],
        }
        with self.assertRaises(ValueError):
            build_settings(cfg, parse_args([]))


if __name__ == "__main__":
    unittest.main()
