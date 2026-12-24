from datetime import datetime
from typing import Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    Index,
    Integer,
    String,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from domain.models import AppCategory


class Base(DeclarativeBase):
    """Базовый класс для всех ORM-моделей приложения."""


class AppRule(Base):
    """ORM-модель таблицы правил классификации (app_rules)."""

    __tablename__ = "app_rules"
    __table_args__ = (
        CheckConstraint(
            "match_type IN ('bundle_id', 'domain')",
            name="app_rules_match_type_check",
        ),
        CheckConstraint(
            "category IN ('productive', 'distracting', 'neutral')",
            name="app_rules_category_check",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True)
    pattern: Mapped[str] = mapped_column(
        String(255), nullable=False, unique=True)
    match_type: Mapped[str] = mapped_column(String(20), nullable=False)
    category: Mapped[str] = mapped_column(String(20), nullable=False)


class ActivityLog(Base):
    """ORM-модель таблицы журналов активности (activity_logs)."""

    __tablename__ = "activity_logs"

    id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    ended_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    duration_sec: Mapped[int] = mapped_column(
        Integer,
        Computed(
            "EXTRACT(EPOCH FROM (ended_at - started_at))::INTEGER",
            persisted=True,
        ),
    )
    bundle_id: Mapped[str] = mapped_column(String(255), nullable=False)
    app_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    domain: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    category: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default=AppCategory.NEUTRAL.value,
        server_default=text("'neutral'"),
    )
    is_idle: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )


Index("idx_activity_logs_started_at", ActivityLog.started_at.desc())
