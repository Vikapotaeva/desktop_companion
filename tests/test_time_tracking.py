import unittest
from datetime import date, datetime, timezone
from unittest.mock import Mock

from application.tracker_facade import MonitoringFacade
from infrastructure.postgres_repo import PostgresActivityRepository


class TimeTrackingTests(unittest.TestCase):
    def test_pause_ends_session(self):
        repository = Mock()
        facade = MonitoringFacade(monitor=Mock(), repository=repository)
        facade.pause()
        self.assertTrue(facade._pause_event.is_set())
        repository.end_session.assert_called_once()
        facade.resume()
        self.assertFalse(facade._pause_event.is_set())

    def test_end_session_clears_current_session(self):
        repository = PostgresActivityRepository.__new__(PostgresActivityRepository)
        repository._active_session_id = 42
        repository._last_session_key = ("app", None, False)
        repository.end_session()
        self.assertIsNone(repository._active_session_id)
        self.assertIsNone(repository._last_session_key)

    def test_day_bounds(self):
        start, end = PostgresActivityRepository._day_bounds(date(2026, 12, 20))
        self.assertEqual(start.date(), date(2026, 12, 20))
        self.assertEqual(end.date(), date(2026, 12, 21))
        self.assertEqual((start.hour, start.minute), (0, 0))
        self.assertEqual((end.hour, end.minute), (0, 0))


if __name__ == "__main__":
    unittest.main()
