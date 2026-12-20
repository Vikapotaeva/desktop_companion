import unittest
from datetime import datetime, timezone
from unittest.mock import Mock

from application.tracker_facade import MonitoringFacade
from domain.models import ActivitySnapshot, AppCategory


class ClassificationTests(unittest.TestCase):
    def setUp(self):
        self.facade = MonitoringFacade(monitor=Mock(), repository=Mock())
        self.facade._rules = {
            "youtube.com": AppCategory.DISTRACTING,
            "wikipedia.org": AppCategory.PRODUCTIVE,
            "music.youtube.com": AppCategory.NEUTRAL,
            "com.microsoft.VSCode": AppCategory.PRODUCTIVE,
        }

    def classify(self, domain=None, bundle_id="com.apple.Safari"):
        snapshot = ActivitySnapshot(
            timestamp=datetime.now(timezone.utc),
            bundle_id=bundle_id,
            domain=domain,
        )
        return self.facade._classify_snapshot(snapshot)

    def test_exact_domain(self):
        self.assertEqual(self.classify("youtube.com"), AppCategory.DISTRACTING)

    def test_www_prefix(self):
        self.assertEqual(self.classify("www.youtube.com"), AppCategory.DISTRACTING)

    def test_subdomain(self):
        self.assertEqual(self.classify("ru.wikipedia.org"), AppCategory.PRODUCTIVE)

    def test_specific_rule_wins(self):
        self.assertEqual(self.classify("music.youtube.com"), AppCategory.NEUTRAL)

    def test_nested_subdomain(self):
        self.assertEqual(self.classify("a.music.youtube.com"), AppCategory.NEUTRAL)

    def test_unrelated_domain(self):
        self.assertEqual(self.classify("youtube.com.example.org"), AppCategory.NEUTRAL)

    def test_partial_label_does_not_match(self):
        self.assertEqual(self.classify("notyoutube.com"), AppCategory.NEUTRAL)

    def test_unknown_domain(self):
        self.assertEqual(self.classify("example.org"), AppCategory.NEUTRAL)

    def test_application_bundle_id(self):
        self.assertEqual(
            self.classify(bundle_id="com.microsoft.VSCode"), AppCategory.PRODUCTIVE
        )

    def test_domain_takes_priority_over_browser(self):
        self.facade._rules["com.apple.Safari"] = AppCategory.PRODUCTIVE
        self.assertEqual(
            self.classify("youtube.com", "com.apple.Safari"),
            AppCategory.DISTRACTING,
        )


if __name__ == "__main__":
    unittest.main()
