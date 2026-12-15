import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app import app
from backend.config import CONFIG


class TestApiAndSecurity(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.orig = CONFIG.db_path, CONFIG.performance_mode
        CONFIG.db_path = Path(self.temp.name) / "db.sqlite"

    def tearDown(self):
        CONFIG.db_path, CONFIG.performance_mode = self.orig
        self.temp.cleanup()

    def test_health_and_providers(self):
        with TestClient(app, client=("127.0.0.1", 50000)) as client:
            r = client.get("/api/health")
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()["version"], "7.1.0")

            rp = client.get("/api/providers/status")
            self.assertEqual(rp.status_code, 200)
            self.assertGreaterEqual(len(rp.json()["providers"]), 4)

    def test_settings_validation_and_favorites(self):
        with TestClient(app, client=("127.0.0.1", 50000)) as client:
            bad = client.patch("/api/settings", json={"performance_mode": "INVALID_MODE"})
            self.assertEqual(bad.status_code, 422)

            ok = client.patch("/api/settings", json={"performance_mode": "ECO", "min_quality": 75})
            self.assertEqual(ok.status_code, 200)
            self.assertEqual(ok.json()["performanceMode"], "ECO")

            fav = client.post("/api/favorites/toggle", json={"team": "Arsenal"})
            self.assertEqual(fav.status_code, 200)
            self.assertIn(fav.json()["action"], ("added", "removed"))

    def test_lan_pin_guard(self):
        orig_lan, orig_pin = CONFIG.lan_mode, CONFIG.lan_pin
        try:
            with TestClient(app, client=("192.168.1.50", 50000)) as lan_client:
                CONFIG.lan_mode = False
                blocked = lan_client.get("/api/system/status")
                self.assertEqual(blocked.status_code, 403)

                CONFIG.lan_mode = True
                CONFIG.lan_pin = "2468"
                denied = lan_client.get("/api/system/status")
                self.assertEqual(denied.status_code, 401)
                allowed = lan_client.get("/api/system/status", headers={"X-PitchMind-Pin": "2468"})
                self.assertEqual(allowed.status_code, 200)
        finally:
            CONFIG.lan_mode = orig_lan
            CONFIG.lan_pin = orig_pin


if __name__ == "__main__":
    unittest.main()
