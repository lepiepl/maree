import unittest
from datetime import date
from zoneinfo import ZoneInfo

from tides import (
    compute_windows,
    intersection,
    local_maxima,
    parse_time,
    threshold_crossings,
    windows_above_threshold,
)

TZ = ZoneInfo("America/Cayenne")


def dt(day, hm):
    return parse_time(date.fromisoformat(day), hm, TZ)


class TestParseTime(unittest.TestCase):
    def test_hhmm(self):
        d = parse_time(date(2026, 12, 20), "13:05", TZ)
        self.assertEqual((d.hour, d.minute, d.second), (13, 5, 0))
        self.assertEqual(str(d.tzinfo), "America/Cayenne")

    def test_hhmmss(self):
        d = parse_time(date(2026, 12, 20), "13:05:30", TZ)
        self.assertEqual((d.hour, d.minute, d.second), (13, 5, 30))


class TestCrossings(unittest.TestCase):
    def test_simple_rise_and_fall(self):
        pts = [
            (dt("2026-12-20", "08:00"), 1.0),
            (dt("2026-12-20", "09:00"), 2.0),
            (dt("2026-12-20", "10:00"), 3.0),
            (dt("2026-12-20", "11:00"), 2.0),
            (dt("2026-12-20", "12:00"), 1.0),
        ]
        cross = threshold_crossings(pts, 2.0)
        self.assertEqual([c.kind for c in cross], ["rising", "falling"])
        # interpolation linéaire : montée exacte à 09:00, descente à 11:00
        self.assertEqual(cross[0].at, dt("2026-12-20", "09:00"))
        self.assertEqual(cross[1].at, dt("2026-12-20", "11:00"))

    def test_interpolated_crossing(self):
        pts = [
            (dt("2026-12-20", "08:00"), 1.0),
            (dt("2026-12-20", "10:00"), 3.0),  # croise 2.0 à mi-chemin -> 09:00
        ]
        cross = threshold_crossings(pts, 2.0)
        self.assertEqual(len(cross), 1)
        self.assertEqual(cross[0].kind, "rising")
        self.assertEqual(cross[0].at, dt("2026-12-20", "09:00"))

    def test_no_crossing(self):
        pts = [(dt("2026-12-20", "08:00"), 1.0), (dt("2026-12-20", "09:00"), 1.5)]
        self.assertEqual(threshold_crossings(pts, 2.0), [])


class TestWindows(unittest.TestCase):
    def test_window_above(self):
        pts = [
            (dt("2026-12-20", "08:00"), 1.0),
            (dt("2026-12-20", "09:00"), 2.0),
            (dt("2026-12-20", "10:00"), 3.0),
            (dt("2026-12-20", "11:00"), 2.0),
            (dt("2026-12-20", "12:00"), 1.0),
        ]
        wins = windows_above_threshold(pts, 2.0)
        self.assertEqual(len(wins), 1)
        self.assertEqual(wins[0].start, dt("2026-12-20", "09:00"))
        self.assertEqual(wins[0].end, dt("2026-12-20", "11:00"))

    def test_starts_above(self):
        pts = [
            (dt("2026-12-20", "08:00"), 2.5),
            (dt("2026-12-20", "09:00"), 3.0),
            (dt("2026-12-20", "10:00"), 1.0),
        ]
        wins = windows_above_threshold(pts, 2.0)
        self.assertEqual(len(wins), 1)
        self.assertEqual(wins[0].start, dt("2026-12-20", "08:00"))

    def test_ends_above(self):
        pts = [
            (dt("2026-12-20", "08:00"), 1.0),
            (dt("2026-12-20", "09:00"), 3.0),
            (dt("2026-12-20", "10:00"), 2.5),
        ]
        wins = windows_above_threshold(pts, 2.0)
        self.assertEqual(len(wins), 1)
        self.assertEqual(wins[0].end, dt("2026-12-20", "10:00"))


class TestIntersection(unittest.TestCase):
    def test_overlap(self):
        a = (dt("2026-12-20", "08:00"), dt("2026-12-20", "12:00"))
        b = (dt("2026-12-20", "10:00"), dt("2026-12-20", "14:00"))
        self.assertEqual(intersection(*a, *b), (dt("2026-12-20", "10:00"), dt("2026-12-20", "12:00")))

    def test_no_overlap(self):
        a = (dt("2026-12-20", "08:00"), dt("2026-12-20", "09:00"))
        b = (dt("2026-12-20", "10:00"), dt("2026-12-20", "11:00"))
        self.assertIsNone(intersection(*a, *b))


