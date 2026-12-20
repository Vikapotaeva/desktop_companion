import logging
import subprocess
from datetime import datetime, timezone
from typing import Dict, Optional, Tuple
from urllib.parse import urlparse

import Quartz
from AppKit import NSWorkspace

from domain.interfaces import ISystemMonitor
from domain.models import ActivitySnapshot

APPLESCRIPT_TIMEOUT_SEC = 1.5
UNKNOWN_BUNDLE_ID = "unknown"

# Словарь AppleScript-команд
BROWSER_URL_SCRIPTS: Dict[str, str] = {
    "com.google.Chrome": (
        'tell application "Google Chrome" to get URL of active tab of front window'
    ),
    "com.apple.Safari": 'tell application "Safari" to get URL of current tab of front window',

    "company.thebrowser.Browser": (
        'tell application "Arc" to get URL of active tab of front window'
    ),
    "com.brave.Browser": (
        'tell application "Brave Browser" to get URL of active tab of front window'
    ),
}

logger = logging.getLogger(__name__)


class MacOSSystemAdapter(ISystemMonitor):
    """Адаптер для получения активного окна, URL вкладки и времени простоя в macOS."""

    def get_current_snapshot(self) -> ActivitySnapshot:
        """Собрать текущий снимок активности через нативные API macOS."""
        bundle_id, app_name = self._get_frontmost_app()
        domain = self._get_browser_domain(bundle_id)
        idle_seconds = self._get_idle_seconds()

        return ActivitySnapshot(
            timestamp=datetime.now(timezone.utc),
            bundle_id=bundle_id,
            app_name=app_name,
            domain=domain,
            idle_seconds=idle_seconds,
        )

    def _get_frontmost_app(self) -> Tuple[str, Optional[str]]:
        front_app = NSWorkspace.sharedWorkspace().frontmostApplication()
        if front_app is None:
            return UNKNOWN_BUNDLE_ID, None

        bundle_id = str(front_app.bundleIdentifier() or UNKNOWN_BUNDLE_ID)
        app_name = str(front_app.localizedName()
                       ) if front_app.localizedName() else None
        return bundle_id, app_name

    def _get_idle_seconds(self) -> float:
        idle = Quartz.CGEventSourceSecondsSinceLastEventType(
            Quartz.kCGEventSourceStateHIDSystemState,
            Quartz.kCGAnyInputEventType,
        )
        return float(idle)

    def _get_browser_domain(self, bundle_id: str) -> Optional[str]:
        script = BROWSER_URL_SCRIPTS.get(bundle_id)
        if not script:
            return None

        try:
            result = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True,
                text=True,
                timeout=APPLESCRIPT_TIMEOUT_SEC,
                check=False,
            )
        except subprocess.TimeoutExpired:
            logger.warning(
                "Таймаут AppleScript при чтении URL из %s", bundle_id)
            return None

        if result.returncode != 0:
            return None

        return self._extract_domain(result.stdout.strip())

    @staticmethod
    def _extract_domain(url: str) -> Optional[str]:
        if not url:
            return None
        parsed = urlparse(url)
        host = parsed.netloc.lower()
        return host.removeprefix("www.") or None
