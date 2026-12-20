"""Test d'intégration contre la vraie API SHOM.

Ce test appelle l'API publique maree.shom.fr. Il échoue volontairement si
le contrat de l'API change (authentification PoW, endpoints, format réponse),
afin de détecter rapidement une rupture côté SHOM.

Note: on distingue une erreur de contrat (échec) d'un blocage WAF/réseau
temporaire (skip) pour éviter les faux rouges en CI.
"""

import os
import time
import unittest
from datetime import date

from shom import ShomClient, ShomError


HARBOR = "ILES_DU_SALUT"
DAY = date(2026, 6, 15)  # date fixe pour des prédictions stables
UTC_OFFSET = -3
DAYS = 1


def _is_waf_block(exc: ShomError) -> bool:
    msg = str(exc)
    return "HTTP 403" in msg and "Security Error" in msg


def _is_transient(exc: ShomError) -> bool:
    msg = str(exc)
    if _is_waf_block(exc):
        return True
    # erreurs réseau/timeout : pas un changement de contrat
    if "Erreur réseau" in msg:
        return True
    transient_markers = ["timed out", "timeout", "Temporary failure", "Name or service not known"]
    return any(m.lower() in msg.lower() for m in transient_markers)


def _call_with_retry(fn, *, attempts: int = 3, delay_s: float = 5.0):
    last = None
    for i in range(attempts):
        try:
            return fn()
        except ShomError as exc:
            last = exc
            if _is_transient(exc) and i < attempts - 1:
                time.sleep(delay_s * (i + 1))
                continue
            raise
    raise last  # pragma: no cover


@unittest.skipUnless(
    os.environ.get("SHOM_LIVE_TESTS", "1") == "1",
    "SHOM_LIVE_TESTS désactivé",
)
class TestShomLiveApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = ShomClient()

    def test_live_water_levels_contract(self):
        """Le endpoint wl doit renvoyer des hauteurs 5 min exploitables."""
        try:
            data = _call_with_retry(
                lambda: self.client.water_levels_5min(HARBOR, DAY, UTC_OFFSET, DAYS)
            )
        except ShomError as exc:
            if _is_transient(exc):
                self.skipTest(f"API SHOM indisponible temporairement: {exc}")
            self.fail(f"Contrat SHOM wl rompu (API changée ou indisponible): {exc}")

        self.assertIsInstance(data, dict)
        self.assertIn(DAY.isoformat(), data, "la date demandée doit être présente dans la réponse")

        points = data[DAY.isoformat()]
        self.assertIsInstance(points, list)
        # 24h / 5 min = 288 points attendus
        self.assertGreaterEqual(len(points), 280)
        self.assertLessEqual(len(points), 300)

        first_time, _first_h = points[0]
        last_time, _last_h = points[-1]
        self.assertRegex(first_time, r"^\d{2}:\d{2}(:\d{2})?$")
        self.assertRegex(last_time, r"^\d{2}:\d{2}(:\d{2})?$")
        self.assertTrue(first_time.startswith("00:0"))
        self.assertTrue(last_time.startswith("23:5"))

        for t, h in points[:10] + points[-10:]:
            self.assertIsInstance(t, str)
            self.assertIsInstance(h, float)
            self.assertRegex(t, r"^\d{2}:\d{2}(:\d{2})?$")
            # Hauteurs de marée réalistes pour les Îles du Salut (ordre du mètre)
            self.assertGreater(h, -1.0)
            self.assertLess(h, 6.0)

    def test_live_high_low_tides_contract(self):
        """Le endpoint hlt doit renvoyer des pleines/basses mers structurées."""
        try:
            data = _call_with_retry(
                lambda: self.client.high_low_tides(HARBOR, DAY, UTC_OFFSET, DAYS)
            )
        except ShomError as exc:
            if _is_transient(exc):
                self.skipTest(f"API SHOM indisponible temporairement: {exc}")
            self.fail(f"Contrat SHOM hlt rompu (API changée ou indisponible): {exc}")

        self.assertIsInstance(data, dict)
        self.assertIn(DAY.isoformat(), data)

        rows = data[DAY.isoformat()]
        self.assertIsInstance(rows, list)
        # En général 3 ou 4 événements marée haute/basse par jour
        self.assertGreaterEqual(len(rows), 3)
        self.assertLessEqual(len(rows), 5)

        kinds = {row["type"] for row in rows}
        self.assertIn("tide.high", kinds)
        self.assertIn("tide.low", kinds)

        for row in rows:
            self.assertIn(row["type"], {"tide.high", "tide.low"})
            self.assertRegex(str(row["time"]), r"^\d{2}:\d{2}$")
            self.assertIsInstance(row["height_m"], float)
            self.assertGreater(row["height_m"], -1.0)
            self.assertLess(row["height_m"], 6.0)
            # coef présent sur les pleines mers (peut être None selon le port/date)
            self.assertIn("coef", row)


if __name__ == "__main__":
    unittest.main()
