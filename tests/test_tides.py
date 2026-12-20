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
        self.assertTrue(res[0]["start"] < res[0]["high"] < res[0]["end"])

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


if __name__ == "__main__":
    unittest.main()
