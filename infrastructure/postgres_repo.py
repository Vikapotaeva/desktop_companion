from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Dict, List, Optional, Tuple

from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

from domain.interfaces import IActivityRepository
from domain.models import ActivitySnapshot, AppCategory, DailySummary
from infrastructure.orm_models import ActivityLog, AppRule, Base

DEFAULT_POOL_MIN_SIZE = 1
DEFAULT_POOL_MAX_SIZE = 4
TOP_APPS_LIMIT = 5


@dataclass(frozen=True)
class DatabaseConfig:
    """Объект конфигурации вместо длинного списка параметров (против Data Clumps)."""

    host: str
    port: int
    dbname: str
    user: str
    password: str

    def to_sqlalchemy_url(self) -> URL:
        """URL подключения для SQLAlchemy."""
        return URL.create(
            drivername="postgresql+psycopg",
            username=self.user,
            password=self.password or None,
            host=self.host,
            port=self.port,
            database=self.dbname,
        )

    def to_conninfo(self) -> str:
        """Строка подключения в формате libpq."""
        return (
            f"host={self.host} port={self.port} dbname={self.dbname} "
            f"user={self.user} password={self.password}"
        )


class PostgresActivityRepository(IActivityRepository):
    """Реализация хранилища активности на базе PostgreSQL через SQLAlchemy ORM."""

    def __init__(self, config: DatabaseConfig) -> None:
        self._engine = create_engine(
            config.to_sqlalchemy_url(),
            pool_size=DEFAULT_POOL_MIN_SIZE,
            max_overflow=DEFAULT_POOL_MAX_SIZE - DEFAULT_POOL_MIN_SIZE,
            pool_pre_ping=True,
        )
        self._session_factory = sessionmaker(bind=self._engine)
        self._active_session_id: Optional[int] = None
        self._last_session_key: Optional[Tuple[str,
                                               Optional[str], bool]] = None

    def initialize_schema(self) -> None:
        """Создание таблиц и индексов по ORM-моделям при первом запуске."""
        Base.metadata.create_all(self._engine)

    def load_rules(self) -> Dict[str, AppCategory]:
        """Загрузка правил категоризации приложений и доменов через ORM."""
        with self._session_factory() as session:
            rules_orm = session.scalars(select(AppRule)).all()
            return {rule.pattern: AppCategory(rule.category) for rule in rules_orm}

    def record_activity(
        self,
        snapshot: ActivitySnapshot,
        category: AppCategory,
        is_idle: bool,
    ) -> None:
        """Обновление текущей сессии."""
        current_key = (snapshot.bundle_id, snapshot.domain, is_idle)

        if self._active_session_id is not None and current_key == self._last_session_key:
            self._extend_current_session(snapshot)
        else:
            self._start_new_session(snapshot, category, is_idle, current_key)

    def end_session(self) -> None:
        """Следующий снимок начнёт новую сессию."""
        self._active_session_id = None
        self._last_session_key = None

    def get_daily_summary(self, target_date: date) -> DailySummary:
        """Получение агрегированной статистики за день для окна графиков."""
        category_totals = self._fetch_category_totals(target_date)
        top_sources = self._fetch_top_sources(target_date)
        return DailySummary(
            target_date=target_date,
            seconds_by_category=category_totals,
            top_sources=top_sources,
        )

    def close(self) -> None:
        """Корректное закрытие пула соединений при завершении приложения."""
        self._engine.dispose()

    def _extend_current_session(self, snapshot: ActivitySnapshot) -> None:
        with self._session_factory() as session:
            log_entry = session.get(ActivityLog, self._active_session_id)
            if log_entry is None:
                self._active_session_id = None
                return
            log_entry.ended_at = snapshot.timestamp
            session.commit()

    def _start_new_session(
        self,
        snapshot: ActivitySnapshot,
        category: AppCategory,
        is_idle: bool,
        session_key: Tuple[str, Optional[str], bool],
    ) -> None:
        log_entry = ActivityLog(
            started_at=snapshot.timestamp,
            ended_at=snapshot.timestamp,
            bundle_id=snapshot.bundle_id,
            app_name=snapshot.app_name,
            domain=snapshot.domain,
            category=category.value,
            is_idle=is_idle,
        )
        with self._session_factory() as session:
            session.add(log_entry)
            session.flush()
            new_id = log_entry.id
            session.commit()
        self._active_session_id = new_id
        self._last_session_key = session_key

    @staticmethod
    def _day_bounds(target_date: date) -> Tuple[datetime, datetime]:
        """Границы календарного дня в локальном часовом поясе."""
        start = datetime.combine(target_date, time.min).astimezone()
        end = datetime.combine(
            target_date + timedelta(days=1), time.min).astimezone()
        return start, end

    @staticmethod
    def _total_seconds_expr(start: datetime, end: datetime):
        """ORM-выражение суммарной длительности пересечения сессий с днём."""
        overlap = (
            func.least(ActivityLog.ended_at, end)
            - func.greatest(ActivityLog.started_at, start)
        ).self_group()
        return func.floor(func.sum(func.extract("epoch", overlap)))

    def _fetch_category_totals(self, target_date: date) -> Dict[AppCategory, int]:
        start, end = self._day_bounds(target_date)
        stmt = (
            select(ActivityLog.category, self._total_seconds_expr(start, end))
            .where(
                ActivityLog.started_at < end,
                ActivityLog.ended_at > start,
                ActivityLog.is_idle.is_(False),
            )
            .group_by(ActivityLog.category)
        )
        totals: Dict[AppCategory, int] = {cat: 0 for cat in AppCategory}
        with self._session_factory() as session:
            for category_str, total_sec in session.execute(stmt).all():
                if total_sec is not None:
                    totals[AppCategory(category_str)] = int(total_sec)
        return totals

    def _fetch_top_sources(self, target_date: date) -> List[Tuple[str, int]]:
        start, end = self._day_bounds(target_date)
        source_expr = func.coalesce(
            ActivityLog.domain,
            ActivityLog.app_name,
            ActivityLog.bundle_id,
        ).label("source")
        total_sec_expr = self._total_seconds_expr(
            start, end).label("total_sec")

        stmt = (
            select(source_expr, total_sec_expr)
            .where(
                ActivityLog.started_at < end,
                ActivityLog.ended_at > start,
                ActivityLog.is_idle.is_(False),
            )
            .group_by(source_expr)
            .order_by(total_sec_expr.desc())
            .limit(TOP_APPS_LIMIT)
        )
        with self._session_factory() as session:
            return [
                (str(source), int(total_sec))
                for source, total_sec in session.execute(stmt).all()
                if total_sec is not None
            ]
