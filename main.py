import logging
import os
import sys
from pathlib import Path

from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication

from application.tracker_facade import MonitoringFacade
from domain.states import CompanionContext
from infrastructure.macos_adapter import MacOSSystemAdapter
from infrastructure.postgres_repo import DatabaseConfig, PostgresActivityRepository
from presentation.analytics_window import AnalyticsWindow
from presentation.overlay_widget import CharacterOverlayWidget
from presentation.tray_menu import SystemTrayController

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
TRAY_ICON_PATH = ASSETS_DIR / "tray_icon.png"

DEFAULT_DB_HOST = "localhost"
DEFAULT_DB_PORT = 5432
DEFAULT_DB_NAME = "companion"
DEFAULT_DB_USER = "postgres"
DEFAULT_DB_PASSWORD = ""


def load_local_env() -> None:
    """Загрузить простые пары KEY=VALUE из .env без перезаписи окружения."""
    env_path = BASE_DIR / ".env"
    if not env_path.is_file():
        return

    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        key = key.strip()
        if not separator or not key:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        os.environ.setdefault(key, value)


def load_database_config() -> DatabaseConfig:
    """Загрузка параметров PostgreSQL из переменных окружения."""
    return DatabaseConfig(
        host=os.getenv("DB_HOST", DEFAULT_DB_HOST),
        port=int(os.getenv("DB_PORT", str(DEFAULT_DB_PORT))),
        dbname=os.getenv("DB_NAME", DEFAULT_DB_NAME),
        user=os.getenv("DB_USER", DEFAULT_DB_USER),
        password=os.getenv("DB_PASSWORD", DEFAULT_DB_PASSWORD),
    )


def configure_logging() -> None:
    """Настроить вывод журнала приложения."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def main() -> int:
    """Создать компоненты и запустить цикл Qt."""
    load_local_env()
    configure_logging()

    app = QApplication(sys.argv)
    app_icon_path = ASSETS_DIR / "pedro_dock.png"
    app.setWindowIcon(QIcon(str(app_icon_path)))
    from AppKit import NSApplication, NSImage
    dock_icon = NSImage.alloc().initWithContentsOfFile_(str(app_icon_path))
    if dock_icon is not None:
        NSApplication.sharedApplication().setApplicationIconImage_(dock_icon)
    # Приложение живет в трее и оверлее: закрытие окна статистики не должно его завершать
    app.setQuitOnLastWindowClosed(False)

    # 1. Инициализация слоя Infrastructure
    db_config = load_database_config()
    repository = PostgresActivityRepository(db_config)
    system_monitor = MacOSSystemAdapter()

    # 2. Инициализация слоя Domain и Application (внедрение зависимостей)
    companion_context = CompanionContext()
    facade = MonitoringFacade(
        monitor=system_monitor,
        repository=repository,
        context=companion_context,
    )

    # 3. Инициализация слоя Presentation и подписка на события (Observer)
    overlay = CharacterOverlayWidget(assets_dir=ASSETS_DIR)
    facade.attach_observer(overlay)

    analytics_window = AnalyticsWindow(
        summary_provider=facade.get_today_summary)

    def shutdown() -> None:
        """Остановить мониторинг и закрыть приложение."""
        tray.hide()
        overlay.close()
        facade.stop()
        app.quit()

    tray = SystemTrayController(
        facade=facade,
        on_open_analytics=analytics_window.show_and_refresh,
        on_quit=shutdown,
        icon_path=TRAY_ICON_PATH,
    )

    # 4. Запуск фонового трекера и UI
    facade.start()
    overlay.show()
    tray.show()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