class TestLocalMaxima(unittest.TestCase):
    def test_one_max(self):
        pts = [
            (dt("2026-12-20", "08:00"), 1.0),
            (dt("2026-12-20", "09:00"), 3.0),
            (dt("2026-12-20", "10:00"), 1.0),
        ]
        m = local_maxima(pts)
        self.assertEqual(len(m), 1)
        self.assertEqual(m[0][0], dt("2026-12-20", "09:00"))

    def test_plateau_returns_single_middle_peak(self):
        base = dt("2026-12-25", "05:00")
        pts = [
            (base.replace(minute=20), 3.16),
            (base.replace(minute=25), 3.17),
            (base.replace(minute=30), 3.17),
            (base.replace(minute=35), 3.18),
            (base.replace(minute=40), 3.18),
            (base.replace(minute=45), 3.18),
            (base.replace(minute=50), 3.18),
            (base.replace(minute=55), 3.17),
            (base.replace(hour=6, minute=0), 3.16),
        ]
        maxs = local_maxima(pts)
        self.assertEqual(len(maxs), 1)
        self.assertIn(maxs[0][0].strftime("%H:%M"), {"05:40", "05:42", "05:43"})
        self.assertAlmostEqual(maxs[0][1], 3.18, places=2)


def _has_ephem():
    try:
        import ephem  # noqa: F401
        return True
    except Exception:
        return False


