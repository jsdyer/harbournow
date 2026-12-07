from pathlib import Path
import unittest
from collector.app import load_config
from collector.model import classify, in_bbox

BASE = Path(__file__).resolve().parents[1] / "config/harbours.json"


class ExtraPorts(unittest.TestCase):
    def test_selection_and_unchanged_base(self):
        base = load_config(BASE)["harbours"]
        ports = load_config(BASE, "all")["harbours"]
        self.assertEqual(ports[:len(base)], base)
        self.assertEqual([p["id"] for p in load_config(BASE, "victoria, saint-john")["harbours"][-2:]], ["victoria", "saint-john"])
        for port in ports[len(base):]:
            for point in [port["center"], *port["boundary"]]:
                self.assertTrue(in_bbox(*point, port["subscription_bbox"]))
            lat, lon = port["center"]
            self.assertEqual(classify({"lat": lat, "lon": lon, "nav_status": 1}, port), (True, False), port["id"])
        for invalid in ["unknown", "all,hamilton", "victoria,victoria"]:
            with self.assertRaises(ValueError):
                load_config(BASE, invalid)
