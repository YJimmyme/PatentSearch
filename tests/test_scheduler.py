import unittest
from datetime import datetime

from patentsearch.scheduler import ScheduleError, next_run_time


class TestNextRunTime(unittest.TestCase):
    def test_daily_before_time(self):
        now = datetime(2026, 7, 16, 6, 0)
        nxt = next_run_time({"every": "daily", "at": "07:30"}, now)
        self.assertEqual(nxt, datetime(2026, 7, 16, 7, 30))

    def test_daily_after_time(self):
        now = datetime(2026, 7, 16, 8, 0)
        nxt = next_run_time({"every": "daily", "at": "07:30"}, now)
        self.assertEqual(nxt, datetime(2026, 7, 17, 7, 30))

    def test_weekly(self):
        now = datetime(2026, 7, 16, 8, 0)   # 週四
        nxt = next_run_time(
            {"every": "weekly", "weekday": "mon", "at": "09:00"}, now)
        self.assertEqual(nxt, datetime(2026, 7, 20, 9, 0))
        self.assertEqual(nxt.weekday(), 0)

    def test_interval(self):
        now = datetime(2026, 7, 16, 8, 0)
        nxt = next_run_time({"every": "6h"}, now)
        self.assertEqual(nxt, datetime(2026, 7, 16, 14, 0))

    def test_interval_minimum_guard(self):
        now = datetime(2026, 7, 16, 8, 0)
        nxt = next_run_time({"every": "1m"}, now)   # 低於 5 分鐘 → 5 分鐘
        self.assertEqual(nxt, datetime(2026, 7, 16, 8, 5))

    def test_invalid(self):
        with self.assertRaises(ScheduleError):
            next_run_time({"every": "fortnightly"}, datetime.now())
        with self.assertRaises(ScheduleError):
            next_run_time({"every": "daily", "at": "25:99x"}, datetime.now())


if __name__ == "__main__":
    unittest.main()