class TestComputeWindows(unittest.TestCase):
    def test_basic_window_with_hlt(self):
        # courbe simple au-dessus de 2m entre ~09:00 et ~11:00, pleine mer à 10:00
        day_points = {
            "2026-12-20": [
                ("06:00:00", 1.0), ("07:00:00", 1.5), ("08:00:00", 1.8),
                ("09:00:00", 2.2), ("10:00:00", 2.8), ("11:00:00", 2.1),
                ("12:00:00", 1.5), ("13:00:00", 1.0),
            ]
        }
        hlt = {"2026-12-20": [{"type": "tide.high", "time": "10:00", "height_m": 2.8, "coef": 50}]}
        res = compute_windows(
            day_points=day_points,
            high_tides_by_day=hlt,
            threshold=2.0,
            tz_name="America/Cayenne",
            latitude=5.22,
            longitude=-52.78,
            daylight_only=False,
        )
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]["date"], "2026-12-20")
        self.assertEqual(res[0]["high"], "10:00")
        self.assertEqual(len(res[0]["thresholds"]), 1)
        t = res[0]["thresholds"][0]
        self.assertTrue(t["reached"])
        self.assertTrue(t["start"] < res[0]["high"] < t["end"])

    @unittest.skipUnless(_has_ephem(), "ephem non installé")
    def test_daylight_filter_excludes_night(self):
        # pleine mer de nuit (03:00) -> doit être exclue si daylight_only
        day_points = {
            "2026-12-20": [
                ("01:00:00", 1.0), ("02:00:00", 2.1), ("03:00:00", 2.8),
                ("04:00:00", 2.1), ("05:00:00", 1.0),
            ]
        }
        hlt = {"2026-12-20": [{"type": "tide.high", "time": "03:00", "height_m": 2.8, "coef": 50}]}
        res = compute_windows(
            day_points=day_points,
            high_tides_by_day=hlt,
            threshold=2.0,
            tz_name="America/Cayenne",
            latitude=5.22,
            longitude=-52.78,
            daylight_only=True,
        )
        self.assertEqual(res, [])

    @unittest.skipUnless(_has_ephem(), "ephem non installé")
    def test_daylight_filter_keeps_day(self):
        day_points = {
            "2026-12-20": [
                ("10:00:00", 1.0), ("11:00:00", 2.2), ("12:00:00", 2.8),
                ("13:00:00", 2.1), ("14:00:00", 1.0),
            ]
        }
        hlt = {"2026-12-20": [{"type": "tide.high", "time": "12:00", "height_m": 2.8, "coef": 50}]}
        res = compute_windows(
            day_points=day_points,
            high_tides_by_day=hlt,
            threshold=2.0,
            tz_name="America/Cayenne",
            latitude=5.22,
            longitude=-52.78,
            daylight_only=True,
        )
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]["high"], "12:00")
        self.assertTrue(res[0]["thresholds"][0]["reached"])

    def test_multiple_thresholds_some_not_reached(self):
        # Pleine mer à 2.8 m : 2.0 et 2.5 atteints, 3.0 non atteint.
        day_points = {
            "2026-12-20": [
                ("06:00:00", 1.0),
                ("07:00:00", 1.5),
                ("08:00:00", 1.9),
                ("09:00:00", 2.2),
                ("10:00:00", 2.8),
                ("11:00:00", 2.2),
                ("12:00:00", 1.8),
                ("13:00:00", 1.0),
            ]
        }
        hlt = {"2026-12-20": [{"type": "tide.high", "time": "10:00", "height_m": 2.8, "coef": 50}]}
        res = compute_windows(
            day_points=day_points,
            high_tides_by_day=hlt,
            thresholds=[2.0, 2.5, 3.0],
            tz_name="America/Cayenne",
            latitude=5.22,
            longitude=-52.78,
            daylight_only=False,
        )
        self.assertEqual(len(res), 1)
        by_m = {t["m"]: t for t in res[0]["thresholds"]}
        self.assertEqual(set(by_m), {2.0, 2.5, 3.0})

        self.assertTrue(by_m[2.0]["reached"])
        self.assertTrue(by_m[2.5]["reached"])
        self.assertFalse(by_m[3.0]["reached"])
        self.assertIsNone(by_m[3.0]["start"])
        self.assertIsNone(by_m[3.0]["end"])
        # plus le seuil est haut, plus le créneau est resserré
        self.assertLess(by_m[2.0]["start"], by_m[2.5]["start"])
        self.assertGreater(by_m[2.0]["end"], by_m[2.5]["end"])

    def test_all_thresholds_reached(self):
        day_points = {
            "2026-12-20": [
                ("08:00:00", 1.0),
                ("09:00:00", 2.2),
                ("10:00:00", 3.4),
                ("11:00:00", 2.1),
                ("12:00:00", 1.0),
            ]
        }
        hlt = {"2026-12-20": [{"type": "tide.high", "time": "10:00", "height_m": 3.4, "coef": 50}]}
        res = compute_windows(
            day_points=day_points,
            high_tides_by_day=hlt,
            thresholds=[2.0, 2.5, 3.0],
            tz_name="America/Cayenne",
            latitude=5.22,
            longitude=-52.78,
            daylight_only=False,
        )
        by_m = {t["m"]: t for t in res[0]["thresholds"]}
        self.assertTrue(all(by_m[m]["reached"] for m in (2.0, 2.5, 3.0)))

    def test_no_threshold_reached_excludes_slot(self):
        # Max à 1.8 m : aucun seuil atteint => aucun créneau.
        day_points = {
            "2026-12-20": [
                ("08:00:00", 1.0),
                ("09:00:00", 1.5),
                ("10:00:00", 1.8),
                ("11:00:00", 1.4),
                ("12:00:00", 1.0),
            ]
        }
        hlt = {"2026-12-20": [{"type": "tide.high", "time": "10:00", "height_m": 1.8, "coef": 50}]}
        res = compute_windows(
            day_points=day_points,
            high_tides_by_day=hlt,
            thresholds=[2.0, 2.5, 3.0],
            tz_name="America/Cayenne",
            latitude=5.22,
            longitude=-52.78,
            daylight_only=False,
        )
        self.assertEqual(res, [])

    def test_high_tide_just_after_midnight_not_split(self):
        # HM réelle à 00:30 le 21, fenêtre >=2m commence la veille (~22:30)
        # et finit le 21 (~02:30). L'ancien calcul par-jour créait un faux
        # créneau "HM 00:00" le 20 et tronquait le 21.
        def h20(h, m):
            t = h + m / 60
            return 1.0 + 2.0 * max(0.0, 1.0 - abs(t - 23.5) / 2.5)

        def h21(h, m):
            t = h + m / 60
            return 1.0 + 2.0 * max(0.0, 1.0 - abs(t - 0.5) / 2.5)

        day_points = {
            "2026-12-20": [(f"{h:02d}:{m:02d}:00", round(h20(h, m), 3))
                           for h in range(24) for m in (0, 30)],
            "2026-12-21": [(f"{h:02d}:{m:02d}:00", round(h21(h, m), 3))
                           for h in range(24) for m in (0, 30)],
        }
        hlt = {
            "2026-12-20": [],
            "2026-12-21": [{"type": "tide.high", "time": "00:30", "height_m": 3.0, "coef": 80}],
        }
        res = compute_windows(
            day_points=day_points,
            high_tides_by_day=hlt,
            threshold=2.0,
            tz_name="America/Cayenne",
            latitude=5.22,
            longitude=-52.78,
            daylight_only=False,
        )
        # Une seule HM réelle, ancrée le 21 (pas de fantôme 00:00 le 20)
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]["date"], "2026-12-21")
        self.assertEqual(res[0]["high"], "00:30")
        t = res[0]["thresholds"][0]
        self.assertTrue(t["reached"])
        # la fenêtre doit remonter la veille, pas être tronquée à minuit
        self.assertTrue(t["start_iso"].startswith("2026-12-20T"))
        self.assertTrue(t["end_iso"].startswith("2026-12-21T"))
        self.assertEqual(t["start"], "22:15")
        self.assertEqual(t["end"], "01:45")

    def test_high_tide_just_before_midnight_not_split(self):
        # HM réelle à 23:30 le 20, fenêtre finit le 21.
        def h20(h, m):
            t = h + m / 60
            return 1.0 + 2.0 * max(0.0, 1.0 - abs(t - 23.5) / 2.5)

        def h21(h, m):
            t = h + m / 60
            return 1.0 + 2.0 * max(0.0, 1.0 - abs(t - 0.5) / 2.5)

        day_points = {
            "2026-12-20": [(f"{h:02d}:{m:02d}:00", round(h20(h, m), 3))
                           for h in range(24) for m in (0, 30)],
            "2026-12-21": [(f"{h:02d}:{m:02d}:00", round(h21(h, m), 3))
                           for h in range(24) for m in (0, 30)],
        }
        hlt = {
            "2026-12-20": [{"type": "tide.high", "time": "23:30", "height_m": 3.0, "coef": 80}],
            "2026-12-21": [],
        }
        res = compute_windows(
            day_points=day_points,
            high_tides_by_day=hlt,
            threshold=2.0,
            tz_name="America/Cayenne",
            latitude=5.22,
            longitude=-52.78,
            daylight_only=False,
        )
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]["date"], "2026-12-20")
        self.assertEqual(res[0]["high"], "23:30")
        t = res[0]["thresholds"][0]
        self.assertTrue(t["reached"])
        # la fenêtre doit se poursuivre le lendemain, pas tronquée à 23:30
        self.assertTrue(t["start_iso"].startswith("2026-12-20T"))
        self.assertTrue(t["end_iso"].startswith("2026-12-21T"))
        self.assertEqual(t["start"], "22:15")
        self.assertEqual(t["end"], "01:45")



    def test_high_tide_before_sunrise_keeps_real_high_time(self):
        # Pleine mer réelle avant le lever du soleil: le créneau jour commence au lever,
        # mais l'heure de HM affichée doit rester la vraie HM.
        day = "2026-12-25"
        points = {
            day: [
                ("04:00:00", 1.5),
                ("05:00:00", 2.8),
                ("05:40:00", 3.18),
                ("06:20:00", 2.9),
                ("07:00:00", 2.4),
                ("08:00:00", 1.8),
                ("09:00:00", 1.2),
            ]
        }
        res = compute_windows(
            day_points=points,
            high_tides_by_day=None,
            thresholds=[2.0, 2.5],
            tz_name="America/Cayenne",
            latitude=5.22,
            longitude=-52.78,
            daylight_only=True,
        )
        morning = [r for r in res if r["date"] == day and r["high"] and r["high"] < "12:00"]
        self.assertTrue(morning, res)
        slot = morning[0]
        self.assertIn(slot["high"], {"05:40", "05:42", "05:43"})
        self.assertTrue(slot["thresholds"][0]["start"] >= "06:36")
        self.assertTrue(slot["thresholds"][0]["reached"])

    def test_fallback_plateau_gives_single_high_not_duplicated(self):
        day = "2026-12-25"
        points = {
            day: [
                ("04:30:00", 2.6),
                ("05:00:00", 3.09),
                ("05:20:00", 3.16),
                ("05:30:00", 3.17),
                ("05:35:00", 3.18),
                ("05:40:00", 3.18),
                ("05:45:00", 3.18),
                ("05:50:00", 3.18),
                ("06:00:00", 3.16),
                ("06:30:00", 3.06),
                ("07:00:00", 2.90),
                ("08:00:00", 2.40),
                ("09:00:00", 1.80),
                ("12:00:00", 1.00),
            ]
        }
        res = compute_windows(
            day_points=points,
            high_tides_by_day=None,
            thresholds=[2.0],
            tz_name="America/Cayenne",
            latitude=5.22,
            longitude=-52.78,
            daylight_only=False,
        )
        highs = [r["high"] for r in res if r["date"] == day]
        self.assertEqual(len(highs), 1)
        self.assertIn(highs[0], {"05:40", "05:42", "05:43"})
    def test_official_hlt_before_sunrise_is_preserved(self):
        # Référence SHOM ILES_DU_SALUT 2026-12-25: HM officielle 05:41 (avant lever ~06:36).
        day = "2026-12-25"
        points = {
            day: [
                ("04:00:00", 1.5), ("05:00:00", 2.8), ("05:40:00", 3.18),
                ("06:20:00", 2.9), ("07:00:00", 2.4), ("08:00:00", 1.8),
                ("09:00:00", 1.2),
            ]
        }
        hlt = {day: [{"type": "tide.high", "time": "05:41", "height_m": 3.18, "coef": 97}]}
        res = compute_windows(
            day_points=points,
            high_tides_by_day=hlt,
            thresholds=[2.0, 2.5],
            tz_name="America/Cayenne",
            latitude=5.22,
            longitude=-52.78,
            daylight_only=True,
        )
        morning = [r for r in res if r["date"] == day]
        self.assertEqual(len(morning), 1)
        self.assertEqual(morning[0]["high"], "05:41")
        self.assertTrue(morning[0]["thresholds"][0]["start"] >= "06:36")


