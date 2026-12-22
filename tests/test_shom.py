import unittest

from shom import ShomClient


class TestPow(unittest.TestCase):
    def test_solve_pow_difficulty_1(self):
        # difficulty 1 => hash commence par "0"
        nonce = ShomClient.solve_pow("abc", 1)
        import hashlib
        h = hashlib.sha256(f"abc{nonce}".encode()).hexdigest()
        self.assertTrue(h.startswith("0"))
        self.assertGreater(nonce, 0)

    def test_solve_pow_difficulty_2(self):
        nonce = ShomClient.solve_pow("deadbeef", 2)
        import hashlib
        h = hashlib.sha256(f"deadbeef{nonce}".encode()).hexdigest()
        self.assertTrue(h.startswith("00"))


class TestNormalize(unittest.TestCase):
    def test_normalize_wl(self):
        data = {"2026-12-20": [["00:00:00", 2.5], ["00:05:00", 2.6]]}
        out = ShomClient._normalize_wl(data)
        self.assertEqual(out["2026-12-20"][0], ("00:00:00", 2.5))
        self.assertIsInstance(out["2026-12-20"][1][1], float)


class TestHighLowTides(unittest.TestCase):
    def test_single_day_requests_two_days_and_filters_result(self):
        """duration=1 est rejeté par l'API SHOM: on demande 2 jours puis on filtre."""
        from datetime import date

        client = ShomClient()
        calls = []

        def fake_request(method, path, *, params=None, payload=None, token=None):
            calls.append((path, dict(params or {})))
            return {
                "2026-12-25": [["tide.high", "05:41", "3.18", "97"]],
                "2026-12-26": [["tide.high", "06:30", "3.20", "99"]],
            }

        client._ensure_token = lambda: "fake-token"  # type: ignore[method-assign]
        client._request = fake_request  # type: ignore[method-assign]

        out = client.high_low_tides("ILES_DU_SALUT", date(2026, 12, 25), -3, 1)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1]["duration"], "2")
        self.assertEqual(calls[0][1]["date"], "2026-12-25")
        self.assertEqual(list(out.keys()), ["2026-12-25"])
        self.assertEqual(out["2026-12-25"][0]["time"], "05:41")

    def test_ten_days_is_chunked_without_single_day_chunk(self):
        from datetime import date

        client = ShomClient()
        calls = []

        def fake_request(method, path, *, params=None, payload=None, token=None):
            params = dict(params or {})
            calls.append(params)
            duration = int(params["duration"])
            d = date.fromisoformat(params["date"])
            return {
                (d + __import__("datetime").timedelta(days=i)).isoformat(): [
                    ["tide.high", "05:41", "3.18", "97"]
                ]
                for i in range(duration)
            }

        client._ensure_token = lambda: "fake-token"  # type: ignore[method-assign]
        client._request = fake_request  # type: ignore[method-assign]

        out = client.high_low_tides("ILES_DU_SALUT", date(2026, 12, 22), -3, 10)
        self.assertEqual(len(out), 10)
        self.assertTrue(all(int(c["duration"]) >= 2 for c in calls))
        self.assertTrue(all(int(c["duration"]) <= 8 for c in calls))


if __name__ == "__main__":
    unittest.main()
