from abc import ABC, abstractmethod
from typing import List

from domain.interfaces import IMoodObserver
from domain.models import ActivitySnapshot, AppCategory, CompanionMood

# Константы вместо «магических чисел»
DISTRACTION_GRACE_PERIOD_SEC = 120  # 2 минуты на быстрый ответ в мессенджере
IDLE_SLEEP_THRESHOLD_SEC = 300      # 5 минут бездействия до перехода в сон


class ICompanionState(ABC):
    """Абстрактное состояние персонажа (паттерн State)."""

    @property
    @abstractmethod
    def mood(self) -> CompanionMood:
        """Текущая эмоция персонажа для отображения в UI."""

    @abstractmethod
    def handle_activity(
        self,
        context: "CompanionContext",
        snapshot: ActivitySnapshot,
        category: AppCategory,
        elapsed_sec: float,
    ) -> None:
        """Обработка нового снимка активности и принятие решения о переходе."""


class CompanionContext:
    """Контекст машины состояний и Издатель (Subject) для паттерна Наблюдатель."""

    def __init__(self, initial_state: ICompanionState | None = None) -> None:
        self._state: ICompanionState = initial_state or NeutralState()
        self._observers: List[IMoodObserver] = []

    @property
    def current_mood(self) -> CompanionMood:
        return self._state.mood

    def attach(self, observer: IMoodObserver) -> None:
        if observer not in self._observers:
            self._observers.append(observer)

    def detach(self, observer: IMoodObserver) -> None:
        if observer in self._observers:
            self._observers.remove(observer)

    def transition_to(self, new_state: ICompanionState) -> None:
        """Смена состояния с автоматическим оповещением подписчиков."""
        if self._state.mood == new_state.mood:
            return
        self._state = new_state
        self._notify_observers()

    def process_tick(
        self,
        snapshot: ActivitySnapshot,
        category: AppCategory,
        elapsed_sec: float,
    ) -> None:
        """Делегирование обработки тика текущему объекту состояния."""
        if snapshot.idle_seconds >= IDLE_SLEEP_THRESHOLD_SEC:
            self.transition_to(SleepingState())
            return
        self._state.handle_activity(self, snapshot, category, elapsed_sec)

    def _notify_observers(self) -> None:
        for observer in self._observers:
            observer.on_mood_changed(self._state.mood)


class NeutralState(ICompanionState):
    """Нейтральное состояние (старт работы или нейтральные утилиты)."""

    def __init__(self) -> None:
        self._distraction_timer: float = 0.0

    @property
    def mood(self) -> CompanionMood:
        return CompanionMood.NEUTRAL

    def handle_activity(
        self,
        context: CompanionContext,
        snapshot: ActivitySnapshot,
        category: AppCategory,
        elapsed_sec: float,
    ) -> None:
        if category == AppCategory.PRODUCTIVE:
            context.transition_to(ProductiveState())
        elif category == AppCategory.DISTRACTING:
            self._distraction_timer += elapsed_sec
            if self._distraction_timer >= DISTRACTION_GRACE_PERIOD_SEC:
                context.transition_to(DistractedState())
        else:
            self._distraction_timer = 0.0


class ProductiveState(ICompanionState):
    """Состояние фокуса: персонаж радуется успехам пользователя."""

    def __init__(self) -> None:
        self._distraction_timer: float = 0.0

    @property
    def mood(self) -> CompanionMood:
        return CompanionMood.HAPPY

    def handle_activity(
        self,
        context: CompanionContext,
        snapshot: ActivitySnapshot,
        category: AppCategory,
        elapsed_sec: float,
    ) -> None:
        if category == AppCategory.PRODUCTIVE:
            self._distraction_timer = 0.0
            return

        if category == AppCategory.DISTRACTING:
            self._distraction_timer += elapsed_sec
            if self._distraction_timer >= DISTRACTION_GRACE_PERIOD_SEC:
                context.transition_to(DistractedState())
            return
        # Переход в нейтральное приложение сбрасывает буфер отвлечения
        context.transition_to(NeutralState())


class DistractedState(ICompanionState):
    """Состояние отвлечения: пользователь засиделся в соцсетях/играх."""

    @property
    def mood(self) -> CompanionMood:
        return CompanionMood.SAD

    def handle_activity(
        self,
        context: CompanionContext,
        snapshot: ActivitySnapshot,
        category: AppCategory,
        elapsed_sec: float,
    ) -> None:
        if category == AppCategory.PRODUCTIVE:
            context.transition_to(ProductiveState())
        elif category == AppCategory.NEUTRAL:
            context.transition_to(NeutralState())


class SleepingState(ICompanionState):
    """Состояние сна: пользователь отошел от компьютера."""

    @property
    def mood(self) -> CompanionMood:
        return CompanionMood.SLEEPING

    def handle_activity(
        self,
        context: CompanionContext,
        snapshot: ActivitySnapshot,
        category: AppCategory,
        elapsed_sec: float,
    ) -> None:
        # Выход из сна при возобновлении активности мыши/клавиатуры
        if snapshot.idle_seconds < IDLE_SLEEP_THRESHOLD_SEC:
            if category == AppCategory.PRODUCTIVE:
                context.transition_to(ProductiveState())
            else:
                context.transition_to(NeutralState())