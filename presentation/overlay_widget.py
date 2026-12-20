import ctypes
import logging
from abc import ABCMeta
from pathlib import Path
from typing import Dict, Optional

from PyQt6.QtCore import (
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    Qt,
    QTimer,
    pyqtSignal,
)
from PyQt6.QtGui import QMouseEvent, QPixmap
from PyQt6.QtWidgets import QApplication, QLabel, QWidget

from domain.interfaces import IMoodObserver
from domain.models import CompanionMood

SPRITE_SIZE_PX = 160
BOUNCE_OFFSET_PX = 10
BOUNCE_DURATION_MS = 450
SCREEN_MARGIN_PX = 24
DRAG_THRESHOLD_PX = 5
PET_HAPPY_DURATION_MS = 3000

MOOD_FILENAMES: Dict[CompanionMood, str] = {
    CompanionMood.HAPPY: "happy.png",
    CompanionMood.SAD: "sad.png",
    CompanionMood.SLEEPING: "sleep.png",
    CompanionMood.NEUTRAL: "neutral.png",
}

logger = logging.getLogger(__name__)


class _QtABCMeta(type(QWidget), ABCMeta):  # type: ignore[misc]
    """Объединенный метакласс для совместного наследования QWidget и ABC."""


class CharacterOverlayWidget(QWidget, IMoodObserver, metaclass=_QtABCMeta):
    """Прозрачное окно поверх всех окон с PNG-спрайтом и реакцией на клики."""

    _mood_changed_signal = pyqtSignal(object)

    def __init__(self, assets_dir: Path) -> None:
        super().__init__()
        self._assets_dir = assets_dir
        self._drag_offset: Optional[QPoint] = None
        self._press_global_pos: Optional[QPoint] = None
        self._is_dragging = False

        self._tracker_mood: CompanionMood = CompanionMood.NEUTRAL
        self._manual_sleep = False
        self._is_petting = False

        self._pixmaps: Dict[CompanionMood, QPixmap] = self._load_pixmaps()

        self._configure_window()
        self._sprite_label = self._create_sprite_label()
        self._bounce_animation = self._create_bounce_animation()

        self._pet_timer = QTimer(self)
        self._pet_timer.setSingleShot(True)
        self._pet_timer.timeout.connect(self._end_pet_reaction)

        self._mood_changed_signal.connect(self._on_tracker_mood_received)
        self._render_mood(CompanionMood.NEUTRAL)
        self._move_to_bottom_right()

    def on_mood_changed(self, new_mood: CompanionMood) -> None:
        """Реализация IMoodObserver: передает событие от трекера в главный поток."""
        self._mood_changed_signal.emit(new_mood)

    def showEvent(self, event) -> None:  # type: ignore[override]
        """Настроить окно при первом отображении."""
        super().showEvent(event)
        self._enable_macos_all_spaces()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Запомнить начальную позицию указателя."""
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.globalPosition().toPoint()
            self._press_global_pos = pos
            self._drag_offset = pos - self.frameGeometry().topLeft()
            self._is_dragging = False

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        """Переместить персонажа при перетаскивании."""
        if self._drag_offset is None or not (event.buttons() & Qt.MouseButton.LeftButton):
            return

        current_pos = event.globalPosition().toPoint()
        if (
            self._press_global_pos is not None
            and (current_pos - self._press_global_pos).manhattanLength() > DRAG_THRESHOLD_PX
        ):
            self._is_dragging = True

        if self._is_dragging:
            self.move(current_pos - self._drag_offset)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        """Завершить перетаскивание или обработать клик."""
        if event.button() == Qt.MouseButton.LeftButton and not self._is_dragging:
            self._trigger_pet_reaction()

        self._drag_offset = None
        self._press_global_pos = None
        self._is_dragging = False

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        """Двойной клик укладывает енота спать или будит его."""
        if event.button() == Qt.MouseButton.LeftButton:
            self._pet_timer.stop()
            self._is_petting = False
            self._manual_sleep = not self._manual_sleep

            if self._manual_sleep:
                self._render_mood(CompanionMood.SLEEPING)
            else:
                self._render_mood(self._tracker_mood)

    def _trigger_pet_reaction(self) -> None:
        """Одиночный клик: енот просыпается (если спал) и радуется 3 секунды."""
        self._manual_sleep = False
        self._is_petting = True
        self._render_mood(CompanionMood.HAPPY)
        self._pet_timer.start(PET_HAPPY_DURATION_MS)

    def _end_pet_reaction(self) -> None:
        self._is_petting = False
        target = CompanionMood.SLEEPING if self._manual_sleep else self._tracker_mood
        self._render_mood(target)

    def _on_tracker_mood_received(self, new_mood: CompanionMood) -> None:
        self._tracker_mood = new_mood
        if not self._manual_sleep and not self._is_petting:
            self._render_mood(new_mood)

    def _configure_window(self) -> None:
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFixedSize(SPRITE_SIZE_PX, SPRITE_SIZE_PX + BOUNCE_OFFSET_PX)

    def _enable_macos_all_spaces(self) -> None:
        """Закрепить окно поверх всех окон и рабочих столов macOS."""
        try:
            import objc
            from AppKit import (
                NSFloatingWindowLevel,
                NSWindowCollectionBehaviorCanJoinAllSpaces,
                NSWindowCollectionBehaviorFullScreenAuxiliary,
            )

            ns_view = objc.objc_object(
                c_void_p=ctypes.c_void_p(int(self.winId())))
            ns_window = ns_view.window()
            if ns_window is not None:
                ns_window.setLevel_(NSFloatingWindowLevel)
                ns_window.setHidesOnDeactivate_(False)
                ns_window.setCollectionBehavior_(
                    NSWindowCollectionBehaviorCanJoinAllSpaces
                    | NSWindowCollectionBehaviorFullScreenAuxiliary
                )
        except Exception:
            logger.debug(
                "Не удалось применить настройки NSWindow", exc_info=True)

    def _create_sprite_label(self) -> QLabel:
        label = QLabel(self)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setFixedSize(SPRITE_SIZE_PX, SPRITE_SIZE_PX)
        label.move(0, BOUNCE_OFFSET_PX)
        return label

    def _create_bounce_animation(self) -> QPropertyAnimation:
        animation = QPropertyAnimation(self._sprite_label, b"pos", self)
        animation.setDuration(BOUNCE_DURATION_MS)
        animation.setStartValue(QPoint(0, BOUNCE_OFFSET_PX))
        animation.setKeyValueAt(0.5, QPoint(0, 0))
        animation.setEndValue(QPoint(0, BOUNCE_OFFSET_PX))
        animation.setEasingCurve(QEasingCurve.Type.InOutQuad)
        return animation

    def _load_pixmaps(self) -> Dict[CompanionMood, QPixmap]:
        loaded: Dict[CompanionMood, QPixmap] = {}
        for mood, filename in MOOD_FILENAMES.items():
            path = self._assets_dir / filename
            pixmap = QPixmap(str(path))
            if pixmap.isNull():
                logger.warning("Спрайт не найден: %s", path)
                continue
            loaded[mood] = pixmap.scaled(
                SPRITE_SIZE_PX,
                SPRITE_SIZE_PX,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        return loaded

    def _render_mood(self, mood: CompanionMood) -> None:
        pixmap = self._pixmaps.get(mood)
        if pixmap is not None:
            self._sprite_label.setPixmap(pixmap)
            self._sprite_label.setText("")
        else:
            self._sprite_label.setPixmap(QPixmap())
            self._sprite_label.setText(mood.value.upper())

        self._bounce_animation.stop()
        self._bounce_animation.start()

    def _move_to_bottom_right(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        geometry = screen.availableGeometry()
        x = geometry.right() - self.width() - SCREEN_MARGIN_PX
        y = geometry.bottom() - self.height() - SCREEN_MARGIN_PX
        self.move(x, y)
