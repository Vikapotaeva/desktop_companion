import logging
import threading
from datetime import date
from typing import Dict, Optional

from domain.interfaces import IActivityRepository, IMoodObserver, ISystemMonitor
from domain.models import ActivitySnapshot, AppCategory, DailySummary
from domain.states import IDLE_SLEEP_THRESHOLD_SEC, CompanionContext

DEFAULT_POLL_INTERVAL_SEC = 3.0

logger = logging.getLogger(__name__)


class MonitoringFacade:
    """Фасад, координирующий трекинг, запись в БД и реакции персонажа."""

    def __init__(
        self,
        monitor: ISystemMonitor,
        repository: IActivityRepository,
        context: Optional[CompanionContext] = None,
        poll_interval_sec: float = DEFAULT_POLL_INTERVAL_SEC,
    ) -> None:
        self._monitor = monitor
        self._repository = repository
        self._context = context or CompanionContext()
        self._poll_interval_sec = poll_interval_sec

        self._rules: Dict[str, AppCategory] = {}
        self._tick_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._worker_thread: Optional[threading.Thread] = None

    def attach_observer(self, observer: IMoodObserver) -> None:
        """Подписать компонент UI на смену настроения персонажа."""
        self._context.attach(observer)

    def detach_observer(self, observer: IMoodObserver) -> None:
        """Отписать компонент UI от уведомлений."""
        self._context.detach(observer)

    def start(self) -> None:
        """Инициализировать БД, загрузить правила и запустить фоновый цикл."""
        if self._worker_thread is not None and self._worker_thread.is_alive():
            return

        self._repository.initialize_schema()
        self._rules = self._repository.load_rules()

        self._stop_event.clear()
        self._pause_event.clear()
        self._worker_thread = threading.Thread(
            target=self._run_loop,
            name="ActivityTrackerThread",
            daemon=True,
        )
        self._worker_thread.start()

    def pause(self) -> None:
        """Поставить трекинг на паузу (например, из меню-бара)."""
        with self._tick_lock:
            self._pause_event.set()
            self._repository.end_session()

    def resume(self) -> None:
        """Возобновить трекинг после паузы."""
        with self._tick_lock:
            self._pause_event.clear()

    def stop(self) -> None:
        """Корректно остановить фоновый поток и закрыть пул БД."""
        self._stop_event.set()
        if self._worker_thread is not None:
            self._worker_thread.join(timeout=self._poll_interval_sec + 1.0)
        if self._worker_thread is not None and self._worker_thread.is_alive():
            logger.warning("Поток мониторинга ещё завершает работу")
            return
        self._repository.end_session()
        self._repository.close()

    def reload_rules(self) -> None:
        """Обновить кэш правил категоризации из базы данных."""
        self._rules = self._repository.load_rules()

    def get_today_summary(self) -> DailySummary:
        """Получить сводку за текущий день для окна аналитики."""
        return self._repository.get_daily_summary(date.today())

    def execute_single_tick(self) -> None:
        """Один шаг опроса: выделен отдельно для простоты юнит-тестирования."""
        snapshot = self._monitor.get_current_snapshot()
        category = self._classify_snapshot(snapshot)
        is_idle = snapshot.idle_seconds >= IDLE_SLEEP_THRESHOLD_SEC

        self._repository.record_activity(snapshot, category, is_idle)
        self._context.process_tick(snapshot, category, self._poll_interval_sec)

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            with self._tick_lock:
                if not self._pause_event.is_set() and not self._stop_event.is_set():
                    try:
                        self.execute_single_tick()
                    except Exception:
                        logger.exception("Ошибка на тике мониторинга активности")
            # wait() позволяет мгновенно прервать ожидание при вызове stop()
            self._stop_event.wait(timeout=self._poll_interval_sec)

    def _classify_snapshot(self, snapshot: ActivitySnapshot) -> AppCategory:
        """Определить категорию: домен сайта имеет приоритет над самим браузером."""
        if snapshot.domain:
            domain = snapshot.domain.lower().removeprefix("www.").rstrip(".")
            domain_rules = {
                pattern.lower().removeprefix("www.").rstrip("."): category
                for pattern, category in self._rules.items()
            }
            candidate = domain
            while candidate:
                if candidate in domain_rules:
                    return domain_rules[candidate]
                if "." not in candidate:
                    break
                candidate = candidate.split(".", 1)[1]
        if snapshot.bundle_id in self._rules:
            return self._rules[snapshot.bundle_id]
        return AppCategory.NEUTRAL
