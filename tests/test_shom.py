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


if __name__ == "__main__":
    unittest.main()
