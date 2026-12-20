from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Dict, List, Optional, Tuple

from psycopg_pool import ConnectionPool

from domain.interfaces import IActivityRepository
from domain.models import ActivitySnapshot, AppCategory, DailySummary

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

    def to_conninfo(self) -> str:
        """Сформировать строку подключения к PostgreSQL."""
        return (
            f"host={self.host} port={self.port} dbname={self.dbname} "
            f"user={self.user} password={self.password}"
        )


class PostgresActivityRepository(IActivityRepository):
    """Реализация хранилища активности на базе PostgreSQL (psycopg3)."""

    def __init__(self, config: DatabaseConfig) -> None:
        self._pool = ConnectionPool(
            conninfo=config.to_conninfo(),
            min_size=DEFAULT_POOL_MIN_SIZE,
            max_size=DEFAULT_POOL_MAX_SIZE,
            open=True,
        )
        self._active_session_id: Optional[int] = None
        self._last_session_key: Optional[Tuple[str, Optional[str], bool]] = None

    def initialize_schema(self) -> None:
        """Создание таблиц и индексов при первом запуске."""
        ddl_query = """
        CREATE TABLE IF NOT EXISTS app_rules (
            id SERIAL PRIMARY KEY,
            pattern VARCHAR(255) NOT NULL UNIQUE,
            match_type VARCHAR(20) NOT NULL CHECK (match_type IN ('bundle_id', 'domain')),
            category VARCHAR(20) NOT NULL CHECK (category IN ('productive', 'distracting', 'neutral'))
        );

        CREATE TABLE IF NOT EXISTS activity_logs (
            id BIGSERIAL PRIMARY KEY,
            started_at TIMESTAMPTZ NOT NULL,
            ended_at TIMESTAMPTZ NOT NULL,
            duration_sec INTEGER GENERATED ALWAYS AS (
                EXTRACT(EPOCH FROM (ended_at - started_at))::INTEGER
            ) STORED,
            bundle_id VARCHAR(255) NOT NULL,
            app_name VARCHAR(100),
            domain VARCHAR(255),
            category VARCHAR(20) NOT NULL DEFAULT 'neutral',
            is_idle BOOLEAN NOT NULL DEFAULT FALSE
        );

        CREATE INDEX IF NOT EXISTS idx_activity_logs_started_at
            ON activity_logs (started_at DESC);
        """
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(ddl_query)
            conn.commit()

    def load_rules(self) -> Dict[str, AppCategory]:
        """Загрузка правил категоризации приложений и доменов из БД."""
        query = "SELECT pattern, category FROM app_rules;"
        rules: Dict[str, AppCategory] = {}
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query)
                for pattern, category_str in cur.fetchall():
                    rules[pattern] = AppCategory(category_str)
        return rules

    def record_activity(
        self,
        snapshot: ActivitySnapshot,
        category: AppCategory,
        is_idle: bool,
    ) -> None:
        """Паттерн «обновление текущей сессии» без раздувания таблицы тиками."""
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
        self._pool.close()

    def _extend_current_session(self, snapshot: ActivitySnapshot) -> None:
        query = "UPDATE activity_logs SET ended_at = %s WHERE id = %s;"
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, (snapshot.timestamp, self._active_session_id))
            conn.commit()

    def _start_new_session(
        self,
        snapshot: ActivitySnapshot,
        category: AppCategory,
        is_idle: bool,
        session_key: Tuple[str, Optional[str], bool],
    ) -> None:
        query = """
        INSERT INTO activity_logs (
            started_at, ended_at, bundle_id, app_name, domain, category, is_idle
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        RETURNING id;
        """
        params = (
            snapshot.timestamp,
            snapshot.timestamp,
            snapshot.bundle_id,
            snapshot.app_name,
            snapshot.domain,
            category.value,
            is_idle,
        )
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, params)
                row = cur.fetchone()
                self._active_session_id = row[0] if row else None
            conn.commit()
        self._last_session_key = session_key

    @staticmethod
    def _day_bounds(target_date: date) -> Tuple[datetime, datetime]:
        """Границы календарного дня в локальном часовом поясе."""
        start = datetime.combine(target_date, time.min).astimezone()
        end = datetime.combine(target_date + timedelta(days=1), time.min).astimezone()
        return start, end

    def _fetch_category_totals(self, target_date: date) -> Dict[AppCategory, int]:
        start, end = self._day_bounds(target_date)
        query = """
        SELECT category, FLOOR(SUM(EXTRACT(EPOCH FROM (
            LEAST(ended_at, %s) - GREATEST(started_at, %s)
        ))))
        FROM activity_logs
        WHERE started_at < %s AND ended_at > %s AND is_idle = FALSE
        GROUP BY category;
        """
        totals: Dict[AppCategory, int] = {cat: 0 for cat in AppCategory}
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, (end, start, end, start))
                for category_str, total_sec in cur.fetchall():
                    totals[AppCategory(category_str)] = int(total_sec)
        return totals

    def _fetch_top_sources(self, target_date: date) -> List[Tuple[str, int]]:
        start, end = self._day_bounds(target_date)
        query = """
        SELECT COALESCE(domain, app_name, bundle_id) AS source,
               FLOOR(SUM(EXTRACT(EPOCH FROM (
                   LEAST(ended_at, %s) - GREATEST(started_at, %s)
               )))) AS total_sec
        FROM activity_logs
        WHERE started_at < %s AND ended_at > %s AND is_idle = FALSE
        GROUP BY source
        ORDER BY total_sec DESC
        LIMIT %s;
        """
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, (end, start, end, start, TOP_APPS_LIMIT))
                return [(str(row[0]), int(row[1])) for row in cur.fetchall()]
