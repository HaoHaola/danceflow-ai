from datetime import date, datetime

from sqlalchemy import JSON, CheckConstraint, Date, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("email", name="uq_users_email"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )


class TrainingPlan(Base):
    __tablename__ = "training_plans"
    __table_args__ = (
        Index("ix_training_plans_user_id_id", "user_id", "id"),
        Index("ix_training_plans_user_start_date", "user_id", "start_date"),
        CheckConstraint(
            "status IN ('active', 'completed', 'cancelled')", name="ck_training_plans_status"
        ),
        CheckConstraint("level IN ('beginner', 'intermediate', 'advanced')", name="ck_training_plans_level"),
        CheckConstraint(
            "JSON_TYPE(goals) = 'ARRAY' AND JSON_LENGTH(goals) BETWEEN 1 AND 10",
            name="ck_training_plans_goals",
        ),
        {"mysql_engine": "InnoDB"},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", name="fk_training_plans_user"))
    title: Mapped[str] = mapped_column(String(120))
    dance_style: Mapped[str] = mapped_column(String(64))
    level: Mapped[str] = mapped_column(String(12))
    goals: Mapped[list[str]] = mapped_column(JSON)
    start_date: Mapped[date | None] = mapped_column(Date())
    rationale: Mapped[str | None] = mapped_column(Text())
    status: Mapped[str] = mapped_column(String(12), server_default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(), server_default=text("CURRENT_TIMESTAMP"))
    sessions: Mapped[list["TrainingSession"]] = relationship(
        back_populates="plan", order_by="TrainingSession.position"
    )


class TrainingSession(Base):
    __tablename__ = "training_sessions"
    __table_args__ = (
        UniqueConstraint("plan_id", "position", name="uq_training_sessions_plan_position"),
        CheckConstraint("position BETWEEN 0 AND 27", name="ck_training_sessions_position"),
        CheckConstraint("day_of_week BETWEEN 1 AND 7", name="ck_training_sessions_day"),
        CheckConstraint("duration_minutes > 0", name="ck_training_sessions_duration"),
        {"mysql_engine": "InnoDB"},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(
        ForeignKey("training_plans.id", name="fk_training_sessions_plan")
    )
    position: Mapped[int]
    day_of_week: Mapped[int]
    duration_minutes: Mapped[int]
    focus: Mapped[str] = mapped_column(String(120))
    instructions: Mapped[str] = mapped_column(String(1000))
    scheduled_date: Mapped[date | None] = mapped_column(Date())
    activities: Mapped[list[dict] | None] = mapped_column(JSON(none_as_null=True))
    plan: Mapped[TrainingPlan] = relationship(back_populates="sessions")


class CoachThread(Base):
    __tablename__ = "coach_threads"
    __table_args__ = {"mysql_engine": "InnoDB"}

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", name="fk_coach_threads_user"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(), server_default=text("CURRENT_TIMESTAMP"))


class TrainingRecord(Base):
    __tablename__ = "training_records"
    __table_args__ = (
        CheckConstraint("actual_minutes BETWEEN 1 AND 1440", name="ck_training_record_minutes"),
        CheckConstraint("perceived_difficulty BETWEEN 1 AND 5", name="ck_training_record_difficulty"),
        {"mysql_engine": "InnoDB"},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("training_sessions.id", name="fk_training_record_session"), index=True
    )
    performed_on: Mapped[date] = mapped_column(Date())
    actual_minutes: Mapped[int]
    activity_results: Mapped[list[dict]] = mapped_column(JSON())
    perceived_difficulty: Mapped[int | None]
    feedback: Mapped[str | None] = mapped_column(Text())
    created_at: Mapped[datetime] = mapped_column(DateTime(), server_default=text("CURRENT_TIMESTAMP"))


class CoachSaveReceipt(Base):
    __tablename__ = "coach_save_receipts"
    __table_args__ = (
        UniqueConstraint("thread_id", "draft_version", name="uq_coach_save_thread_version"),
        CheckConstraint(
            "(plan_id IS NULL) <> (record_id IS NULL)", name="ck_coach_receipt_one_result"
        ),
        {"mysql_engine": "InnoDB"},
    )

    thread_id: Mapped[str] = mapped_column(
        ForeignKey("coach_threads.id", name="fk_coach_receipt_thread"), primary_key=True
    )
    key: Mapped[str] = mapped_column(String(64, collation="utf8mb4_bin"), primary_key=True)
    draft_version: Mapped[int]
    plan_id: Mapped[int | None] = mapped_column(ForeignKey("training_plans.id", name="fk_coach_receipt_plan"))
    record_id: Mapped[int | None] = mapped_column(ForeignKey("training_records.id", name="fk_coach_receipt_record"))
