import json
import tempfile
import unittest
from pathlib import Path

from render import render_html, render_json, render_jsonc

WINDOWS = [
    {
        "date": "2026-12-21",
        "label": "Lundi 21 Décembre",
        "high": "11:08",
        "high_iso": "2026-12-21T11:08:00-03:00",
        "thresholds": [
            {
                "m": 2.0,
                "reached": True,
                "start": "09:10",
                "end": "13:05",
                "start_iso": "2026-12-21T09:10:00-03:00",
                "end_iso": "2026-12-21T13:05:00-03:00",
            },
            {
                "m": 2.5,
                "reached": True,
                "start": "09:40",
                "end": "12:30",
                "start_iso": "2026-12-21T09:40:00-03:00",
                "end_iso": "2026-12-21T12:30:00-03:00",
            },
            {
                "m": 3.0,
                "reached": False,
                "start": None,
                "end": None,
                "start_iso": None,
                "end_iso": None,
            },
        ],
    }
]


class TestRenderJson(unittest.TestCase):
    def test_json_is_valid(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "out.json"
            render_json(WINDOWS, p)
            data = json.loads(p.read_text(encoding="utf-8"))
            self.assertEqual(len(data), 1)
            self.assertEqual(data[0]["date"], "2026-12-21")
            self.assertEqual(data[0]["high"], "2026-12-21T11:08:00-03:00")
            by_m = {t["m"]: t for t in data[0]["thresholds"]}
            self.assertTrue(by_m[2.0]["reached"])
            self.assertEqual(by_m[2.0]["start"], "2026-12-21T09:10:00-03:00")
            self.assertFalse(by_m[3.0]["reached"])
            self.assertIsNone(by_m[3.0]["start"])


class TestRenderJsonc(unittest.TestCase):
    def test_jsonc_has_comments_and_payload(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "out.jsonc"
            render_jsonc(
                WINDOWS,
                p,
                meta={
                    "harbor": "ILES_DU_SALUT",
                    "thresholds_m": [2.0, 2.5, 3.0],
                    "timezone": "America/Cayenne",
                },
            )
            text = p.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("//"))
            self.assertIn("ILES_DU_SALUT", text)
            self.assertIn("2.0", text)
            # payload JSON valide après suppression des lignes de commentaire
            payload = "\n".join(line for line in text.splitlines() if not line.startswith("//"))
            data = json.loads(payload)
            by_m = {t["m"]: t for t in data[0]["thresholds"]}
            self.assertTrue(by_m[2.5]["reached"])
            self.assertFalse(by_m[3.0]["reached"])


class TestRenderHtml(unittest.TestCase):
    def test_html_contains_values(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            tpl = root / "table.html"
            tpl.write_text(
                """<html><body>
{% for date, creneaux in data.items() %}
<h2>{{ date }}</h2>
{% for c in creneaux %}
  <p>HM {{ c.high }}</p>
  {% for t in c.thresholds %}
    <p>{{ t.m }}:{% if t.reached %}{{ t.start }}-{{ t.end }}{% else %}NA{% endif %}</p>
  {% endfor %}
{% endfor %}
{% endfor %}
</body></html>""",
                encoding="utf-8",
            )
            out = root / "maree.html"
            render_html(WINDOWS, out, template=tpl, copy_css=False)
            html = out.read_text(encoding="utf-8")
            self.assertIn("Lundi 21 Décembre", html)
            self.assertIn("HM 11:08", html)
            self.assertIn("2.0:09:10-13:05", html)
            self.assertIn("3.0:NA", html)


if __name__ == "__main__":
    unittest.main()
