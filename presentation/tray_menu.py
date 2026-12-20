from pathlib import Path
from typing import Callable, Optional

from PyQt6.QtGui import QAction, QIcon
from PyQt6.QtWidgets import QApplication, QMenu, QStyle, QSystemTrayIcon

from application.tracker_facade import MonitoringFacade

TRAY_TOOLTIP = "Desktop Companion — трекер продуктивности"


class SystemTrayController:
    """Управление иконкой и контекстным меню в верхнем баре macOS."""

    def __init__(
        self,
        facade: MonitoringFacade,
        on_open_analytics: Callable[[], None],
        on_quit: Callable[[], None],
        icon_path: Optional[Path] = None,
    ) -> None:
        self._facade = facade
        self._on_open_analytics = on_open_analytics
        self._on_quit = on_quit

        self._tray_icon = QSystemTrayIcon(self._resolve_icon(icon_path))
        self._tray_icon.setToolTip(TRAY_TOOLTIP)

        self._menu = self._build_menu()
        self._tray_icon.setContextMenu(self._menu)

    def show(self) -> None:
        """Показать значок в системном меню."""
        self._tray_icon.show()

    def hide(self) -> None:
        """Скрыть значок системного меню."""
        self._tray_icon.hide()

    def _build_menu(self) -> QMenu:
        menu = QMenu()

        stats_action = QAction("Открыть статистику", menu)
        stats_action.triggered.connect(self._on_open_analytics)
        menu.addAction(stats_action)

        pause_action = QAction("Пауза трекинга", menu)
        pause_action.setCheckable(True)
        pause_action.toggled.connect(self._toggle_pause)
        menu.addAction(pause_action)

        menu.addSeparator()

        quit_action = QAction("Выход", menu)
        quit_action.triggered.connect(self._on_quit)
        menu.addAction(quit_action)

        return menu

    def _toggle_pause(self, is_paused: bool) -> None:
        if is_paused:
            self._facade.pause()
        else:
            self._facade.resume()

    @staticmethod
    def _resolve_icon(icon_path: Optional[Path]) -> QIcon:
        if icon_path is not None and icon_path.exists():
            return QIcon(str(icon_path))
        style = QApplication.style()
        return style.standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