class TestMinNavigableDuration(unittest.TestCase):
    @staticmethod
    def _compute(points_rows, *, min_navigable_minutes=None):
        day = "2026-12-20"
        day_points = {day: [(hm, v) for hm, v in points_rows]}
        hlt = {day: [{"type": "tide.high", "time": "09:40", "height_m": 3.0, "coef": 60}]}
        return compute_windows(
            day_points=day_points,
            high_tides_by_day=hlt,
            thresholds=[2.0, 2.5],
            tz_name="America/Cayenne",
            latitude=5.22,
            longitude=-52.78,
            daylight_only=False,
            min_navigable_minutes=min_navigable_minutes,
        )

    # fenêtre >= 2.0 m de 09:10 à 10:10 (60 min exactement)
    HOUR_POINTS = [
        ("09:00:00", 1.0), ("09:10:00", 2.0), ("09:40:00", 3.0),
        ("10:10:00", 2.0), ("10:20:00", 1.0),
    ]

    def test_shorter_window_is_filtered(self):
        res = self._compute(self.HOUR_POINTS, min_navigable_minutes=60)
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]["thresholds"][0]["start"], "09:10")
        self.assertEqual(res[0]["thresholds"][0]["end"], "10:10")

        res = self._compute(self.HOUR_POINTS, min_navigable_minutes=61)
        self.assertEqual(res, [])

    def test_no_filter_by_default(self):
        res = self._compute(self.HOUR_POINTS)
        self.assertEqual(len(res), 1)

    def test_short_window_removes_whole_slot(self):
        # fenêtre >= 2.0 m de 09:10 à 09:50 (40 min), 2.5 m de 09:20 à 09:40
        short = [
            ("09:00:00", 1.0), ("09:10:00", 2.0), ("09:20:00", 2.5),
            ("09:30:00", 3.0), ("09:40:00", 2.5), ("09:50:00", 2.0),
            ("10:00:00", 1.0),
        ]
        hlt = {"2026-12-20": [{"type": "tide.high", "time": "09:30", "height_m": 3.0, "coef": 60}]}
        base = dict(
            day_points={"2026-12-20": short},
            high_tides_by_day=hlt,
            thresholds=[2.0, 2.5],
            tz_name="America/Cayenne",
            latitude=5.22,
            longitude=-52.78,
            daylight_only=False,
        )
        self.assertEqual(len(compute_windows(**base)), 1)
        self.assertEqual(compute_windows(**base, min_navigable_minutes=60), [])
        # même avec une durée plus faible, on garde tout le slot (tous les seuils)
        kept = compute_windows(**base, min_navigable_minutes=40)
        self.assertEqual(len(kept), 1)
        self.assertEqual(len(kept[0]["thresholds"]), 2)

    def test_not_reached_low_threshold_is_filtered(self):
        low = [
            ("09:00:00", 1.0), ("09:30:00", 1.9), ("10:00:00", 1.0),
        ]
        hlt = {"2026-12-20": [{"type": "tide.high", "time": "09:30", "height_m": 1.9, "coef": 30}]}
        res = compute_windows(
            day_points={"2026-12-20": low},
            high_tides_by_day=hlt,
            thresholds=[2.0, 2.5],
            tz_name="America/Cayenne",
            latitude=5.22,
            longitude=-52.78,
            daylight_only=False,
            min_navigable_minutes=60,
        )
        self.assertEqual(res, [])


if __name__ == "__main__":
    unittest.main()
