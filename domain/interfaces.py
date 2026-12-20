from abc import ABC, abstractmethod
from datetime import date
from typing import Dict

from domain.models import ActivitySnapshot, AppCategory, CompanionMood, DailySummary


class ISystemMonitor(ABC):
    """Контракт для получения данных об активном окне и бездействии ОС."""

    @abstractmethod
    def get_current_snapshot(self) -> ActivitySnapshot:
        """Собрать текущий снимок активности пользователя."""


class IActivityRepository(ABC):
    """Контракт хранилища правил и логов активности (паттерн Репозиторий)."""

    @abstractmethod
    def initialize_schema(self) -> None:
        """Создать структуру таблиц при старте, если она отсутствует."""

    @abstractmethod
    def load_rules(self) -> Dict[str, AppCategory]:
        """Загрузить словарь правил {bundle_id или domain: AppCategory}."""

    @abstractmethod
    def record_activity(
        self,
        snapshot: ActivitySnapshot,
        category: AppCategory,
        is_idle: bool,
    ) -> None:
        """Зафиксировать или продлить текущую сессию активности."""

    @abstractmethod
    def end_session(self) -> None:
        """Завершить текущую сессию на последнем записанном снимке."""

    @abstractmethod
    def get_daily_summary(self, target_date: date) -> DailySummary:
        """Получить агрегированную статистику за указанную дату."""

    @abstractmethod
    def close(self) -> None:
        """Освободить ресурсы подключения к хранилищу."""


class IMoodObserver(ABC):
    """Контракт подписчика на изменение эмоции персонажа (паттерн Наблюдатель)."""

    @abstractmethod
    def on_mood_changed(self, new_mood: CompanionMood) -> None:
        """Реакция на переход персонажа в новое эмоциональное состояние."""
