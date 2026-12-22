import json
import tempfile
import unittest
from pathlib import Path

from render import _build_timeline_window, render_html, render_json, render_jsonc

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
{% for day in days %}
<h2>{{ day.label }}</h2>
{% for slot in day.slots %}
  <p>HM {{ slot.high }}</p>
  {% for t in slot.thresholds %}
    <p class="{{ t.quality }} {{ t.level_class }}">{{ t.m }}:{% if t.reached %}{{ t.start }}-{{ t.end }}{% else %}NA{% endif %}</p>
  {% endfor %}
{% endfor %}
{% endfor %}
</body></html>""",
                encoding="utf-8",
            )
            out = root / "index.html"
            render_html(
                WINDOWS,
                out,
                template=tpl,
                copy_css=False,
                meta={"harbor": "ILES_DU_SALUT", "thresholds_m": [2.0, 2.5, 3.0]},
            )
            html = out.read_text(encoding="utf-8")
            self.assertIn("Lundi 21 Décembre", html)
            self.assertIn("HM 11:08", html)
            self.assertIn("2.0:09:10-13:05", html)
            self.assertIn("3.0:NA", html)
            self.assertIn("navigable", html)
            self.assertIn("optimal", html)



    def test_html_timeline_template_renders(self):
        # smoke test with the real template
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "index.html"
            render_html(
                WINDOWS,
                out,
                template="templates/table.html",
                copy_css=False,
                meta={
                    "harbor": "ILES_DU_SALUT",
                    "thresholds_m": [2.0, 2.5, 3.0],
                    "timezone": "America/Cayenne",
                },
            )
            html = out.read_text(encoding="utf-8")
            self.assertIn("Créneaux de navigation", html)
            self.assertIn("non atteint", html)
            self.assertIn("timeline-track", html)
            # HM rappelé à côté de la date
            self.assertIn("HM 11:08", html)
            # heures de seuil de part et d'autre des barres
            self.assertIn("t-start", html)
            self.assertIn("t-end", html)
            self.assertIn("09:10", html)
            self.assertIn("13:05", html)
            self.assertIn("navigable", html)
            self.assertIn("optimal", html)
class TestTimelineHmSide(unittest.TestCase):
    @staticmethod
    def _window(high: str, start: str, end: str) -> dict:
        return {
            "date": "2026-12-26",
            "label": "Samedi 26 Décembre",
            "high": high,
            "high_iso": f"2026-12-26T{high}:00-03:00",
            "thresholds": [
                {
                    "m": 2.0,
                    "reached": True,
                    "start": start,
                    "end": end,
                    "start_iso": f"2026-12-26T{start}:00-03:00",
                    "end_iso": f"2026-12-26T{end}:00-03:00",
                }
            ],
        }

    def test_hm_after_window_puts_label_on_left(self):
        # HM 18:43 après la fin du créneau jour (18:26)
        w = self._window("18:43", "15:02", "18:26")
        view = _build_timeline_window(w)
        self.assertEqual(view["high_pct"], 100.0)
        self.assertEqual(view["hm_side"], "left")
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "index.html"
            render_html(
                [w], out, template="templates/table.html", copy_css=False,
                meta={"harbor": "ILES_DU_SALUT", "thresholds_m": [2.0]},
            )
            self.assertIn("hm-label-left", out.read_text(encoding="utf-8"))
            self.assertNotIn("hm-label-right", out.read_text(encoding="utf-8"))

    def test_hm_before_window_puts_label_on_right(self):
        # HM 05:41 avant le lever du soleil (créneau 06:36-08:42)
        w = self._window("05:41", "06:36", "08:42")
        view = _build_timeline_window(w)
        self.assertEqual(view["high_pct"], 0.0)
        self.assertEqual(view["hm_side"], "right")
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "index.html"
            render_html(
                [w], out, template="templates/table.html", copy_css=False,
                meta={"harbor": "ILES_DU_SALUT", "thresholds_m": [2.0]},
            )
            self.assertIn("hm-label-right", out.read_text(encoding="utf-8"))

    def test_hm_inside_window_puts_label_on_right(self):
        w = self._window("11:08", "09:10", "13:05")
        view = _build_timeline_window(w)
        self.assertEqual(view["hm_side"], "right")


class TestTimelineDirection(unittest.TestCase):
    @staticmethod
    def _window(high: str, start: str, end: str) -> dict:
        return {
            "date": "2026-12-26",
            "label": "Samedi 26 Décembre",
            "high": high,
            "high_iso": f"2026-12-26T{high}:00-03:00",
            "thresholds": [
                {
                    "m": 2.0,
                    "reached": True,
                    "start": start,
                    "end": end,
                    "start_iso": f"2026-12-26T{start}:00-03:00",
                    "end_iso": f"2026-12-26T{end}:00-03:00",
                }
            ],
        }

    def test_hm_inside_bar_has_gradient_stop_and_both_directions(self):
        w = self._window("11:08", "09:10", "13:05")
        t = _build_timeline_window(w)["thresholds"][0]
        self.assertAlmostEqual(t["hm_pct_in_bar"], 118 / 235 * 100, places=2)
        self.assertTrue(t["rising"])
        self.assertTrue(t["falling"])
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "index.html"
            render_html([w], out, template="templates/table.html", copy_css=False)
            html = out.read_text(encoding="utf-8")
            self.assertIn("direction-legend", html)
            self.assertIn("marée montante", html)
            self.assertIn("marée descendante", html)
            self.assertIn(f"--hm-stop: {t['hm_pct_in_bar']:.2f}%;", html)
            self.assertIn("rising falling", html)

    def test_hm_after_bar_is_fully_rising(self):
        w = self._window("18:43", "15:02", "18:26")
        t = _build_timeline_window(w)["thresholds"][0]
        self.assertEqual(t["hm_pct_in_bar"], 100.0)
        self.assertTrue(t["rising"])
        self.assertFalse(t["falling"])
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "index.html"
            render_html([w], out, template="templates/table.html", copy_css=False)
            html = out.read_text(encoding="utf-8")
            self.assertIn("--hm-stop: 100.00%;", html)
            self.assertIn("bar level-1 rising", html)
            self.assertNotIn("rising falling", html)

    def test_hm_before_bar_is_fully_falling(self):
        w = self._window("05:41", "06:36", "08:42")
        t = _build_timeline_window(w)["thresholds"][0]
        self.assertEqual(t["hm_pct_in_bar"], 0.0)
        self.assertFalse(t["rising"])
        self.assertTrue(t["falling"])
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "index.html"
            render_html([w], out, template="templates/table.html", copy_css=False)
            html = out.read_text(encoding="utf-8")
            self.assertIn("--hm-stop: 0.00%;", html)
            self.assertIn("bar level-1 falling", html)


if __name__ == "__main__":
    unittest.main()
