from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
from typing import Dict, List, Optional, Tuple


class AppCategory(str, Enum):
    """Категория активности для оценки продуктивности."""

    PRODUCTIVE = "productive"
    DISTRACTING = "distracting"
    NEUTRAL = "neutral"


class CompanionMood(str, Enum):
    """Эмоциональное состояние персонажа на рабочем столе."""

    HAPPY = "happy"
    SAD = "sad"
    SLEEPING = "sleeping"
    NEUTRAL = "neutral"


@dataclass(frozen=True)
class ActivitySnapshot:
    """Неизменяемый снимок текущей активности пользователя в конкретный момент."""

    timestamp: datetime
    bundle_id: str
    app_name: Optional[str] = None
    domain: Optional[str] = None
    idle_seconds: float = 0.0


@dataclass(frozen=True)
class DailySummary:
    """Агрегированная статистика за день для построения графиков аналитики."""

    target_date: date
    seconds_by_category: Dict[AppCategory, int]
    top_sources: List[Tuple[str, int]]

    @property
    def total_active_seconds(self) -> int:
        """Вернуть суммарное время активности в секундах."""
        return sum(self.seconds_by_category.values())
