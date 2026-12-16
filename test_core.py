import unittest
from datetime import datetime, timedelta

import core

NOW = datetime(2026, 1, 1, 3, 0)


def series(*temps, step=5, end=NOW):
    n = len(temps)
    return [{"ts": end - timedelta(minutes=step * (n - 1 - i)), "temp": t, "humidity": 80} for i, t in enumerate(temps)]


class Rules(unittest.TestCase):
    def test_fast_fall_alerts_before_threshold(self):
        r = core.evaluate(series(12.0, 11.67, 11.33, 11.0), NOW, "tomato")
        self.assertEqual(r["status"], "falling")
        self.assertAlmostEqual(r["rate"], -4.0, delta=0.1)
        self.assertLessEqual(r["eta_min"], 60)

    def test_slow_fall_is_quiet(self):
        self.assertEqual(core.evaluate(series(14.2, 14.1, 14.0), NOW)["status"], "ok")

    def test_frost(self):
        self.assertEqual(core.evaluate(series(8.1, 7.9), NOW)["status"], "frost")

    def test_frozen_sensor_is_alarm_even_if_warm(self):
        r = core.evaluate(series(14.0, 14.0, end=NOW - timedelta(minutes=12)), NOW)
        self.assertEqual((r["status"], r["age_min"], r["temp"]), ("stale", 12, 14.0))

    def test_no_data(self):
        self.assertEqual(core.evaluate([], NOW)["status"], "stale")

    def test_short_span_gives_no_rate(self):
        self.assertIsNone(core.evaluate(series(12.0, 11.0, step=1), NOW)["rate"])

    def test_crop_threshold(self):
        self.assertEqual(core.evaluate(series(11.0, 11.0), NOW, "cucumber")["status"], "frost")

    def test_dew_point(self):
        self.assertAlmostEqual(core.dew_point(20, 100), 20.0, delta=0.1)
        self.assertAlmostEqual(core.dew_point(20, 50), 9.3, delta=0.2)

    def test_sample(self):
        now, sensors = core.load_sample("sample_data/night.json")
        got = [core.evaluate(s["readings"], now, s["crop"])["status"] for s in sensors]
        self.assertEqual(got, ["falling", "stale", "ok"])


if __name__ == "__main__":
    unittest.main()
